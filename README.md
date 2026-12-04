# Parking Control - Sistema de Gerenciamento de Estacionamento de Shopping

Sistema completo de controle de estacionamento com PostgreSQL 17, Python 3.12 e psycopg3.

## Arquitetura

```
├── postgresql/           # Schema SQL (DDL, seeds, consultas, índices)
│   ├── 01_ddl.sql       # 10 tabelas, enums, RLS, partições
│   ├── 02_inserts.sql   # Dados iniciais (tenant, categorias, operador)
│   ├── 03_consultas.sql # 10 consultas analíticas
│   └── 04_indices.sql   # 10 índices + índices de partições
├── procedures/
│   └── postgresql_procedures.sql # Triggers, procedures, pg_cron jobs
├── python/
│   ├── estacionamento_app.py     # CLI app (psycopg3 pool, Decimal, SAVEPOINT)
│   └── requirements.txt
├── tests/                # Pytest suite (9 arquivos)
│   ├── conftest.py       # Fixture pool + tenant context
│   ├── test_ddl.py       # Tabelas, constraints, RLS, partições
│   ├── test_dados.py     # Seeds, FK integrity, uniques
│   ├── test_procedures.py# RN01-RN05 (carência, teto, vaga única, veículo único, bloqueada)
│   ├── test_triggers.py  # updated_at, tenant_id, soft_delete, audit
│   ├── test_consultas.py # 10 queries retornam colunas esperadas
│   ├── test_indices.py   # 10 índices existem
│   ├── test_concorrencia.py # 2 sessões: mesma vaga + mesmo veículo
│   └── test_app_python.py # End-to-end CLI app
├── performance/
│   ├── carga.sql         # 200k movimentações, 50k veículos
│   └── medir.py          # 10 queries ×100, EXPLAIN ANALYZE, CSV/JSON
├── scripts/
│   └── mutacao.py        # Mutation testing (injeta defeitos, reporta killed/survived)
├── der/
│   ├── estacionamento.puml   # PlantUML unificado (classes + sequência + atividades)
│   └── estacionamento.mmd    # Mermaid (ER + sequence + flowchart)
├── docker/
│   ├── Dockerfile.python
│   └── init-postgresql.sh
├── docker-compose.yml    # Profis: postgres, test, app, performance
└── README.md
```

## Regras de Negócio (RN01-RN05)

| Regra | Descrição | Implementação |
|-------|-----------|---------------|
| **RN01** | Carência 15 min: isento | `calcular_valor_cobrado()` retorna 0 se minutos ≤ 15 |
| **RN02** | Teto diária 12h: R$ 98,00 | `LEAST(valor_calculado, 98.00)` na function |
| **RN03** | Vaga única ativa | Índice único parcial `uq_vaga_ativa (vaga_id WHERE saida IS NULL)` |
| **RN04** | Veículo único ativo | Índice único parcial `uq_veiculo_ativo (veiculo_id WHERE saida IS NULL)` |
| **RN05** | Vaga bloqueada não aceita entrada | Trigger `check_vaga_bloqueada()` + validação na procedure |

## Como Rodar

### Pré-requisitos
- Docker + Docker Compose
- PostgreSQL 17 (container)
- Python 3.12 (container)

### Subir banco + pgAdmin
```bash
docker compose up -d postgres pgadmin
```
- PostgreSQL: `localhost:5432` (user: `parking_user`, pass: `parking_pass`, db: `parking_control`)
- pgAdmin: `localhost:5050` (admin@parking.local / admin)

### Rodar testes
```bash
docker compose --profile test up --build testes
```

### Rodar app CLI
```bash
docker compose --profile app up --build app-python
# Ou localmente:
cd python && pip install -r requirements.txt
python estacionamento_app.py entrada ABC1234 A001
python estacionamento_app.py saida ABC1234
python estacionamento_app.py vagas --categoria 1
python estacionamento_app.py relatorio 2026-01-01 2026-01-31
```

### Performance + Carga
```bash
# Carregar dados de teste (200k movs, 50k veículos)
docker compose exec postgres psql -U parking_user -d parking_control -f /docker-entrypoint-initdb.d/performance/carga.sql

# Medir queries (100 iterações cada)
docker compose --profile performance up --build performance
```

