-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";
CREATE EXTENSION IF NOT EXISTS "pg_stat_monitor";

-- Enum for vaga status
CREATE TYPE status_vaga AS ENUM ('LIVRE', 'OCUPADA', 'BLOQUEADA');

-- Enum for papel operacional
CREATE TYPE papel_operacional AS ENUM ('ENTRADA', 'SAIDA');

-- Tenant table (for multi-tenant RLS)
CREATE TABLE tenant (
    tenant_id BIGSERIAL PRIMARY KEY,
    nome VARCHAR(255) NOT NULL,
    cnpj VARCHAR(18) UNIQUE NOT NULL,
    ativo BOOLEAN DEFAULT TRUE,
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW()
);

-- Enable RLS on tenant
ALTER TABLE tenant ENABLE ROW LEVEL SECURITY;

-- Policy: users can only see their own tenant
CREATE POLICY tenant_isolation ON tenant
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- CLIENTE
CREATE TABLE cliente (
    cliente_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    nome VARCHAR(255) NOT NULL,
    documento VARCHAR(20) NOT NULL,
    telefone VARCHAR(20),
    email VARCHAR(255),
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tenant_id, documento)
);

-- Enable RLS
ALTER TABLE cliente ENABLE ROW LEVEL SECURITY;
CREATE POLICY cliente_isolation ON cliente
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- VEICULO
CREATE TABLE veiculo (
    veiculo_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    cliente_id BIGINT NOT NULL REFERENCES cliente(cliente_id),
    placa VARCHAR(10) NOT NULL,
    modelo VARCHAR(100),
    cor VARCHAR(50),
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tenant_id, placa)
);

ALTER TABLE veiculo ENABLE ROW LEVEL SECURITY;
CREATE POLICY veiculo_isolation ON veiculo
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- CATEGORIA_VAGA
CREATE TABLE categoria_vaga (
    categoria_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    descricao VARCHAR(100) NOT NULL,
    valor_primeira_hora NUMERIC(10,2) NOT NULL,
    valor_fracao_30min NUMERIC(10,2) NOT NULL,
    ativo BOOLEAN DEFAULT TRUE,
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE categoria_vaga ENABLE ROW LEVEL SECURITY;
CREATE POLICY categoria_vaga_isolation ON categoria_vaga
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- VAGA
CREATE TABLE vaga (
    vaga_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    categoria_id BIGINT NOT NULL REFERENCES categoria_vaga(categoria_id),
    codigo VARCHAR(20) NOT NULL,
    setor VARCHAR(50),
    status status_vaga DEFAULT 'LIVRE',
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tenant_id, codigo)
);

ALTER TABLE vaga ENABLE ROW LEVEL SECURITY;
CREATE POLICY vaga_isolation ON vaga
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- OPERADOR (with soft delete)
CREATE TABLE operador (
    operador_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    nome VARCHAR(255) NOT NULL,
    identificacao_acesso VARCHAR(100) NOT NULL,
    senha_hash VARCHAR(255) NOT NULL,
    ativo BOOLEAN DEFAULT TRUE,
    deleted_at TIMESTAMPTZ,
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tenant_id, identificacao_acesso)
);

ALTER TABLE operador ENABLE ROW LEVEL SECURITY;
CREATE POLICY operador_isolation ON operador
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- MOVIMENTACAO (partitioned by year on entrada)
CREATE TABLE movimentacao (
    movimentacao_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    veiculo_id BIGINT NOT NULL REFERENCES veiculo(veiculo_id),
    vaga_id BIGINT NOT NULL REFERENCES vaga(vaga_id),
    entrada TIMESTAMPTZ NOT NULL,
    saida TIMESTAMPTZ,
    minutos_permanencia INTEGER,
    valor_cobrado NUMERIC(10,2),
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW()
) PARTITION BY RANGE (entrada);

ALTER TABLE movimentacao ENABLE ROW LEVEL SECURITY;
CREATE POLICY movimentacao_isolation ON movimentacao
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- MOVIMENTACAO_OPERADOR
CREATE TABLE movimentacao_operador (
    movimentacao_id UUID NOT NULL REFERENCES movimentacao(movimentacao_id),
    operador_id BIGINT NOT NULL REFERENCES operador(operador_id),
    papel papel_operacional NOT NULL,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (movimentacao_id, operador_id)
);

ALTER TABLE movimentacao_operador ENABLE ROW LEVEL SECURITY;
CREATE POLICY mov_operador_isolation ON movimentacao_operador
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- PAGAMENTO (with soft delete)
CREATE TABLE pagamento (
    pagamento_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    movimentacao_id UUID NOT NULL UNIQUE REFERENCES movimentacao(movimentacao_id),
    valor NUMERIC(10,2) NOT NULL,
    data_pagamento TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metodo_pagamento VARCHAR(50),
    deleted_at TIMESTAMPTZ,
    criado_em TIMESTAMPTZ DEFAULT NOW(),
    atualizado_em TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE pagamento ENABLE ROW LEVEL SECURITY;
CREATE POLICY pagamento_isolation ON pagamento
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- LOG_AUDITORIA_VAGA
CREATE TABLE log_auditoria_vaga (
    log_id BIGSERIAL PRIMARY KEY,
    tenant_id BIGINT NOT NULL REFERENCES tenant(tenant_id),
    vaga_id BIGINT NOT NULL REFERENCES vaga(vaga_id),
    status_anterior status_vaga,
    status_novo status_vaga NOT NULL,
    data_alteracao TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    operador_id BIGINT REFERENCES operador(operador_id)
);

ALTER TABLE log_auditoria_vaga ENABLE ROW LEVEL SECURITY;
CREATE POLICY log_auditoria_isolation ON log_auditoria_vaga
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- Grant permissions
GRANT USAGE ON SCHEMA public TO parking_user;
GRANT ALL ON ALL TABLES IN SCHEMA public TO parking_user;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO parking_user;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO parking_user;

-- Set default privileges for future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO parking_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO parking_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO parking_user;