-- Function to update atualizado_em timestamp
CREATE OR REPLACE FUNCTION update_atualizado_em()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.atualizado_em = NOW();
    RETURN NEW;
END $$;

-- Apply updated_at triggers
CREATE TRIGGER trigger_cliente_atualizado
    BEFORE UPDATE ON cliente FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_veiculo_atualizado
    BEFORE UPDATE ON veiculo FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_categoria_vaga_atualizado
    BEFORE UPDATE ON categoria_vaga FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_vaga_atualizado
    BEFORE UPDATE ON vaga FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_operador_atualizado
    BEFORE UPDATE ON operador FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_movimentacao_atualizado
    BEFORE UPDATE ON movimentacao FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

CREATE TRIGGER trigger_pagamento_atualizado
    BEFORE UPDATE ON pagamento FOR EACH ROW EXECUTE FUNCTION update_atualizado_em();

-- Function to set tenant_id on insert
CREATE OR REPLACE FUNCTION set_tenant_id()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.tenant_id IS NULL THEN
        NEW.tenant_id := current_setting('app.current_tenant_id')::BIGINT;
    END IF;
    RETURN NEW;
END $$;

-- Apply tenant_id triggers
CREATE TRIGGER trigger_cliente_tenant
    BEFORE INSERT ON cliente FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_veiculo_tenant
    BEFORE INSERT ON veiculo FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_categoria_vaga_tenant
    BEFORE INSERT ON categoria_vaga FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_vaga_tenant
    BEFORE INSERT ON vaga FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_operador_tenant
    BEFORE INSERT ON operador FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_movimentacao_tenant
    BEFORE INSERT ON movimentacao FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_mov_operador_tenant
    BEFORE INSERT ON movimentacao_operador FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_pagamento_tenant
    BEFORE INSERT ON pagamento FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

CREATE TRIGGER trigger_log_auditoria_tenant
    BEFORE INSERT ON log_auditoria_vaga FOR EACH ROW EXECUTE FUNCTION set_tenant_id();

-- Create yearly partitions for current year + 2 future
DO $$
DECLARE
    start_year INT := EXTRACT(YEAR FROM CURRENT_DATE)::INT;
    end_year INT := start_year + 2;
    partition_start DATE;
    partition_end DATE;
    partition_name TEXT;
BEGIN
    FOR y IN start_year..end_year LOOP
        partition_start := MAKE_DATE(y, 1, 1);
        partition_end := MAKE_DATE(y + 1, 1, 1);
        partition_name := 'movimentacao_y' || y;
        
        EXECUTE FORMAT(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF movimentacao FOR VALUES FROM (%L) TO (%L)',
            partition_name, partition_start, partition_end
        );
        
        -- Enable RLS on each partition
        EXECUTE FORMAT('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', partition_name);
        EXECUTE FORMAT(
            'CREATE POLICY %I_isolation ON %I USING (tenant_id = current_setting(''app.current_tenant_id'')::BIGINT)',
            partition_name, partition_name
        );
        
        -- Indexes on each partition
        EXECUTE FORMAT('CREATE INDEX IF NOT EXISTS idx_%I_veiculo_entrada ON %I (tenant_id, veiculo_id, entrada)', partition_name, partition_name);
        EXECUTE FORMAT('CREATE INDEX IF NOT EXISTS idx_%I_vaga_entrada ON %I (tenant_id, vaga_id, entrada)', partition_name, partition_name);
        EXECUTE FORMAT('CREATE INDEX IF NOT EXISTS idx_%I_ativa ON %I (tenant_id, veiculo_id) WHERE saida IS NULL', partition_name, partition_name);
    END LOOP;
END $$;

-- Function to handle soft delete (set deleted_at instead of actual delete)
CREATE OR REPLACE FUNCTION soft_delete()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.deleted_at = NOW();
    RETURN NEW;
END $$;

