#!/bin/bash
# init-postgresql.sh
# Runs PostgreSQL initialization scripts in order

set -e

echo "=== PostgreSQL Initialization Started ==="

# Wait for PostgreSQL to be ready
until pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do
  echo "Waiting for PostgreSQL..."
  sleep 2
done

echo "PostgreSQL is ready. Running initialization scripts..."

# Run scripts in order
for script in /docker-entrypoint-initdb.d/01_ddl.sql \
              /docker-entrypoint-initdb.d/02_inserts.sql \
              /docker-entrypoint-initdb.d/03_consultas.sql \
              /docker-entrypoint-initdb.d/04_indices.sql; do
  if [ -f "$script" ]; then
    echo "Running $script..."
    psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$script"
  else
    echo "WARNING: $script not found, skipping"
  fi
done

# Run procedures
if [ -d "/docker-entrypoint-initdb.d/procedures" ]; then
  for proc in /docker-entrypoint-initdb.d/procedures/*.sql; do
    if [ -f "$proc" ]; then
      echo "Running procedure $proc..."
      psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$proc"
    fi
  done
fi

echo "=== PostgreSQL Initialization Completed ==="