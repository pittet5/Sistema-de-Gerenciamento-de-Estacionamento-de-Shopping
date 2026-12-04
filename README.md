# Parking Control — Sistema de Gerenciamento de Estacionamento de Shopping

Banco de dados de estacionamento de shopping (cerca de 200 vagas): o cliente não reserva, recebe uma vaga livre na hora da entrada. O banco (PostgreSQL 17) guarda as regras de cobrança e de ocupação; a aplicação (Python 3.12 + psycopg 3, CLI e web Flask) opera a entrada, a saída e os relatórios.

## Como rodar (só precisa do Docker)

```bash
docker compose up -d --wait            # PostgreSQL 17 com esquema, dados, procedures, triggers e índices
docker compose --profile test up testes  # testes pytest no banco
docker compose --profile app up -d       # aplicação CLI Python
docker compose --profile web up -d       # aplicação web Flask em http://localhost:8000
docker compose --profile performance up  # medição de desempenho (EXPLAIN ANALYZE × 100 iterações)
docker compose down -v                   # apaga os dados; a próxima subida recarrega os scripts
```

O banco `parking_control`, usuário `parking_user` / `parking_pass`. **Senhas de laboratório**: em produção, a senha fica em variável de ambiente, fora do Git.

## Domínio e regras de negócio

| ID | Regra | Onde é aplicada |
|---|---|---|
| RN01 | **Carência:** permanência de até **15 minutos** é isenta | `registrar_saida` (procedure) · prévia em `pricing.py` |
| RN02 | **Cobrança:** após a carência, vale a **primeira hora** da categoria e mais a **fração de 30 min** a cada 30 min seguintes; o valor para de crescer após **12 horas** (teto da diária, R$ 98,00) | `registrar_saida` (procedure) · prévia em `pricing.py` |
| RN03 | Uma **vaga** não pode ter mais de uma movimentação ativa ao mesmo tempo | `registrar_entrada` (procedure) · índice parcial `idx_movimentacao_ativa` |
| RN04 | Um **veículo** não pode ter mais de uma movimentação ativa ao mesmo tempo | `registrar_entrada` (procedure) |
| RN05 | **Vaga bloqueada** não recebe entrada; a saída libera a vaga e preserva o histórico | `registrar_entrada` (procedure) · trigger de auditoria `log_auditoria_vaga` |

**Tabela de tarifas** (dados de exemplo em `postgresql/02_inserts.sql`):

| Categoria | 1ª hora | Cada fração de 30 min |
|---|---:|---:|
| Carro | R$ 30,00 | R$ 5,00 |
| Moto | R$ 12,00 | R$ 5,00 |
| Carro PCD | R$ 15,00 | R$ 5,00 |
| Moto PCD | R$ 6,00 | R$ 5,00 |

Exemplos (conferidos pelos testes de `pricing.py` e `test_procedures.py`): carro por 15 min → R$ 0,00; carro por 16 min → R$ 30,00; carro por 90 min → R$ 35,00; permanência ≥ 12 h → teto R$ 98,00.

## Modelo (DER)

![DER do Parking Control](der/estacionamento.png)

Fontes: [`DER/estacionamento.puml`](DER/estacionamento.puml) (PlantUML) e [`DER/estacionamento.mmd`](DER/estacionamento.mmd) (Mermaid, renderiza no GitHub). **PNG pendente:** gerar com `plantuml` ou `mmdc`.

