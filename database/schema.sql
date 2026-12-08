DROP TABLE IF EXISTS
    resumo_emails,
    horarios_resumo,
    preferencias_resumo,
    emails_processados,
    resumos_enviados,
    contas_email,
    usuarios
CASCADE;

CREATE TABLE IF NOT EXISTS usuarios (
    id BIGSERIAL PRIMARY KEY,
    nome VARCHAR(120) NOT NULL,
    telefone_whatsapp VARCHAR(30) NOT NULL UNIQUE,
    timezone VARCHAR(60) NOT NULL DEFAULT 'America/Recife',
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contas_email (
    id BIGSERIAL PRIMARY KEY,
    usuario_id BIGINT NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    provedor VARCHAR(30) NOT NULL CHECK (provedor IN ('gmail', 'outlook')),
    email_endereco VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ativa' CHECK (status IN ('ativa', 'pausada', 'desconectada')),
    ultimo_email_verificado_em TIMESTAMPTZ,
    reativada_em TIMESTAMPTZ,
    desconectada_em TIMESTAMPTZ,
    ultimo_erro TEXT,
    token_acesso_criptografado TEXT,
    token_refresh_criptografado TEXT,
    expira_em TIMESTAMPTZ,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (usuario_id, provedor, email_endereco)
);

CREATE TABLE IF NOT EXISTS preferencias_resumo (
    id BIGSERIAL PRIMARY KEY,
    usuario_id BIGINT NOT NULL UNIQUE REFERENCES usuarios(id) ON DELETE CASCADE,
    frequencia VARCHAR(30) NOT NULL CHECK (frequencia IN ('uma_vez', 'duas_vezes', 'personalizada')),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS horarios_resumo (
    id BIGSERIAL PRIMARY KEY,
    preferencia_id BIGINT NOT NULL REFERENCES preferencias_resumo(id) ON DELETE CASCADE,
    horario TIME NOT NULL,
    UNIQUE (preferencia_id, horario)
);

CREATE TABLE IF NOT EXISTS emails_processados (
    id BIGSERIAL PRIMARY KEY,
    conta_email_id BIGINT NOT NULL REFERENCES contas_email(id) ON DELETE RESTRICT,
    mensagem_id_externo VARCHAR(255) NOT NULL,
    assunto TEXT,
    remetente VARCHAR(255),
    categoria VARCHAR(50),
    resumo_curto TEXT,
    enviado_no_resumo BOOLEAN NOT NULL DEFAULT FALSE,
    data_recebimento TIMESTAMPTZ,
    processado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (conta_email_id, mensagem_id_externo)
);

CREATE TABLE IF NOT EXISTS resumos_enviados (
    id BIGSERIAL PRIMARY KEY,
    usuario_id BIGINT NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    enviado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    total_emails INT NOT NULL DEFAULT 0,
    conteudo_texto TEXT NOT NULL,
    status_entrega VARCHAR(30) NOT NULL DEFAULT 'pendente'
);

CREATE TABLE IF NOT EXISTS resumo_emails (
    resumo_id BIGINT NOT NULL REFERENCES resumos_enviados(id) ON DELETE CASCADE,
    email_processado_id BIGINT NOT NULL REFERENCES emails_processados(id) ON DELETE RESTRICT,
    PRIMARY KEY (resumo_id, email_processado_id)
);

CREATE INDEX IF NOT EXISTS idx_contas_email_usuario_status
    ON contas_email (usuario_id, status);

CREATE INDEX IF NOT EXISTS idx_emails_pendentes_resumo
    ON emails_processados (conta_email_id, enviado_no_resumo);

CREATE INDEX IF NOT EXISTS idx_resumos_usuario_data
    ON resumos_enviados (usuario_id, enviado_em DESC);

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
ORDER BY table_name;