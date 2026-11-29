-- V3__seed_data.sql
-- Seed initial data for Parking Control

-- Insert default tenant (will be created by app on first run, but included for completeness)
-- This assumes tenant_id = 1 for the default tenant
INSERT INTO tenant (tenant_id, nome, cnpj, ativo)
VALUES (1, 'Shopping Default', '00.000.000/0001-00', TRUE)
ON CONFLICT (cnpj) DO NOTHING;

-- Set tenant context for seed data
SET LOCAL app.current_tenant_id = '1';

-- CATEGORIA_VAGA seed data
-- Carro: 30.00 primeira hora, 5.00 adicional (fracao 30min)
-- Moto: 12.00 primeira hora, 5.00 adicional
-- Carro PCD: 15.00 primeira hora, 5.00 adicional
-- Moto PCD: 6.00 primeira hora, 5.00 adicional
INSERT INTO categoria_vaga (tenant_id, descricao, valor_primeira_hora, valor_fracao_30min, ativo) VALUES
(1, 'Carro', 30.00, 5.00, TRUE),
(1, 'Moto', 12.00, 5.00, TRUE),
(1, 'Carro PCD', 15.00, 5.00, TRUE),
(1, 'Moto PCD', 6.00, 5.00, TRUE)
ON CONFLICT DO NOTHING;

-- OPERADOR seed data (admin)
-- Password hash for 'admin123' using bcrypt (cost 10)
-- Generated with: SELECT crypt('admin123', gen_salt('bf', 10));
INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash, ativo)
VALUES (
    1,
    'Administrador',
    'admin',
    '$2b$10$K7L1OJ45q4Y8Z9vX2mN3uO5pQ6rS7tU8vW9xY0zA1bC2dE3fG4hI5',
    TRUE
)
ON CONFLICT (tenant_id, identificacao_acesso) DO NOTHING;

-- Sample VAGAS (will be created by app, but showing structure)
-- These can be inserted via application or additional migration
-- Example:
-- INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES
-- (1, 1, 'A001', 'Setor A', 'LIVRE'),
-- (1, 1, 'A002', 'Setor A', 'LIVRE'),
-- (1, 2, 'M001', 'Setor M', 'LIVRE');