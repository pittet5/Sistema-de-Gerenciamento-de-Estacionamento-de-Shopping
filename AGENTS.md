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

## Phase 1-5 Status: ALL COMPLETE
- **Phase 1 (Database)**: postgresql/ (01_ddl, 02_inserts, 03_consultas, 04_indices), procedures/, docker-compose.yml (4 profiles), docker/init-postgresql.sh, Dockerfile.python
- **Phase 2 (Tests)**: 9 pytest files (conftest, test_ddl, test_dados, test_procedures RN01-05, test_triggers, test_consultas, test_indices, test_concorrencia, test_app_python)
- **Phase 3 (Python App)**: estacionamento_app.py (4 CLI funcs + SAVEPOINT/Decimal/pool), full web app in python/web/ (Flask, templates, static)
- **Phase 4 (Perf/Mutation)**: performance/carga.sql (200k movs, 50k veics), medir.py (10Q×100, EXPLAIN ANALYZE), scripts/mutacao.py (7 mutants, killed/survived report)
- **Phase 5 (Docs/DER)**: README.md, CHANGELOG.md, der/estacionamento.puml, der/estacionamento.mmd ⚠️ **PENDING: der/estacionamento.png**

## NEXT ACTION (optional)
- Generate unified PNG: `java -jar plantuml.jar der/estacionamento.puml` or `mmdc -i der/estacionamento.mmd -o der/estacionamento.png`