### Mutation Testing
```bash
docker compose --profile test up --build testes
# Dentro do container:
cd /scripts && python mutacao.py
# Gera mutation_report.json com score
```

## Estrutura do Banco

### Tabelas Principais
| Tabela | Descrição | Particularidades |
|--------|-----------|------------------|
| `tenant` | Multi-tenancy root | RLS policy `tenant_isolation` |
| `cliente` | Clientes do shopping | UK `(tenant_id, documento)` |
| `veiculo` | Veículos dos clientes | UK `(tenant_id, placa)` |
| `categoria_vaga` | Tipos de vaga + tarifas | Carro, Moto, PCD |
| `vaga` | Vagas físicas | Status: LIVRE/OCUPADA/BLOQUEADA |
| `operador` | Operadores de entrada/saída | Soft delete (`deleted_at`) |
| `movimentacao` | Entradas/saídas | **Particionada por ano** (entrada) |
| `movimentacao_operador` | N:M operador x movimento | Papel: ENTRADA/SAIDA |
| `pagamento` | Pagamentos realizados | Soft delete, UK `movimentacao_id` |
| `log_auditoria_vaga` | Histórico de status | Auto-populado por trigger |
| `log_auditoria_vaga_archive` | Arquivo particionado | Retenção 6 meses + 2 anos |

### Índices Principais
```sql
-- Lookup por documento/placa
idx_cliente_documento (tenant_id, documento)
idx_veiculo_placa (tenant_id, placa)

-- Vagas por status/categoria
idx_vaga_status (tenant_id, status)
idx_vaga_categoria (categoria_id)

-- Movimentação (particionada + índices por partição)
idx_movimentacao_veiculo_entrada (tenant_id, veiculo_id, entrada)
idx_movimentacao_vaga_entrada (tenant_id, vaga_id, entrada)
idx_movimentacao_ativa (tenant_id, veiculo_id) WHERE saida IS NULL

-- Pagamento + Auditoria
idx_pagamento_movimentacao (movimentacao_id)
idx_log_auditoria_vaga_data (tenant_id, vaga_id, data_alteracao)
```

### Procedures & Triggers
| Objeto | Função |
|--------|--------|
| `update_atualizado_em()` | Trigger `BEFORE UPDATE` em 7 tabelas |
| `set_tenant_id()` | Trigger `BEFORE INSERT` seta `tenant_id` da sessão |
| `soft_delete()` | Trigger `BEFORE DELETE` em operador/pagamento |
| `registrar_entrada(veiculo, vaga, operador)` | Valida RN03/RN04/RN05, insere mov + operador, atualiza vaga |
| `registrar_saida(veiculo, operador)` | Calcula valor (RN01/RN02), libera vaga, insere operador |
| `calcular_valor_cobrado(min, h1, fracao)` | Função pura: carência 15min, fracões 30min, teto 98 |
| `create_future_partitions()` | Cria partições anuais (pg_cron mensal) |
| `hard_delete_old_records()` | Remove soft-deleted > 30 dias (pg_cron diário) |
| `archive_old_audit_logs()` | Move logs > 6 meses para archive (pg_cron diário) |
| `drop_old_archive_partitions()` | Drop partitions > 2 anos (pg_cron mensal) |

## Testes

### Cobertura
```bash
# 9 arquivos de teste, ~80+ casos
pytest tests/ -v --tb=short
```

| Arquivo | Foco |
|---------|------|
| `test_ddl.py` | 11 tabelas, PKs, FKs, UKs, enums, RLS, partições |
| `test_dados.py` | Seeds, integridade referencial, constraints únicas |
| `test_procedures.py` | RN01-RN05 via procedures |
| `test_triggers.py` | updated_at, tenant_id auto, soft_delete, audit log |
| `test_consultas.py` | 10 queries analíticas retornam colunas esperadas |
| `test_indices.py` | 10 índices base + índices de partições + parciais |
| `test_concorrencia.py` | Race conditions: mesma vaga (SKIP LOCKED), mesmo veículo |
| `test_app_python.py` | CLI app: entrada/saida, Decimal, SAVEPOINT, relatórios |