```mermaid
erDiagram
    TENANT ||--o{ CLIENTE : possui
    TENANT ||--o{ VEICULO : possui
    TENANT ||--o{ CATEGORIA_VAGA : possui
    TENANT ||--o{ VAGA : possui
    TENANT ||--o{ OPERADOR : possui
    TENANT ||--o{ MOVIMENTACAO : possui
    TENANT ||--o{ MOVIMENTACAO_OPERADOR : possui
    TENANT ||--o{ PAGAMENTO : possui
    TENANT ||--o{ LOG_AUDITORIA_VAGA : possui
    TENANT ||--o{ LOG_AUDITORIA_VAGA_ARCHIVE : possui

    CLIENTE ||--o{ VEICULO : "tem"
    CATEGORIA_VAGA ||--o{ VAGA : classifica
    VEICULO ||--o{ MOVIMENTACAO : realiza
    VAGA ||--o{ MOVIMENTACAO : "é ocupada em"
    MOVIMENTACAO ||--o| PAGAMENTO : "gera (0..1)"
    MOVIMENTACAO ||--|{ MOVIMENTACAO_OPERADOR : "é atendida por"
    OPERADOR ||--o{ MOVIMENTACAO_OPERADOR : atende
    VAGA ||--o{ LOG_AUDITORIA_VAGA : "tem histórico"
    OPERADOR |o--o{ LOG_AUDITORIA_VAGA : altera
```

### Decisões de design

| Decisão | Justificativa |
|---|---|
| `CATEGORIA_VAGA` guarda as tarifas | O preço pertence à categoria da vaga (carro, moto, PCD), não ao veículo; mudar a tarifa não mexe nas vagas |
| `MOVIMENTACAO` separada de `VAGA` e `VEICULO` | A permanência é um fato com início e fim; a vaga e o veículo existem sem ela. Histórico preservado (RN05) |
| `MOVIMENTACAO_OPERADOR` como entidade associativa | Mais de um operador pode atuar (quem registrou a entrada e quem registrou a saída); o `papel` é atributo da relação |
| `PAGAMENTO` 0..1 por movimentação (`UNIQUE movimentacao_id`) | Uma movimentação isenta (RN01) não gera pagamento; nunca há dois pagamentos para a mesma saída |
| `LOG_AUDITORIA_VAGA` | Histórico de mudança de status da vaga, gravado por trigger independente da aplicação |
| `movimentacao` particionada por ano de `entrada` | A tabela que mais cresce; partições antigas podem ser desanexadas sem afetar o resto |
| `ENUM` para `status_vaga` e `papel_operacional` | Valor inválido barrado pelo banco |
| Soft delete em `operador` e `pagamento` | Preserva auditoria financeira; `deleted_at` é preenchido por trigger em vez de `DELETE` de verdade |
| RLS por `tenant` com `app.current_tenant_id` | Isolamento multi-shopping; nenhuma regra de domínio depende disso (decisão em aberto, ver Dificuldades) |

### O que ainda não está no modelo (pendente)

- Constraints nomeadas com padrão `pk_`/`uk_`/`fk_`/`ck_` (hoje são anônimas ou inline).
- `ON DELETE` explícito em toda FK.
- `CHECK` constraints (valores negativos, `saida >= entrada`, etc.).
- `der/estacionamento.png` (imagem do DER).

## Estrutura

```
parking-control/
├── README.md · AGENTS.md · opencode.json · CHANGELOG.md
├── docker-compose.yml                       # perfis: postgres, testes, app, web, performance
├── der/                                     # estacionamento.puml · estacionamento.mmd · estacionamento.png (PNG pendente)
├── postgresql/                              # 01_ddl · 02_inserts · 03_consultas · 04_indices
├── procedures/                              # postgresql_procedures.sql (registrar_entrada, registrar_saida, trigger de auditoria)
├── docker/                                  # Dockerfile.python · init-postgresql.sh
├── python/                                  # app Python 3.12 + psycopg 3
│   ├── estacionamento_app.py                # CLI (entrada, saída, vagas, relatório; SAVEPOINT + Decimal + pool)
│   ├── config.py · db.py · errors.py · pricing.py · requirements.txt
│   └── web/                                 # Flask app (create_app, templates, static): painel, entrada, saída, ticket, cadastros, relatórios
├── tests/                                   # 9 arquivos pytest (conftest + 8 testes) no banco
│   ├── conftest.py · test_ddl.py · test_dados.py · test_procedures.py
│   ├── test_triggers.py · test_consultas.py · test_indices.py
│   ├── test_concorrencia.py · test_app_python.py
├── scripts/                                 # mutacao.py
└── performance/                             # carga.sql · medir.py
```

