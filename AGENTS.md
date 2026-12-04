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

## CORREÇÕES PENDENTES (imports + Dockerfile)
**Problema:** `ModuleNotFoundError: No module named 'parking_control'` e `ImportError: attempted relative import with no known parent package`.
**Causa:** pacote Python está em `python/` (montado em `/app`), mas 10 arquivos importam o pacote inexistente `parking_control`. `docker/Dockerfile.python:26` faz `COPY tests/ /tests/` que conflita com o volume `./tests:/tests` do compose.

| Arquivo | Linha | Import atual | Import correto |
|---|---|---|---|
| `python/estacionamento_app.py` | 12 | `from parking_control.config import settings` | `from config import settings` |
| `python/estacionamento_app.py` | 13 | `from parking_control.db import get_pool, tx` | `from db import get_pool, tx` |
| `python/estacionamento_app.py` | 14 | `from parking_control.pricing import calcular_valor` | `from pricing import calcular_valor` |
| `python/estacionamento_app.py` | 251 | `from parking_control.db import close_pool` | `from db import close_pool` |
| `python/web/config.py` | 4 | `from parking_control.config import settings` | `from config import settings` |
| `python/web/db.py` | 9 | `from parking_control.config import settings` | `from config import settings` |
| `python/web/db.py` | 10 | `from parking_control.db import get_pool` | `from db import get_pool` |
| `python/web/db.py` | 11 | `from parking_control.errors import translate_db_error` | `from errors import translate_db_error` |
| `python/web/errors.py` | 3 | `from parking_control.errors import BusinessError, translate_db_error` | `from errors import BusinessError, translate_db_error` |
| `python/web/pricing.py` | 3 | `from parking_control.pricing import calcular_valor, calcular_valor_previa` | `from pricing import calcular_valor, calcular_valor_previa` |
| `docker-compose.yml` | 144 | `gunicorn ... parking_control.web:create_app` | `gunicorn ... web:create_app` |
| `docker/Dockerfile.python` | 26 | `COPY tests/ /tests/` | remover (volume já monta `./tests:/tests`) |

**Comando para rodar testes após correção:** `docker compose --profile test up testes` (ou `docker compose --profile test run --rm testes`)

**9 arquivos de teste:** `conftest.py`, `test_ddl.py`, `test_dados.py`, `test_procedures.py` (RN01-05), `test_triggers.py`, `test_consultas.py`, `test_indices.py`, `test_concorrencia.py`, `test_app_python.py`