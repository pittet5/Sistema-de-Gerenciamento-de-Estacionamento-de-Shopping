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
- der/ (puml, mmd, png pendente)
- docker-compose.yml (postgres, testes, app, web, performance profiles)

## Phase Status

**Phase 1 (Database) — FEITO com pendências de qualidade**
- `postgresql/01_ddl.sql`: 11 tabelas, 2 ENUM, RLS por tenant, partição anual de `movimentacao` (3 partições via procedures)
- `postgresql/02_inserts.sql`: seed tenant, 4 categorias, operador admin (sem vagas/veículos/movimentações de exemplo)
- `postgresql/03_consultas.sql`: Q01–Q10 (JOIN, agregação, CTE, FILTER, UNION ALL) — **sem window function e sem NOT EXISTS** (apenas em `python/web/services.py`)
- `postgresql/04_indices.sql`: 10 índices + índices de partição + parciais `WHERE saida IS NULL`
- `procedures/postgresql_procedures.sql`: `registrar_entrada`, `registrar_saida` (RN01–RN05, `RAISE EXCEPTION P0001`, sem `COMMIT`), trigger `audit_vaga_status`, soft delete, `pg_cron` agendamentos
- Pendente DDL: constraints nomeadas (`pk_`/`uk_`/`fk_`/`ck_`), `ON DELETE` explícito em toda FK, `CHECK` constraints

**Phase 2 (Tests) — FEITO**
- 9 pytest files: `conftest.py`, `test_ddl.py`, `test_dados.py`, `test_procedures.py` (RN01–05), `test_triggers.py`, `test_consultas.py`, `test_indices.py`, `test_concorrencia.py`, `test_app_python.py`
- Rodar: `docker compose --profile test up testes` (ou `run --rm testes`)

**Phase 3 (Python App) — FEITO**
- `python/estacionamento_app.py`: 4 CLI funcs (entrada, saída, vagas, relatório) + SAVEPOINT/Decimal/pool
- `python/web/`: Flask app (templates, static), `create_app`, bind `%s`, CSRF, `FOR UPDATE SKIP LOCKED`, preview `Decimal`, erro de negócio `P0001`
- Imports já corrigidos: `from config import settings`, `from db import ...`, `from pricing import ...`, `from errors import ...` (sem pacote `parking_control`)

**Phase 4 (Perf/Mutation) — FEITO com pendência de medição**
- `performance/carga.sql`: 200k movimentações, 50k veículos
- `performance/medir.py`: 10Q × 100 iterações, EXPLAIN ANALYZE, CSV/JSON
- `scripts/mutacao.py`: 7 mutants, killed/survived report
- Pendente: `performance/explain_antes_depois.txt` com planos REAIS antes/depois

**Phase 5 (Docs/DER) — FEITO com PNG pendente**
- `README.md`: reescrito no estilo DespensaViva (7 blocos + Uso de IA)
- `CHANGELOG.md`: Keep a Changelog
- `der/estacionamento.puml`, `der/estacionamento.mmd`: prontos
- `der/estacionamento.png`: **PENDENTE** (gerar com `java -jar plantuml.jar der/estacionamento.puml` ou `mmdc -i der/estacionamento.mmd -o der/estacionamento.png`)

## CORREÇÕES PENDENTES (imports + Dockerfile)
Já aplicadas nos arquivos lidos:
- `python/*.py` e `python/web/*.py` usam imports diretos (`from config import settings`, etc.), sem pacote `parking_control`.
- `docker/Dockerfile.python` não tem `COPY tests/ /tests/` (volume `./tests:/tests` já monta no compose).
- `docker-compose.yml` aponta `gunicorn ... web:create_app` (perfil web).

Comando para rodar testes: `docker compose --profile test up testes`.

## Próximos passos (qualidade A3)
1. Nomear constraints, `ON DELETE` explícito, `CHECK` no `01_ddl.sql`.
2. Acrescentar window function (2+) e `NOT EXISTS` (1+) em `03_consultas.sql`.
3. `02_inserts.sql`: vagas, veículos, movimentações relativas a hoje + fronteiras.
4. Gerar `der/estacionamento.png`.
5. `performance/explain_antes_depois.txt`: planos e tempos reais.
6. Alinhar app aos nomes de coluna reais do DDL (`minutos_permanencia`, `valor_cobrado`, UUID).
7. `docker/init-postgresql.sh` executado na inicialização (DDL → inserts → índices → procedures).
