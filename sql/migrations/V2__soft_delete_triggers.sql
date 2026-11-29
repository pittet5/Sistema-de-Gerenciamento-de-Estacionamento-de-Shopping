-- V2__soft_delete_triggers.sql
-- Soft delete implementation for PAGAMENTO and OPERADOR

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

-- Grant execute permission
GRANT EXECUTE ON FUNCTION hard_delete_old_records() TO parking_user;