-- Trigger for OPERADOR soft delete
CREATE TRIGGER trigger_operador_soft_delete
    BEFORE DELETE ON operador
    FOR EACH ROW EXECUTE FUNCTION soft_delete();

-- Trigger for PAGAMENTO soft delete
CREATE TRIGGER trigger_pagamento_soft_delete
    BEFORE DELETE ON pagamento
    FOR EACH ROW EXECUTE FUNCTION soft_delete();

-- Update RLS policies to exclude soft-deleted rows by default
DROP POLICY IF EXISTS operador_isolation ON operador;
CREATE POLICY operador_isolation ON operador
    USING (
        tenant_id = current_setting('app.current_tenant_id')::BIGINT
        AND deleted_at IS NULL
    );

DROP POLICY IF EXISTS pagamento_isolation ON pagamento;
CREATE POLICY pagamento_isolation ON pagamento
    USING (
        tenant_id = current_setting('app.current_tenant_id')::BIGINT
        AND deleted_at IS NULL
    );

-- Policy for admins to see soft-deleted rows
CREATE POLICY operador_admin_access ON operador
    USING (
        tenant_id = current_setting('app.current_tenant_id')::BIGINT
        AND current_setting('app.is_admin', true)::BOOLEAN = TRUE
    );

CREATE POLICY pagamento_admin_access ON pagamento
    USING (
        tenant_id = current_setting('app.current_tenant_id')::BIGINT
        AND current_setting('app.is_admin', true)::BOOLEAN = TRUE
    );

-- Function to hard delete old soft-deleted records (called by pg_cron)
CREATE OR REPLACE FUNCTION hard_delete_old_records()
RETURNS INTEGER LANGUAGE plpgsql AS $$
DECLARE
    deleted_count INTEGER := 0;
BEGIN
    -- Hard delete OPERADOR records older than 30 days
    DELETE FROM operador
    WHERE deleted_at IS NOT NULL
    AND deleted_at < NOW() - INTERVAL '30 days';
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    
    -- Hard delete PAGAMENTO records older than 30 days
    DELETE FROM pagamento
    WHERE deleted_at IS NOT NULL
    AND deleted_at < NOW() - INTERVAL '30 days';
    GET DIAGNOSTICS deleted_count = deleted_count + ROW_COUNT;
    
    RETURN deleted_count;
END $$;

-- ============================================================
-- PROCEDURES DE NEGÓCIO (RN01 - RN05)
-- ============================================================

-- Procedure: registrar_entrada
-- RN03: Uma vaga não pode ter mais de uma movimentação ativa
-- RN04: Um veículo não pode ter mais de uma movimentação ativa
-- RN05: Vaga bloqueada não recebe entrada
CREATE OR REPLACE PROCEDURE registrar_entrada(
    p_veiculo_id BIGINT,
    p_vaga_id BIGINT,
    p_operador_id BIGINT
)
LANGUAGE plpgsql AS $$
DECLARE
    v_vaga_status status_vaga;
    v_vaga_categoria BIGINT;
    v_mov_ativa INTEGER;
    v_veic_ativa INTEGER;
    v_mov_id UUID;