## O que foi testado

9 arquivos pytest, rodando contra o banco PostgreSQL (conftest parametriza a conexão via variáveis de ambiente):

| Arquivo | O que verifica |
|---|---|
| `test_ddl.py` | 11 tabelas, 3 partições de `movimentacao`, chaves primárias, únicas, FKs, RLS habilitada, políticas RLS, tipos ENUM e seus valores, tabela particionada e limites das partições |
| `test_dados.py` | Seed (tenant, 4 categorias, operador admin), integridade de FK, UNIQUE por tenant, valores default |
| `test_procedures.py` | RN01–RN05: carência 15 min isenta, cobrança primeira hora, teto diária 12 h (R$ 98,00), vaga única ativa, veículo único ativo, vaga bloqueada barrada, criação/liberação de movimentação e pagamento |
| `test_triggers.py` | `atualizado_em` automático, `tenant_id` automático em insert, soft delete (operador/pagamento), admin vê soft-deleted, auditoria de mudança de status da vaga |
| `test_consultas.py` | Q01–Q10 retornam as colunas esperadas e dados depois de seed/movimentações (JOIN, agregação, CTE, FILTER, UNION ALL) |
| `test_indices.py` | 10 índices base, índices de partição, índices parciais `WHERE saida IS NULL`, únicos de PK, índices da tabela de arquivo |
| `test_concorrencia.py` | Duas sessões: `FOR UPDATE SKIP LOCKED` na vaga, partial unique index no veículo ativo, entrada×saída same vehicle, SAVEPOINT isola erro |
| `test_app_python.py` | CLI end-to-end: entrada/saída com Decimal, teto diária, listar vagas livres, relatório de faturamento, SAVEPOINT após erro |

Mínimo exigido: 10 testes automatizados no banco (a suíte exede).

## Desempenho: índices

10 índices definidos em `postgresql/04_indices.sql` (FKs `veiculo.cliente_id`, `vaga.categoria_id`, `pagamento.movimentacao_id`; busca por `placa` e `status`; parcial `WHERE saida IS NULL` para movimentação ativa), mais índices em cada partição de `movimentacao` e na tabela de arquivo de auditoria.

> **Pendente:** medir com massa de dados (`performance/carga.sql`: 200k movimentações, 50k veículos) e colar os planos reais como texto em `performance/explain_antes_depois.txt`. O script `performance/medir.py` roda 10 consultas × 100 iterações com `EXPLAIN ANALYZE` e grava CSV/JSON, mas ainda não há texto de antes/depois colado no repositório.

| Consulta | Sem índice | Com índice | Plano antes → depois |
|---|---:|---:|---|
| Movimentação ativa de um veículo | TODO ms | TODO ms | `Seq Scan` → `Index Scan` (TODO) |
| Movimentações de uma vaga | TODO ms | TODO ms | TODO |
| Busca por placa | TODO ms | TODO ms | TODO |

## Dificuldades e aprendizados

- **O app foi escrito antes do DDL:** nomes divergiram (`minutos`/`minutos_permanencia`, `valor`/`valor_cobrado`, `int`/`UUID`). Ajustar o app ao DDL real é tarefa pendente.
- **Compose copiado de cenário de produção:** a imagem oficial `postgres:17` não traz `pg_cron` nem `pg_stat_monitor`; `wal_keep_segments` foi removido no PG 13 (virou `wal_keep_size`). Subir com essas configurações impede o banco de iniciar.
- **Pasta `procedures/` não roda sozinha:** o initdb executa apenas `/docker-entrypoint-initdb.d`; `docker/init-postgresql.sh` existe mas não é chamado automaticamente pelo compose. Partições e triggers dependem dele ser executado.
- **`SET LOCAL app.current_tenant_id` fora de transação não faz efeito:** só vale dentro de `BEGIN`/`COMMIT`.
- **Erro dentro de transação aborta a transação inteira no PostgreSQL:** o app trata com transação por operação e `SAVEPOINT` por chamada.

