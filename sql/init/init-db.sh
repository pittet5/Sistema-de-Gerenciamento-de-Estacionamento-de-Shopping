#!/bin/bash
# init-db.sh - Initialization script for PostgreSQL container
# Runs on first container startup via docker-entrypoint-initdb.d

set -e

# Wait for PostgreSQL to be ready
until pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do
    echo "Waiting for PostgreSQL to be ready..."
    sleep 2
done

# Enable pg_cron extension (requires shared_preload_libraries)
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<-EOSQL
    CREATE EXTENSION IF NOT EXISTS pg_cron;
    GRANT USAGE ON SCHEMA cron TO parking_user;
    GRANT ALL ON ALL TABLES IN SCHEMA cron TO parking_user;
EOSQL

# Run Flyway migrations if flyway is available
if command -v flyway &> /dev/null; then
    echo "Running Flyway migrations..."
    flyway -url="jdbc:postgresql://localhost:5432/$POSTGRES_DB" \
           -user="$POSTGRES_USER" \
           -password="$POSTGRES_PASSWORD" \
           -locations="filesystem:/migrations" \
           migrate
else
    echo "Flyway not found, applying migrations manually..."
    # Apply migrations in order
    for migration in /migrations/V*.sql; do
        if [ -f "$migration" ]; then
            echo "Applying $migration..."
            psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$migration"
        fi
    done
fi

echo "Database initialization complete!"