BEGIN
    SELECT status, categoria_id INTO v_vaga_status, v_vaga_categoria
    FROM vaga WHERE vaga_id = p_vaga_id AND tenant_id = current_setting('app.current_tenant_id')::BIGINT;

    IF v_vaga_status IS NULL THEN
        RAISE EXCEPTION 'PARKING-001: Vaga % não encontrada', p_vaga_id USING ERRCODE = 'P0001';
    END IF;

    IF v_vaga_status = 'BLOQUEADA' THEN
        RAISE EXCEPTION 'PARKING-005: Vaga % está bloqueada', p_vaga_id USING ERRCODE = 'P0001';
    END IF;

    SELECT COUNT(*) INTO v_mov_ativa
    FROM movimentacao
    WHERE vaga_id = p_vaga_id AND saida IS NULL
      AND tenant_id = current_setting('app.current_tenant_id')::BIGINT;

    IF v_mov_ativa > 0 THEN
        RAISE EXCEPTION 'PARKING-003: Vaga % já está ocupada', p_vaga_id USING ERRCODE = 'P0001';
    END IF;

    SELECT COUNT(*) INTO v_veic_ativa
    FROM movimentacao
    WHERE veiculo_id = p_veiculo_id AND saida IS NULL
      AND tenant_id = current_setting('app.current_tenant_id')::BIGINT;

    IF v_veic_ativa > 0 THEN
        RAISE EXCEPTION 'PARKING-004: Veículo % já tem movimentação ativa', p_veiculo_id USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO movimentacao (tenant_id, veiculo_id, vaga_id, entrada)
    VALUES (current_setting('app.current_tenant_id')::BIGINT, p_veiculo_id, p_vaga_id, NOW())
    RETURNING movimentacao_id INTO v_mov_id;

    UPDATE vaga SET status = 'OCUPADA', atualizado_em = NOW()
    WHERE vaga_id = p_vaga_id;

    INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
    VALUES (v_mov_id, p_operador_id, 'ENTRADA', current_setting('app.current_tenant_id')::BIGINT);
END $$;

-- Procedure: registrar_saida
-- RN01: Carência de 15 min isenta
-- RN02: Primeira hora + frações de 30 min, teto 12h (R$ 98,00)
CREATE OR REPLACE PROCEDURE registrar_saida(
    p_veiculo_id BIGINT,
    p_operador_id BIGINT
)
LANGUAGE plpgsql AS $$
DECLARE
    v_mov_id UUID;
    v_vaga_id BIGINT;
    v_categoria_id BIGINT;
    v_entrada TIMESTAMPTZ;
    v_minutos INTEGER;
    v_valor_primeira_hora NUMERIC(10,2);
    v_valor_fracao NUMERIC(10,2);
    v_valor_cobrado NUMERIC(10,2);
BEGIN
    SELECT m.movimentacao_id, m.vaga_id, m.entrada, v.categoria_id
    INTO v_mov_id, v_vaga_id, v_entrada, v_categoria_id
    FROM movimentacao m
    JOIN vaga v ON v.vaga_id = m.vaga_id
    WHERE m.veiculo_id = p_veiculo_id AND m.saida IS NULL
      AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT;

    IF v_mov_id IS NULL THEN
        RAISE EXCEPTION 'PARKING-006: Nenhuma movimentação ativa para o veículo %', p_veiculo_id USING ERRCODE = 'P0001';
    END IF;

    v_minutos := EXTRACT(EPOCH FROM (NOW() - v_entrada)) / 60;

    SELECT valor_primeira_hora, valor_fracao_30min
    INTO v_valor_primeira_hora, v_valor_fracao
    FROM categoria_vaga
    WHERE categoria_id = v_categoria_id
      AND tenant_id = current_setting('app.current_tenant_id')::BIGINT;

    IF v_minutos <= 15 THEN
        v_valor_cobrado := 0;
    ELSE
        IF v_minutos > 720 THEN
            v_minutos := 720;
        END IF;

        IF v_minutos <= 60 THEN
            v_valor_cobrado := v_valor_primeira_hora;
        ELSE
            v_valor_cobrado := v_valor_primeira_hora +
                CEIL((v_minutos - 60) / 30)::INTEGER * v_valor_fracao;
        END IF;

        IF v_valor_cobrado > 98.00 THEN
            v_valor_cobrado := 98.00;
        END IF;
    END IF;

    UPDATE movimentacao
    SET saida = NOW(),
        minutos_permanencia = v_minutos,
        valor_cobrado = v_valor_cobrado,
        atualizado_em = NOW()
    WHERE movimentacao_id = v_mov_id;

    UPDATE vaga SET status = 'LIVRE', atualizado_em = NOW()
    WHERE vaga_id = v_vaga_id;

    INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
    VALUES (v_mov_id, p_operador_id, 'SAIDA', current_setting('app.current_tenant_id')::BIGINT);

    IF v_valor_cobrado > 0 THEN
        INSERT INTO pagamento (tenant_id, movimentacao_id, valor)
        VALUES (current_setting('app.current_tenant_id')::BIGINT, v_mov_id, v_valor_cobrado);
    END IF;
