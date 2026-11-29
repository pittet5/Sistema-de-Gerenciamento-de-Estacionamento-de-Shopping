-- V4__partition_maintenance.sql
-- Partition maintenance for MOVIMENTACAO (yearly partitions)
-- Archive job for LOG_AUDITORIA_VAGA (6 months retention)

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