# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-03

### Added - Phase 1: Database Foundation
- PostgreSQL 17 schema with 10 tables (tenant, cliente, veiculo, categoria_vaga, vaga, operador, movimentacao, movimentacao_operador, pagamento, log_auditoria_vaga, log_auditoria_vaga_archive)
- Enum types: `status_vaga` (LIVRE, OCUPADA, BLOQUEADA), `papel_operacional` (ENTRADA, SAIDA)
- Row Level Security (RLS) on all tables with tenant isolation policies
- Partitioned `movimentacao` table by year (entrada) with 3 initial partitions
- Archive table `log_auditoria_vaga_archive` partitioned by year
- 10 analytical queries (vagas livres, movimentações ativas, faturamento, tempo médio, ocupação, PCD, top veículos, receita operador, alertas, auditoria)
- 10 indexes + partition indexes + partial unique indexes for RN03/RN04
- Seed data: default tenant, 4 categoria_vaga (Carro, Moto, Carro PCD, Moto PCD), admin operador

### Added - Phase 2: Comprehensive Test Suite
- `conftest.py`: psycopg3 connection pool fixture with tenant context
- `test_ddl.py`: 11 tables, PK/FK/UK constraints, enums, RLS policies, partitions
- `test_dados.py`: Seed counts, FK integrity, unique constraints per tenant
- `test_procedures.py`: RN01-RN05 business rules (carência 15min, teto 12h/98, vaga única, veículo único, vaga bloqueada)
- `test_triggers.py`: updated_at auto-update, tenant_id auto-set, soft_delete (operador/pagamento), audit log on vaga status change
- `test_consultas.py`: All 10 queries return expected columns with data validation
- `test_indices.py`: 10 base indexes + partition indexes + partial indexes verified
- `test_concorrencia.py`: 2-session race conditions (FOR UPDATE SKIP LOCKED, unique partial indexes)
- `test_app_python.py`: End-to-end CLI app flow with Decimal precision and SAVEPOINT

### Added - Phase 3: Python CLI Application
- `python/estacionamento_app.py`: psycopg3 pool, Decimal for money, SAVEPOINT per call
- `registrar_entrada(placa, vaga_codigo)`: Calls procedure, returns movement dict
- `registrar_saida(placa)`: Calls procedure, calculates value (RN01/RN02), returns movement with valor
- `listar_vagas_livres(categoria_id?)`: Lists free spots with optional category filter
- `relatorio_faturamento(inicio, fim)`: Revenue aggregation by category/day

### Added - Phase 4: Performance & Mutation Testing
- `performance/carga.sql`: 200k movimentações, 50k veículos, 1k vagas, realistic distribution
- `performance/medir.py`: 10 queries ×100 iterations, EXPLAIN ANALYZE, CSV/JSON output with statistics
- `scripts/mutacao.py`: 7 mutants injecting defects (remove carência, remove teto, drop constraints, break procedures), runs pytest, reports killed/survived with mutation score

### Added - Phase 5: Documentation & DER
- `der/estacionamento.puml`: Unified PlantUML (classes + sequence + activities)
- `der/estacionamento.mmd`: Mermaid ER + sequence + flowchart
- `README.md`: Complete documentation (architecture, rules, run commands, test coverage, performance, mutation, DER, IA notes)
- `CHANGELOG.md`: This file

### Technical Details
- **Stack**: PostgreSQL 17, Python 3.12, psycopg3, pytest, Docker Compose
- **Multi-tenant**: RLS with `app.current_tenant_id` session variable
- **Soft delete**: `deleted_at` on operador/pagamento with admin override via `app.is_admin`
- **Audit**: Automatic log_auditoria_vaga on vaga status changes
- **Partitioning**: Yearly partitions for movimentacao + archive with pg_cron automation
- **Concurrency**: FOR UPDATE SKIP LOCKED + partial unique indexes prevent races
- **Precision**: Decimal for all monetary values, no float

### Infrastructure
- `docker-compose.yml`: 4 profiles (postgres, test, app, performance) + pgAdmin
- `docker/init-postgresql.sh`: Ordered initialization (DDL → inserts → consultas → indices → procedures)
- `docker/Dockerfile.python`: Python 3.12 slim with psycopg3, pytest
- `docker/Dockerfile` + `docker-compose.web.yml`: Legacy web app (Flask) preserved

---

## [Unreleased]

### Planned
- Web UI integration tests (existing Flask app in `app/`)
- Materialized views for dashboard metrics
- Read replica configuration for reporting queries
- Automated partition management via pg_partman
- OpenTelemetry tracing for query performance
- CI/CD pipeline with mutation testing gate