END $$;

-- ============================================================
-- TRIGGER DE AUDITORIA DE VAGA (log_auditoria_vaga)
-- ============================================================

CREATE OR REPLACE FUNCTION audit_vaga_status()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO log_auditoria_vaga (
            tenant_id, vaga_id, status_anterior, status_novo, operador_id
        )
        VALUES (
            NEW.tenant_id,
            NEW.vaga_id,
            OLD.status,
            NEW.status,
            current_setting('app.last_operador_id', true)::BIGINT
        );
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trigger_audit_vaga_status
    BEFORE UPDATE ON vaga
    FOR EACH ROW EXECUTE FUNCTION audit_vaga_status();

-- Grant execute on procedures
GRANT EXECUTE ON PROCEDURE registrar_entrada(BIGINT, BIGINT, BIGINT) TO parking_user;
GRANT EXECUTE ON PROCEDURE registrar_saida(BIGINT, BIGINT) TO parking_user;

-- Function to create future partitions for MOVIMENTACAO
CREATE OR REPLACE FUNCTION create_future_partitions(years_ahead INT DEFAULT 2)
RETURNS VOID LANGUAGE plpgsql AS $$
DECLARE
    start_year INT := EXTRACT(YEAR FROM CURRENT_DATE)::INT;
    end_year INT := start_year + years_ahead;
    partition_start DATE;
    partition_end DATE;
    partition_name TEXT;
    partition_exists BOOLEAN;
BEGIN
    FOR y IN start_year..end_year LOOP
        partition_start := MAKE_DATE(y, 1, 1);
        partition_end := MAKE_DATE(y + 1, 1, 1);
        partition_name := 'movimentacao_y' || y;
        
        -- Check if partition already exists
        SELECT EXISTS (
            SELECT 1 FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relname = partition_name AND n.nspname = 'public'
        ) INTO partition_exists;
        
        IF NOT partition_exists THEN
            EXECUTE FORMAT(
                'CREATE TABLE %I PARTITION OF movimentacao FOR VALUES FROM (%L) TO (%L)',
                partition_name, partition_start, partition_end
            );
            
            -- Enable RLS on new partition
            EXECUTE FORMAT('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', partition_name);
            EXECUTE FORMAT(
                'CREATE POLICY %I_isolation ON %I USING (tenant_id = current_setting(''app.current_tenant_id'')::BIGINT)',
                partition_name, partition_name
            );
            
            -- Create indexes on new partition
            EXECUTE FORMAT('CREATE INDEX idx_%I_veiculo_entrada ON %I (tenant_id, veiculo_id, entrada)', partition_name, partition_name);
            EXECUTE FORMAT('CREATE INDEX idx_%I_vaga_entrada ON %I (tenant_id, vaga_id, entrada)', partition_name, partition_name);
            EXECUTE FORMAT('CREATE INDEX idx_%I_ativa ON %I (tenant_id, veiculo_id) WHERE saida IS NULL', partition_name, partition_name);
            
            RAISE NOTICE 'Created partition % for year %', partition_name, y;
        END IF;
    END LOOP;
END $$;

-- Function to detach and archive old partitions (optional, for very old data)
CREATE OR REPLACE FUNCTION detach_old_partitions(years_to_keep INT DEFAULT 5)
RETURNS TEXT[] LANGUAGE plpgsql AS $$
DECLARE
    cutoff_date DATE := MAKE_DATE(EXTRACT(YEAR FROM CURRENT_DATE)::INT - years_to_keep, 1, 1);
    detached_partitions TEXT[] := '{}';
    partition_record RECORD;
