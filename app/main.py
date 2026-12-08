from datetime import datetime, time
from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ContaEmail,
    EmailProcessado,
    HorarioResumo,
    PreferenciaResumo,
    ResumoEnviado,
    Usuario,
)

app = FastAPI(title="MailIA API", version="0.2.0")


# --- Schemas ---


class UsuarioCreate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=120)
    telefone_whatsapp: str = Field(..., min_length=8, max_length=30)
    timezone: str = Field(default="America/Recife", min_length=3, max_length=60)


class UsuarioResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    telefone_whatsapp: str
    timezone: str
    criado_em: datetime


class PreferenciaResumoUpsert(BaseModel):
    frequencia: str = Field(..., pattern="^(uma_vez|duas_vezes|personalizada)$")
    ativo: bool = True
    horarios: list[time] = Field(..., min_length=1)

    @field_validator("horarios")
    @classmethod
    def validar_horarios(cls, horarios: list[time], info):
        if len(horarios) != len(set(horarios)):
            raise ValueError("Não são permitidos horários duplicados.")

        frequencia = info.data.get("frequencia")
        if frequencia == "uma_vez" and len(horarios) != 1:
            raise ValueError("Para frequencia 'uma_vez', informe exatamente 1 horário.")
        if frequencia == "duas_vezes" and len(horarios) != 2:
            raise ValueError("Para frequencia 'duas_vezes', informe exatamente 2 horários.")
        return sorted(horarios)


class HorarioResumoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    horario: time


class PreferenciaResumoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario_id: int
    frequencia: str
    ativo: bool
    atualizado_em: datetime
    horarios: list[HorarioResumoResponse]


class ContaEmailCreate(BaseModel):
    provedor: str = Field(..., pattern="^(gmail|outlook)$")
    email_endereco: str = Field(..., min_length=5, max_length=255)


class ContaEmailStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(ativa|pausada|desconectada)$")
    ultimo_erro: str | None = None


class ContaEmailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario_id: int
    provedor: str
    email_endereco: str
    status: str
    reativada_em: datetime | None
    desconectada_em: datetime | None
    ultimo_erro: str | None
    criado_em: datetime


class EmailProcessadoCreate(BaseModel):
    conta_email_id: int
    mensagem_id_externo: str = Field(..., min_length=1, max_length=255)
    assunto: str | None = None
    remetente: str | None = Field(default=None, max_length=255)
    categoria: str | None = Field(default=None, max_length=50)
    resumo_curto: str | None = None
    data_recebimento: datetime | None = None


class EmailProcessadoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conta_email_id: int
    mensagem_id_externo: str
    assunto: str | None
    remetente: str | None
    categoria: str | None
    resumo_curto: str | None
    enviado_no_resumo: bool
    data_recebimento: datetime | None
    processado_em: datetime


class ResumoEnviadoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario_id: int
    enviado_em: datetime
    total_emails: int
    conteudo_texto: str
    status_entrega: str


# --- Helpers ---


def _buscar_usuario_ou_404(usuario_id: int, db: Session) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )
    return usuario


def _montar_texto_resumo(usuario: Usuario, emails: list[EmailProcessado]) -> str:
    linhas = [f"Resumo de e-mails — {usuario.nome} ({len(emails)} mensagem(ns)):"]
    for idx, item in enumerate(emails, start=1):
        categoria = f"[{item.categoria}] " if item.categoria else ""
        assunto = item.assunto or "(sem assunto)"
        remetente = item.remetente or "remetente não informado"
        trecho = item.resumo_curto or assunto
        linhas.append(f"{idx}. {categoria}{assunto} — {remetente}: {trecho}")
    return "\n".join(linhas)


# --- Rotas ---


@app.get("/health")
def healthcheck():
    return {"status": "ok", "service": "mailia"}


@app.post("/usuarios", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED)
def criar_usuario(payload: UsuarioCreate, db: Session = Depends(get_db)):
    usuario = Usuario(
        nome=payload.nome.strip(),
        telefone_whatsapp=payload.telefone_whatsapp.strip(),
        timezone=payload.timezone.strip(),
    )
    db.add(usuario)
    try:
        db.commit()
        db.refresh(usuario)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário cadastrado com esse telefone_whatsapp.",
        )
    return usuario


@app.get("/usuarios/{usuario_id}", response_model=UsuarioResponse)
def obter_usuario(usuario_id: int, db: Session = Depends(get_db)):
    return _buscar_usuario_ou_404(usuario_id, db)


@app.put("/usuarios/{usuario_id}/preferencias-resumo", response_model=PreferenciaResumoResponse)
def configurar_preferencias_resumo(
    usuario_id: int, payload: PreferenciaResumoUpsert, db: Session = Depends(get_db)
):
    _buscar_usuario_ou_404(usuario_id, db)

    preferencia = db.scalar(
        select(PreferenciaResumo).where(PreferenciaResumo.usuario_id == usuario_id)
    )
    if not preferencia:
        preferencia = PreferenciaResumo(
            usuario_id=usuario_id,
            frequencia=payload.frequencia,
            ativo=payload.ativo,
        )
        db.add(preferencia)
        db.flush()
    else:
        preferencia.frequencia = payload.frequencia
        preferencia.ativo = payload.ativo
        preferencia.atualizado_em = datetime.now().astimezone()
        preferencia.horarios.clear()

    for horario_item in payload.horarios:
        preferencia.horarios.append(HorarioResumo(horario=horario_item))

    db.commit()
    db.refresh(preferencia)
    return preferencia


