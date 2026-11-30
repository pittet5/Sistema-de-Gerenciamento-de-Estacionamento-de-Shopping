# Agent Configuration

## Caveman Mode
Use caveman skill for all responses in this session. Terse, direct, technical substance only.

Rules:
- Answer first, then reason, then next step
- No ceremony, greetings, or pleasantries
- Short words, drop articles when meaning preserved
- One idea per sentence, 20 words max
- Code, paths, numbers, errors verbatim
- No text between routine tool calls

## Tech Stack
- PostgreSQL 17 (Docker)
- Python 3.12
- psycopg 3 (driver)

## Project Structure
Follow DespensaViva structure (class32/a3-despensaviva) adapted for PostgreSQL-only:
- postgresql/ (01_ddl, 02_inserts, 03_consultas, 04_indices)
- procedures/postgresql_procedures.sql
- tests/ (pytest parametrized)
- performance/ (carga, medir.py, explain)
- python/ (app with psycopg3)
- scripts/mutacao.py
- der/ (puml, mmd, png)
- docker-compose.yml (postgres, testes, app-python profiles)

## Phase 1 Status: COMPLETE
- postgresql/ renamed, 03_consultas.sql created (10 queries)
- docker-compose.yml updated with testes, app-python, performance profiles
- docker/init-postgresql.sh, Dockerfile.python created
- python/requirements.txt created

## NEXT PHASES (in order)

### Phase 2: Tests (tests/)
- conftest.py (db_connection fixture)
- test_ddl.py (8 tables, constraints, RLS, partitions)
- test_dados.py (seed counts, FK integrity)
- test_procedures.py (RN01-RN05: carência, cobrança, vaga única, veículo único, bloqueada)
- test_triggers.py (updated_at, tenant_id, soft_delete, audit)
- test_consultas.py (10 queries return expected)
- test_indices.py (10 indexes exist)
- test_concorrencia.py (2 sessions: same vaga + same veículo)
- test_app_python.py (app flow, Decimal, SAVEPOINT)

### Phase 3: Python App (python/estacionamento_app.py)
- registrar_entrada(placa, vaga_codigo)
- registrar_saida(placa) → calcula valor (RN01, RN02)
- listar_vagas_livres(categoria_id?)
- relatorio_faturamento(inicio, fim)
- Uses Decimal, SAVEPOINT per call, psycopg3 pool

### Phase 4: Performance & Mutation
- performance/carga.sql (200k movs, 50k veículos)
- performance/medir.py (10 queries ×100, EXPLAIN ANALYZE before/after indexes)
- scripts/mutacao.py (inject defects, re-run tests, report killed/survived)

### Phase 5: Documentation & DER
- der/estacionamento.puml + .mmd + .png (unified from 3 diagrams)
- README.md (full: como rodar, domínio RN01-05, DER, estrutura, testes, performance, IA)
- CHANGELOG.md (initial entry)