BEGIN
    FOR partition_record IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_inherits i ON i.inhrelid = c.oid
        JOIN pg_class p ON p.oid = i.inhparent
        WHERE p.relname = 'movimentacao'
        AND n.nspname = 'public'
        AND c.relname LIKE 'movimentacao_y%'
    LOOP
        -- Extract year from partition name
        DECLARE
            partition_year INT := SUBSTRING(partition_record.relname FROM 'movimentacao_y(\d+)')::INT;
            partition_start DATE := MAKE_DATE(partition_year, 1, 1);
        BEGIN
            IF partition_start < cutoff_date THEN
                -- Detach partition (becomes standalone table)
                EXECUTE FORMAT('ALTER TABLE movimentacao DETACH PARTITION %I', partition_record.relname);
                detached_partitions := array_append(detached_partitions, partition_record.relname);
                RAISE NOTICE 'Detached old partition: %', partition_record.relname;
            END IF;
        END;
    END LOOP;
    
    RETURN detached_partitions;
END $$;

-- Grant execute permissions
GRANT EXECUTE ON FUNCTION create_future_partitions(INT) TO parking_user;
GRANT EXECUTE ON FUNCTION detach_old_partitions(INT) TO parking_user;

-- ============================================================
-- LOG_AUDITORIA_VAGA Archive Job (6 months retention)
-- ============================================================

-- Archive table for old audit logs (partitioned by year for easy cleanup)
CREATE TABLE log_auditoria_vaga_archive (
    LIKE log_auditoria_vaga INCLUDING ALL
) PARTITION BY RANGE (data_alteracao);

-- Enable RLS on archive table
ALTER TABLE log_auditoria_vaga_archive ENABLE ROW LEVEL SECURITY;
CREATE POLICY log_auditoria_archive_isolation ON log_auditoria_vaga_archive
    USING (tenant_id = current_setting('app.current_tenant_id')::BIGINT);

-- Create yearly archive partitions
DO $$
DECLARE
    start_year INT := EXTRACT(YEAR FROM CURRENT_DATE)::INT - 2;
    end_year INT := EXTRACT(YEAR FROM CURRENT_DATE)::INT + 1;
    partition_start DATE;
    partition_end DATE;
    partition_name TEXT;
BEGIN
    FOR y IN start_year..end_year LOOP
        partition_start := MAKE_DATE(y, 1, 1);
        partition_end := MAKE_DATE(y + 1, 1, 1);
        partition_name := 'log_auditoria_vaga_archive_y' || y;
        
        EXECUTE FORMAT(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF log_auditoria_vaga_archive FOR VALUES FROM (%L) TO (%L)',
            partition_name, partition_start, partition_end
        );
        
        EXECUTE FORMAT('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', partition_name);
        EXECUTE FORMAT(
            'CREATE POLICY %I_isolation ON %I USING (tenant_id = current_setting(''app.current_tenant_id'')::BIGINT)',
            partition_name, partition_name
        );
        
        EXECUTE FORMAT('CREATE INDEX IF NOT EXISTS idx_%I_vaga_data ON %I (tenant_id, vaga_id, data_alteracao)', partition_name, partition_name);
    END LOOP;
END $$;

-- Function to archive old audit logs (older than 6 months)
CREATE OR REPLACE FUNCTION archive_old_audit_logs()
RETURNS INTEGER LANGUAGE plpgsql AS $$
DECLARE
    cutoff_date TIMESTAMPTZ := NOW() - INTERVAL '6 months';
    archived_count INTEGER := 0;
    partition_name TEXT;
    partition_start DATE;
    partition_end DATE;
