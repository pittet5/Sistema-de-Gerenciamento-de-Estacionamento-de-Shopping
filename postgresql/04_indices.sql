
-- Index for documento lookup
CREATE INDEX idx_cliente_documento ON cliente (tenant_id, documento);

CREATE INDEX idx_veiculo_placa ON veiculo (tenant_id, placa);
CREATE INDEX idx_veiculo_cliente ON veiculo (cliente_id);

CREATE INDEX idx_vaga_status ON vaga (tenant_id, status);
CREATE INDEX idx_vaga_categoria ON vaga (categoria_id);

CREATE INDEX idx_movimentacao_veiculo_entrada ON movimentacao (tenant_id, veiculo_id, entrada);
CREATE INDEX idx_movimentacao_vaga_entrada ON movimentacao (tenant_id, vaga_id, entrada);
CREATE INDEX idx_movimentacao_ativa ON movimentacao (tenant_id, veiculo_id) WHERE saida IS NULL;

CREATE INDEX idx_pagamento_movimentacao ON pagamento (movimentacao_id);

CREATE INDEX idx_log_auditoria_vaga_data ON log_auditoria_vaga (tenant_id, vaga_id, data_alteracao);
