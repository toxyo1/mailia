from datetime import datetime, time
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

resumo_emails = Table(
    "resumo_emails",
    Base.metadata,
    Column(
        "resumo_id",
        BigInteger,
        ForeignKey("resumos_enviados.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "email_processado_id",
        BigInteger,
        ForeignKey("emails_processados.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
)


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    telefone_whatsapp: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    timezone: Mapped[str] = mapped_column(
        String(60), nullable=False, server_default="America/Recife"
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    contas_email: Mapped[list["ContaEmail"]] = relationship(back_populates="usuario")
    preferencia_resumo: Mapped["PreferenciaResumo | None"] = relationship(
        back_populates="usuario", uselist=False, cascade="all, delete-orphan"
    )
    resumos_enviados: Mapped[list["ResumoEnviado"]] = relationship(back_populates="usuario")


class ContaEmail(Base):
    __tablename__ = "contas_email"
    __table_args__ = (
        CheckConstraint("provedor IN ('gmail', 'outlook')", name="ck_contas_email_provedor"),
        CheckConstraint(
            "status IN ('ativa', 'pausada', 'desconectada')",
            name="ck_contas_email_status",
        ),
        UniqueConstraint(
            "usuario_id",
            "provedor",
            "email_endereco",
            name="uq_contas_email_usuario_provedor_email",
        ),
        Index("idx_contas_email_usuario_status", "usuario_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False
    )
    provedor: Mapped[str] = mapped_column(String(30), nullable=False)
    email_endereco: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="ativa")
    ultimo_email_verificado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reativada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    desconectada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_erro: Mapped[str | None] = mapped_column(Text)
    token_acesso_criptografado: Mapped[str | None] = mapped_column(Text)
    token_refresh_criptografado: Mapped[str | None] = mapped_column(Text)
    expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="contas_email")
    emails_processados: Mapped[list["EmailProcessado"]] = relationship(
        back_populates="conta_email"
    )


class PreferenciaResumo(Base):
    __tablename__ = "preferencias_resumo"
    __table_args__ = (
        CheckConstraint(
            "frequencia IN ('uma_vez', 'duas_vezes', 'personalizada')",
            name="ck_preferencias_resumo_frequencia",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    frequencia: Mapped[str] = mapped_column(String(30), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="preferencia_resumo")
    horarios: Mapped[list["HorarioResumo"]] = relationship(
        back_populates="preferencia", cascade="all, delete-orphan"
    )


class HorarioResumo(Base):
    __tablename__ = "horarios_resumo"
    __table_args__ = (
        UniqueConstraint("preferencia_id", "horario", name="uq_horarios_resumo_preferencia_horario"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    preferencia_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("preferencias_resumo.id", ondelete="CASCADE"), nullable=False
    )
    horario: Mapped[time] = mapped_column(Time, nullable=False)

    preferencia: Mapped["PreferenciaResumo"] = relationship(back_populates="horarios")


class EmailProcessado(Base):
    __tablename__ = "emails_processados"
    __table_args__ = (
        UniqueConstraint(
            "conta_email_id",
            "mensagem_id_externo",
            name="uq_emails_processados_conta_mensagem",
        ),
        Index("idx_emails_pendentes_resumo", "conta_email_id", "enviado_no_resumo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conta_email_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("contas_email.id", ondelete="RESTRICT"), nullable=False
    )
    mensagem_id_externo: Mapped[str] = mapped_column(String(255), nullable=False)
    assunto: Mapped[str | None] = mapped_column(Text)
    remetente: Mapped[str | None] = mapped_column(String(255))
    categoria: Mapped[str | None] = mapped_column(String(50))
    resumo_curto: Mapped[str | None] = mapped_column(Text)
    enviado_no_resumo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    data_recebimento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    conta_email: Mapped["ContaEmail"] = relationship(back_populates="emails_processados")
    resumos: Mapped[list["ResumoEnviado"]] = relationship(
        secondary=resumo_emails, back_populates="emails"
    )


class ResumoEnviado(Base):
    __tablename__ = "resumos_enviados"
    __table_args__ = (
        Index("idx_resumos_usuario_data", "usuario_id", "enviado_em"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False
    )
    enviado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    total_emails: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    conteudo_texto: Mapped[str] = mapped_column(Text, nullable=False)
    status_entrega: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="pendente"
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="resumos_enviados")
    emails: Mapped[list["EmailProcessado"]] = relationship(
        secondary=resumo_emails, back_populates="resumos"
    )