BEGIN
    -- Move old records to archive partitions
    -- This uses INSERT ... SELECT with ON CONFLICT DO NOTHING to avoid duplicates
    INSERT INTO log_auditoria_vaga_archive
    SELECT * FROM log_auditoria_vaga
    WHERE data_alteracao < cutoff_date
    ON CONFLICT DO NOTHING;
    
    GET DIAGNOSTICS archived_count = ROW_COUNT;
    
    -- Delete archived records from main table
    DELETE FROM log_auditoria_vaga
    WHERE data_alteracao < cutoff_date;
    
    RAISE NOTICE 'Archived % audit log records older than %', archived_count, cutoff_date;
    
    RETURN archived_count;
END $$;

-- Function to drop very old archive partitions (older than 2 years)
CREATE OR REPLACE FUNCTION drop_old_archive_partitions(years_to_keep INT DEFAULT 2)
RETURNS TEXT[] LANGUAGE plpgsql AS $$
DECLARE
    cutoff_date DATE := MAKE_DATE(EXTRACT(YEAR FROM CURRENT_DATE)::INT - years_to_keep, 1, 1);
    dropped_partitions TEXT[] := '{}';
    partition_record RECORD;
BEGIN
    FOR partition_record IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_inherits i ON i.inhrelid = c.oid
        JOIN pg_class p ON p.oid = i.inhparent
        WHERE p.relname = 'log_auditoria_vaga_archive'
        AND n.nspname = 'public'
        AND c.relname LIKE 'log_auditoria_vaga_archive_y%'
    LOOP
        DECLARE
            partition_year INT := SUBSTRING(partition_record.relname FROM 'log_auditoria_vaga_archive_y(\d+)')::INT;
            partition_start DATE := MAKE_DATE(partition_year, 1, 1);
        BEGIN
            IF partition_start < cutoff_date THEN
                EXECUTE FORMAT('DROP TABLE IF EXISTS %I', partition_record.relname);
                dropped_partitions := array_append(dropped_partitions, partition_record.relname);
                RAISE NOTICE 'Dropped old archive partition: %', partition_record.relname;
            END IF;
        END;
    END LOOP;
    
    RETURN dropped_partitions;
END $$;

-- Grant execute permissions
GRANT EXECUTE ON FUNCTION archive_old_audit_logs() TO parking_user;
GRANT EXECUTE ON FUNCTION drop_old_archive_partitions(INT) TO parking_user;
-- Enable pg_cron extension
CREATE EXTENSION IF NOT EXISTS pg_cron;

-- Grant usage on cron schema
GRANT USAGE ON SCHEMA cron TO parking_user;
GRANT ALL ON ALL TABLES IN SCHEMA cron TO parking_user;
GRANT ALL ON ALL SEQUENCES IN SCHEMA cron TO parking_user;

-- Job: Create future partitions for MOVIMENTACAO (runs monthly on 1st at 2 AM)
SELECT cron.schedule(
    'create-future-partitions',
    '0 2 1 * *',
    $$SELECT create_future_partitions(2);$$
);

-- Job: Hard delete old soft-deleted records (runs daily at 3 AM)
SELECT cron.schedule(
    'hard-delete-old-records',
    '0 3 * * *',
    $$SELECT hard_delete_old_records();$$
);

-- Job: Archive old audit logs (runs daily at 4 AM)
SELECT cron.schedule(
    'archive-old-audit-logs',
    '0 4 * * *',
    $$SELECT archive_old_audit_logs();$$
);

-- Job: Drop old archive partitions (runs monthly on 1st at 5 AM)
SELECT cron.schedule(
    'drop-old-archive-partitions',
    '0 5 1 * *',
    $$SELECT drop_old_archive_partitions(2);$$
);

-- Job: Refresh materialized views if any (runs hourly)
-- SELECT cron.schedule(
--     'refresh-materialized-views',
--     '0 * * * *',
--     $$REFRESH MATERIALIZED VIEW CONCURRENTLY some_view;$$
-- );

-- View scheduled jobs
-- SELECT * FROM cron.job;