-- V5__pg_cron_jobs.sql
-- Scheduled maintenance jobs using pg_cron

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