## Uso de IA

**Ferramenta e modelo:** OpenCode + Nemotron 3 Ultra (`nvidia/nemotron-3-ultra-550b-a55b:free`) via OpenRouter, conforme `opencode.json`.

**Skills versionadas em `.opencode/skills/`:** `caveman`, `caveman-commit`, `caveman-compress`, `caveman-discover`, `caveman-evidence-review`, `caveman-explore`, `caveman-help`, `caveman-learn`, `caveman-manage`, `caveman-optimize`, `caveman-review`, `caveman-setup`, `caveman-stats`, `grill-me`, `grilling`, `handoff`, `investigate-first`, `lean-build`, `migration`, `postgresql-best-practices`, `safe-refactor`, `setup-matt-pocock-skills`, `surgical-patch`, `to-spec`, `ultracave`, `verify-and-stop`.

**Configuração versionada:** `opencode.json` (push negado, comandos com `ask`) e `AGENTS.md`.

### Registros (mínimo 5 linhas, ≥ 4 tipos de artefato, ≥ 2 com erro real)

| # | Artefato | Pedido (resumo) | O que o agente errou ou omitiu | O que o grupo fez |
|---|---|---|---|---|
| 1 | `docker-compose.yml` | Subir PostgreSQL 17 com monitoramento e replicação | Usou `wal_keep_segments` (removido no PG 13) e bibliotecas (`pg_cron`, `pg_stat_monitor`) que a imagem oficial não tem | Simplificar o compose para `postgres:17` puro (pendente) |
| 2 | `postgresql/03_consultas.sql` | 10 consultas analíticas | Sem window function e sem `NOT EXISTS`, exigidos no enunciado (apenas JOIN, agregação, CTE, FILTER, UNION ALL) | Acrescentar window function e NOT EXISTS (pendente) |
| 3 | `python/estacionamento_app.py` | CLI chamando as procedures do estacionamento | Escreveu SQL sem ler o `01_ddl.sql`: `minutos`/`valor` em vez de `minutos_permanencia`/`valor_cobrado`, `movimentacao_id` como `int` (é UUID) | Alinhar nomes de coluna e tipos ao DDL (pendente) |
| 4 | `procedures/postgresql_procedures.sql` | Procedures e triggers de negócio | `pg_cron` exige extensão que a imagem oficial não tem; agendamentos falham ao iniciar | Remover `pg_cron` ou usar imagem com a extensão (pendente) |
| 5 | `docker/init-postgresql.sh` | Executar DDL → inserts → índices → procedures | Não é invocado automaticamente pelo compose (só executa `/docker-entrypoint-initdb.d`) | Chamar o script na inicialização ou mover os arquivos para a raiz do initdb (pendente) |

### Reflexão do grupo

- **Onde a IA mais ajudou:** Escrever o DDL, as procedures, os testes parametrizados e a aplicação Flask: trabalho repetitivo que o grupo revisou.
- **Onde mais errou:** em tudo que **só aparece rodando no banco real** (constraints sem nome, `ON DELETE` ausente, tipos `UUID` vs `int`, RLS bloqueando o app sem `app.current_tenant_id`) e em configurações de infra que **só aparecem ao subir o contêiner** (`pg_cron`, `wal_keep_segments`). Nenhum erro foi visto lendo o código; todos aparecem ao executar.
- **O que faria diferente:** escrever o teste de concorrência e a medição de desempenho **antes** de considerar a procedure e o índice prontos.
- **Regra que ficou no `AGENTS.md`:** "todo SQL escrito vale depois de executado no banco".

### Defesa oral

Todos os integrantes devem saber explicar qualquer constraint, consulta, procedure ou trigger, escritos por nós ou pelo agente.

## Licença

Uso didático.