@app.post(
    "/usuarios/{usuario_id}/contas-email",
    response_model=ContaEmailResponse,
    status_code=status.HTTP_201_CREATED,
)
def cadastrar_conta_email(
    usuario_id: int, payload: ContaEmailCreate, db: Session = Depends(get_db)
):
    _buscar_usuario_ou_404(usuario_id, db)

    conta = ContaEmail(
        usuario_id=usuario_id,
        provedor=payload.provedor.strip().lower(),
        email_endereco=payload.email_endereco.strip().lower(),
        status="ativa",
    )
    db.add(conta)
    try:
        db.commit()
        db.refresh(conta)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Essa conta de e-mail já está cadastrada para este usuário.",
        )
    return conta


@app.get("/usuarios/{usuario_id}/contas-email", response_model=list[ContaEmailResponse])
def listar_contas_email(usuario_id: int, db: Session = Depends(get_db)):
    _buscar_usuario_ou_404(usuario_id, db)
    stmt = (
        select(ContaEmail)
        .where(ContaEmail.usuario_id == usuario_id)
        .order_by(ContaEmail.id)
    )
    return list(db.scalars(stmt).all())


@app.patch("/contas-email/{conta_id}/status", response_model=ContaEmailResponse)
def atualizar_status_conta_email(
    conta_id: int, payload: ContaEmailStatusUpdate, db: Session = Depends(get_db)
):
    conta = db.get(ContaEmail, conta_id)
    if not conta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta de e-mail não encontrada.",
        )

    agora = datetime.now().astimezone()
    status_anterior = conta.status
    novo_status = payload.status

    if novo_status == "ativa" and status_anterior in ("pausada", "desconectada"):
        conta.reativada_em = agora
    elif novo_status == "desconectada":
        conta.desconectada_em = agora

    conta.status = novo_status
    conta.ultimo_erro = payload.ultimo_erro
    db.commit()
    db.refresh(conta)
    return conta


@app.post(
    "/emails-processados",
    response_model=EmailProcessadoResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_email_processado(payload: EmailProcessadoCreate, db: Session = Depends(get_db)):
    conta = db.get(ContaEmail, payload.conta_email_id)
    if not conta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta de e-mail não encontrada.",
        )

    email_item = EmailProcessado(
        conta_email_id=payload.conta_email_id,
        mensagem_id_externo=payload.mensagem_id_externo.strip(),
        assunto=payload.assunto.strip() if payload.assunto else None,
        remetente=payload.remetente.strip() if payload.remetente else None,
        categoria=payload.categoria.strip() if payload.categoria else None,
        resumo_curto=payload.resumo_curto.strip() if payload.resumo_curto else None,
        data_recebimento=payload.data_recebimento,
        enviado_no_resumo=False,
    )
    db.add(email_item)
    try:
        db.commit()
        db.refresh(email_item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Mensagem já registrada para esta conta de e-mail.",
        )
    return email_item


@app.post(
    "/usuarios/{usuario_id}/resumos/gerar",
    response_model=ResumoEnviadoResponse,
    status_code=status.HTTP_201_CREATED,
)
def gerar_resumo_usuario(usuario_id: int, db: Session = Depends(get_db)):
    usuario = _buscar_usuario_ou_404(usuario_id, db)

    stmt_pendentes = (
        select(EmailProcessado)
        .join(ContaEmail, EmailProcessado.conta_email_id == ContaEmail.id)
        .where(
            ContaEmail.usuario_id == usuario_id,
            EmailProcessado.enviado_no_resumo.is_(False),
        )
        .order_by(EmailProcessado.processado_em, EmailProcessado.id)
    )
    emails_pendentes = list(db.scalars(stmt_pendentes).all())
    if not emails_pendentes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Não há e-mails pendentes para gerar resumo deste usuário.",
        )

    resumo = ResumoEnviado(
        usuario_id=usuario_id,
        total_emails=len(emails_pendentes),
        conteudo_texto=_montar_texto_resumo(usuario, emails_pendentes),
        status_entrega="pendente",
        emails=emails_pendentes,
    )
    for item in emails_pendentes:
        item.enviado_no_resumo = True

    db.add(resumo)
    db.commit()
    db.refresh(resumo)
    return resumo


@app.get("/usuarios/{usuario_id}/resumos", response_model=list[ResumoEnviadoResponse])
def listar_resumos_usuario(usuario_id: int, db: Session = Depends(get_db)):
    _buscar_usuario_ou_404(usuario_id, db)
    stmt = (
        select(ResumoEnviado)
        .where(ResumoEnviado.usuario_id == usuario_id)
        .order_by(ResumoEnviado.enviado_em.desc(), ResumoEnviado.id.desc())
    )
    return list(db.scalars(stmt).all())