### Concorrência
- **Mesma vaga**: `FOR UPDATE SKIP LOCKED` garante que 2 threads não pegam a mesma vaga
- **Mesmo veículo**: Índice único parcial `uq_veiculo_ativo` bloqueia 2ª entrada
- **SAVEPOINT** por chamada: rollback parcial em erro sem perder transação externa

## Performance

### Carga de Teste
```sql
-- performance/carga.sql
-- 1.000 vagas (500 carro + 500 moto)
-- 50.000 veículos (25k carro + 25k moto)
-- 200.000 movimentações (últimos 90 dias, 80% finalizadas)
```

### Benchmark
```bash
# performance/medir.py
# 10 queries × 100 iterações
# EXPLAIN ANALYZE antes/depois
# Saída: CSV + JSON com min/max/mean/median/p95/p99
```

### Queries Medidas
1. Q01 - Vagas livres por categoria/setor
2. Q02 - Movimentações ativas com tempo decorrido
3. Q03 - Faturamento por período/categoria
4. Q04 - Tempo médio permanência por categoria
5. Q05 - Ocupação % por setor/hora (24h)
6. Q06 - Vagas PCD livres/ocupadas/bloqueadas
7. Q07 - Top 10 veículos por frequência (90 dias)
8. Q08 - Receita por operador (30 dias)
9. Q09 - Alertas: veículos >12h + vagas bloqueadas >1h
10. Q10 - Auditoria completa de uma vaga

## Mutation Testing

### Mutantes Injetados (8)
| Mutante | Defeito | Teste Alvo |
|---------|---------|------------|
| `rn01_carencia_removed` | Remove carência 15min | `test_rn01_carencia_15_min_isento` |
| `rn02_teto_removed` | Remove teto diária | `test_rn02_teto_diaria_12h` |
| `rn03_vaga_unica_removed` | Drop unique index vaga | `test_rn03_vaga_unica_ocupada` |
| `rn04_veiculo_unico_removed` | Drop unique index veículo | `test_rn04_veiculo_unico_ativo` |
| `rn05_bloqueada_removed` | Drop trigger bloqueada | `test_rn05_vaga_bloqueada_nao_pode_entrar` |
| `proc_registrar_entrada_broken` | Não valida veículo ativo | `test_rn04_veiculo_unico_ativo` |
| `proc_registrar_saida_broken` | Não calcula valor, não libera vaga | `test_rn02_teto_diaria_12h` |

### Executar
```bash
python scripts/mutacao.py
# Saída: mutation_report.json com score
```

## DER (Diagrama Entidade-Relacionamento)

### Arquivos
- `der/estacionamento.puml` - PlantUML (classes + sequência + atividades unificados)
- `der/estacionamento.mmd` - Mermaid (ER + sequence + flowchart)

### Renderizar PNG
```bash
# PlantUML
java -jar plantuml.jar der/estacionamento.puml

# Mermaid CLI
mmdc -i der/estacionamento.mmd -o der/estacionamento.png
```

## Variáveis de Ambiente

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `PGHOST` | localhost | Host PostgreSQL |
| `PGPORT` | 5432 | Porta |
| `PGDATABASE` | parking_control | Database |
| `PGUSER` | parking_user | Usuário |
| `PGPASSWORD` | parking_pass | Senha |
| `PERF_ITERATIONS` | 100 | Iterações no benchmark |
| `PERF_OUTPUT_CSV` | performance_results.csv | Arquivo CSV |
| `PERF_OUTPUT_JSON` | performance_results.json | Arquivo JSON |

## IA / LLM Notes

Este projeto foi desenvolvido com assistência de IA seguindo:
- **Caveman Mode**: Respostas técnicas diretas, sem cerimônia
- **Fases sequenciais**: DDL → Tests → App → Perf/Mutation → Docs
- **PostgreSQL-first**: Regras de negócio no banco (constraints, triggers, procedures)
- **Testes parametrizados**: pytest fixtures, concorrência real
- **Mutation testing**: Valida qualidade dos testes injetando defeitos reais

## Licença

Projeto educacional - uso livre para estudo e referência.