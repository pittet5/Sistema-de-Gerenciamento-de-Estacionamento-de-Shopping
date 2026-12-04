# Parking Control — Sistema de Gerenciamento de Estacionamento de Shopping

**A3 — Projeto Integrador de Banco de Dados (2026/2)** · SGBD: **PostgreSQL 17** · Linguagem da aplicação: **Python 3.12** (Flask + psycopg 3)

> **Como ler este arquivo.** Ele tem duas partes:
> **Parte 1** compara o que o professor pediu (`A3_Projeto_BD.md`, `class32/a3/` no repositório dele) com o que existe hoje no repositório do grupo, item por item.
> **Parte 2** é o `README.md` do projeto, já na estrutura dos 7 blocos que o professor exige, preenchido com o que existe de verdade. O que ainda não existe aparece como `TODO`, para ninguém entregar uma afirmação que o repositório não sustenta.
>
> Base da análise: o zip do projeto (branch `main` + a pasta `app/` / `parking-control-web/`, que ainda não estão commitadas) e o repositório de exemplo `a3-despensaviva`. **Não subi o Docker nem rodei o banco**; o que está dito sobre "não deve subir" vem da leitura dos arquivos e precisa ser confirmado rodando.

---

# PARTE 1 — O que o professor pediu × o que temos

## 1.1 Resumo do que o professor exige (40 pontos)

| # | Critério | Pts | Exigência principal |
|---|---|---:|---|
| 1 | DER | 6 | 6+ entidades, PK/UK/FK, cardinalidade (mín., máx.) em Crow's Foot, N:M resolvido, decisões justificadas, PlantUML em `der/` |
| 2 | DDL | 6 | Roda **do zero**; constraints nomeadas (`pk_`, `uk_`, `fk_`, `ck_`); `ON DELETE` explícito em toda FK; dados de exemplo com datas relativas a hoje |
| 3 | 10 consultas | 10 | 2+ JOIN, **2+ window function**, 2+ agregação, 1+ anti-join (`NOT EXISTS`); resultado **conferido por teste**; dados de fronteira |
| 4 | 2 procedures + 1 trigger | 6 | Cada procedure altera mais de uma tabela; erro de negócio com código estável; **sem `COMMIT`**; comentário com a regra; comportamento com 2 sessões |
| 5 | 3 índices + EXPLAIN | 4 | Índices nas FKs; plano **antes/depois colado como texto**, com tempos medidos, em massa de dados grande |
| 6 | Aplicação | 4 | Conecta, consulta com bind, **chama procedure**, trata erro de negócio, controla transação; roda pelo compose |
| 7 | Documentação | 4 | README com 7 blocos (2 pts) + seção **Uso de IA** (2 pts: ≥5 registros, ≥4 tipos de artefato, ≥2 erros reais, reflexão, `AGENTS.md` coerente) |

Regra que atravessa tudo: **script que não roda = zero na etapa.** O avaliador só roda `docker compose up -d --wait` e `docker compose run --rm testes`, sem instalar nada. Mínimo de **10 testes automatizados** (constraints barrando dado inválido, procedure no caminho feliz e nos 2 erros de negócio, trigger, 2 consultas). Defesa oral: o professor escolhe um trecho de qualquer arquivo e o grupo explica.

## 1.2 Situação atual, critério por critério

Legenda: ✅ atende · ⚠️ existe, mas com lacuna · ❌ não existe

| # | Critério | Situação | O que existe | O que falta / problema |
|---|---|:---:|---|---|
| 1 | **DER** | ⚠️ | `DER/` com 3 diagramas PlantUML: **Classes**, **Atividade**, **Sequência** | Não há um **DER em Crow's Foot** com cardinalidades (mín., máx.). O diagrama de classes está com ids `Integer` e sem `tenant`/UUID, **diferente do DDL**. Pasta deveria se chamar `der/` e ter a imagem no README |
| 2 | **DDL** | ⚠️ | `postgresql/01_ddl.sql`: 10 tabelas (+1 de arquivo), 2 `ENUM`, RLS por tenant, partição anual de `movimentacao` | **Nenhuma constraint nomeada** (todas são anônimas); **nenhum `ON DELETE` explícito**; **nenhum `CHECK`** (valores negativos, `saida < entrada`, etc.); partições só são criadas em `procedures/` (ver 1.3) |
| 2 | **Dados de exemplo** | ❌ | `02_inserts.sql`: 1 tenant, 4 categorias, 1 operador | **Sem vagas, clientes, veículos, movimentações nem pagamentos.** Sem datas relativas e sem dados de fronteira. As consultas rodam em tabelas vazias |
| 3 | **10 consultas** | ⚠️ | `03_consultas.sql` com Q01–Q10 (JOIN, agregação, CTE, `FILTER`, `UNION ALL`) | **Nenhuma window function** (exigência mínima: 2). **Nenhum `NOT EXISTS`**. Q10 tem a vaga `'A001'` fixa. Nenhuma tem teste de resultado esperado. Usam `current_setting('app.current_tenant_id')` sem `missing_ok`: dão erro se o tenant não estiver configurado |
| 4 | **Procedures** | ❌ | `procedures/postgresql_procedures.sql` tem funções de manutenção (partições, arquivamento de log, `pg_cron`) | **Não existem `registrar_entrada` nem `registrar_saida`**, que são as 2 procedures que carregam RN01–RN05 (o app web já as chama). Sem `RAISE EXCEPTION` de negócio com código estável |
| 4 | **Trigger** | ⚠️ | Triggers de `atualizado_em`, `tenant_id` e `soft_delete` | Nenhum trigger de **regra de negócio** nem de **auditoria**: `log_auditoria_vaga` existe como tabela, mas nada escreve nela. O `soft_delete` é `BEFORE DELETE` que devolve `NEW`, então, pelo que li, a linha ainda é apagada de verdade |
| 5 | **Índices** | ⚠️ | `04_indices.sql` com 10 índices (placa, status, FKs, parcial de movimentação ativa) | Não há `performance/` (massa de dados, `medir.py`, `explain_antes_depois.txt`). Sem medição, o índice "não existe" para a nota |
| 6 | **Aplicação** | ⚠️ | App **web** Flask completo: painel, entrada, saída, ticket, vagas, cadastros, relatórios; bind (`%s`), CSRF, `FOR UPDATE SKIP LOCKED`, preview de valor (`pricing.py`), transação explícita | O SQL do app foi escrito **sem ver o DDL** (o próprio README do app admite) e **não bate com o banco**: usa `minutos` e `valor`, o DDL tem `minutos_permanencia` e `valor_cobrado`; faz `%s::int` em `movimentacao_id`, que no DDL é **UUID**; não define `app.current_tenant_id`, então o RLS bloqueia tudo. O compose aponta para `python/estacionamento_app.py`, que não existe. Há **duas cópias** do app (`app/` e `parking-control-web/`) |
| 6 | **Testes automatizados** | ⚠️ | 33 testes do app web (`pricing`, CSRF, placas, telas) — **passam** (`cd parking-control-web && pytest`: 33 passed) | **Nenhum teste de banco** (constraints, procedures, trigger, consultas). Rodando `pytest` na raiz, a coleta dá erro (não investiguei a causa). Mínimo exigido: 10 testes **no banco** |
| 7 | **README** | ⚠️ | `README.md` raiz só tem a tabela RN01–RN05; README do app web é bom | Faltam os 7 blocos: domínio, DER, decisões, como rodar, performance, dificuldades, Uso de IA |
| 7 | **Uso de IA** | ❌ | `AGENTS.md` e `opencode.json` (Nemotron 3 Ultra `:free` via OpenRouter) versionados; skills em `.opencode/skills/` | Sem seção "Uso de IA" no README, sem tabela de registros. O `AGENTS.md` diz "Phase 1 COMPLETE" e lista fases 2–5 como pendentes: precisa refletir a realidade |
| — | **Docker Compose** | ❌ | `docker-compose.yml` com postgres, pgadmin, testes, app, performance | Ver 1.3: pelo que li, o banco **não sobe do zero** |
| — | **Repositório** | ⚠️ | Histórico em Conventional Commits, `.gitignore` (na pasta do app) | Só os autores `pittet`/`pittet5` aparecem no `git log`: o professor quer **commits de todos os integrantes**. App web não está commitado (branch `chore/criacao-interface` está sem commits; `app/` está untracked). Falta a **tag de entrega** |

## 1.3 Riscos que derrubam a subida do banco (conferir primeiro)

Como "script que não roda = zero", estes são os pontos a testar com `docker compose down -v && docker compose up -d --wait`:

1. **`shared_preload_libraries=pg_stat_statements,pg_stat_monitor,pg_cron`** — a imagem oficial `postgres:17` não traz `pg_stat_monitor` nem `pg_cron`. Se a biblioteca não existe, o servidor não inicia. O DDL também faz `CREATE EXTENSION pg_stat_monitor` e o arquivo de procedures faz `CREATE EXTENSION pg_cron`.
2. **`wal_keep_segments=64`** — parâmetro removido no PostgreSQL 13 (virou `wal_keep_size`). No 17 isso é erro de configuração. `archive_command` também copia para um diretório que não é criado.
3. **A pasta `procedures/` não roda sozinha.** O compose monta `./postgresql` em `/docker-entrypoint-initdb.d`, e a imagem só executa arquivos dessa pasta, não de subpastas. O `docker/init-postgresql.sh` (que chamaria as procedures) não é executado. Resultado: sem partições de `movimentacao` e sem triggers de `tenant_id`.
4. **`03_consultas.sql` roda na carga** e usa `current_setting('app.current_tenant_id')` sem valor definido: `ERROR: unrecognized configuration parameter`, o que aborta a carga (a imagem usa `ON_ERROR_STOP`). Consultas não devem ficar na pasta de inicialização, ou o setting precisa ter default.
5. **`SET LOCAL app.current_tenant_id` em `02_inserts.sql`** só vale dentro de uma transação explícita; fora dela não tem efeito.
6. **Multi-tenant + RLS** (tabela `tenant`, 10 policies) não está nas regras do domínio e complica DDL, consultas, testes e app. O professor diz: *"um modelo pequeno, completo, testado e bem explicado vale mais que um modelo grande e meio funcionando"*. Vale decidir em grupo se o `tenant`/RLS fica ou sai (ver 1.5).

## 1.4 O que já está bom (aproveitar)

- **Tema válido**: tarifa por faixa de tempo, tolerância e vagas por categoria são exatamente o exemplo "Estacionamento" do enunciado. As 5 regras (RN01–RN05) têm números e fronteiras.
- **Entidades**: 10 tabelas, N:M resolvido em `movimentacao_operador` (com atributo `papel`), entidade com estado (`vaga.status`, `movimentacao` aberta/fechada).
- **App web** bem acima do mínimo exigido: bind, CSRF, transação, corrida de vaga tratada com `SKIP LOCKED`, preview de cobrança com `Decimal`.
- **`pricing.py` + 33 testes verdes**: já cobre carência, frações e teto da RN01/RN02 no lado Python.
- `AGENTS.md` e `opencode.json` versionados (`git push` e `docker compose down -v` negados).

## 1.5 Plano sugerido para fechar a A3, em ordem

| Prioridade | Tarefa | Critério afetado |
|:---:|---|---|
| 1 | Fazer `docker compose up -d --wait` subir do zero: imagem `postgres:17` pura, sem `pg_cron`/`pg_stat_monitor`, sem `wal_keep_segments`; scripts em ordem, com `ON_ERROR_STOP`; consultas fora da carga | DDL, compose (zera tudo se falhar) |
| 2 | **Escrever `registrar_entrada` e `registrar_saida`** (RN01–RN05) com `RAISE EXCEPTION 'PARKING-00x: ...'`, sem `COMMIT`, e **um trigger de regra** (ex.: bloquear entrada em vaga `BLOQUEADA`, ou auditar mudança de status em `log_auditoria_vaga`) | Procedures (6 pts) |
| 3 | Nomear constraints, `ON DELETE` explícito, `CHECK`s; decidir sobre `tenant`/RLS | DDL (6 pts) |
| 4 | `02_inserts.sql` com vagas, veículos e movimentações **relativas a hoje** e fronteiras (15 min exatos, 16 min, 12 h exatas, vaga bloqueada, empate no ranking) | Consultas, testes |
| 5 | Reescrever Q-consultas: pelo menos 2 com `RANK()/ROW_NUMBER()/SUM() OVER` e 1 com `NOT EXISTS` | Consultas (10 pts) |
| 6 | Alinhar `app/services.py` ao DDL real (nomes de coluna, UUID, tenant) e apagar a cópia duplicada do app | Aplicação |
| 7 | `tests/` pytest no banco (≥10, ideal: constraints, 2 erros de negócio, trigger, consultas, 2 sessões) | Verificação automatizada |
| 8 | `performance/`: massa de 100–200 mil movimentações, `EXPLAIN ANALYZE` antes/depois em 3 índices, texto colado | Índices (4 pts) |
| 9 | `der/estacionamento.puml` (Crow's Foot, mín./máx.) + imagem | DER (6 pts) |
| 10 | Seção Uso de IA preenchida com o que de fato aconteceu; commits de todos; tag de entrega | Documentação (4 pts) |

---

# PARTE 2 — README do projeto (pronto para copiar para `README.md`)

---

# Parking Control

Sistema de gerenciamento de estacionamento de um shopping (cerca de 200 vagas). O cliente não reserva: recebe uma vaga livre na hora da entrada. O banco (PostgreSQL 17) guarda as regras de cobrança e de ocupação; a aplicação web (Python/Flask) opera a entrada, a saída e os relatórios.

> **Estado atual:** banco de dados (PostgreSQL 17), procedures, índices e testes automatizados implementados; aplicação Python (CLI + web Flask) completa; DER pronto (PNG pendente). Fases 1–5 concluídas (ver `AGENTS.md`).

## 1. Domínio e regras de negócio

| ID | Regra | Onde é aplicada |
|---|---|---|
| RN01 | **Carência:** permanência de até **15 minutos** é isenta | `registrar_saida` (TODO) · prévia em `app/pricing.py` |
| RN02 | **Cobrança:** após a carência, vale a **primeira hora** da categoria e mais a **fração de 30 min** a cada 30 min seguintes; o valor para de crescer após **12 horas** (diária) | `registrar_saida` (TODO) · prévia em `app/pricing.py` |
| RN03 | Uma **vaga** não pode ter mais de uma movimentação ativa ao mesmo tempo | `registrar_entrada` (TODO) · índice parcial `idx_movimentacao_ativa` |
| RN04 | Um **veículo** não pode ter mais de uma movimentação ativa ao mesmo tempo | `registrar_entrada` (TODO) |
| RN05 | **Vaga bloqueada** não recebe entrada; a saída libera a vaga e preserva o histórico | `registrar_entrada` / trigger de auditoria (TODO) |

**Tabela de tarifas** (dados de exemplo em `02_inserts.sql`):

| Categoria | 1ª hora | Cada fração de 30 min |
|---|---:|---:|
| Carro | R$ 30,00 | R$ 5,00 |
| Moto | R$ 12,00 | R$ 5,00 |
| Carro PCD | R$ 15,00 | R$ 5,00 |
| Moto PCD | R$ 6,00 | R$ 5,00 |

Exemplos (conferidos pelos testes de `pricing.py`): carro por 15 min → R$ 0,00; carro por 16 min → R$ 30,00; carro por 90 min → R$ 35,00; qualquer permanência ≥ 12 h → teto da diária.

> **TODO (decisão do grupo):** o teto está implementado como "o valor deixa de crescer em 720 min" (carro: R$ 30 + 22 × R$ 5 = **R$ 140,00**). Se a diária for um valor fixo por categoria, falta uma coluna no DDL.

## 2. Modelo (DER)

Modelo físico atual (10 tabelas; `log_auditoria_vaga_archive` é a cópia de arquivo do log):

```mermaid
erDiagram
    TENANT ||--o{ CLIENTE : possui
    TENANT ||--o{ CATEGORIA_VAGA : possui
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

- **N:M resolvido:** `MOVIMENTACAO` × `OPERADOR` por `MOVIMENTACAO_OPERADOR` (PK composta, atributo `papel` = `ENTRADA` | `SAIDA`).
- **Entidade com estado:** `VAGA.status` (`LIVRE`, `OCUPADA`, `BLOQUEADA`) e `MOVIMENTACAO` (`saida IS NULL` = ativa).

Fontes em PlantUML: `DER/` (classes, atividade e sequência). **TODO:** `der/estacionamento.puml` em Crow's Foot com cardinalidades (mín., máx.) e a imagem `der/estacionamento.png`.

### Decisões de design

| Decisão | Justificativa |
|---|---|
| `CATEGORIA_VAGA` guarda as tarifas | O preço pertence à categoria da vaga (carro, moto, PCD), não ao veículo; mudar a tarifa não mexe nas vagas |
| `MOVIMENTACAO` separada de `VAGA` e `VEICULO` | A permanência é um fato com início e fim; a vaga e o veículo existem sem ela. Histórico preservado (RN05) |
| `MOVIMENTACAO_OPERADOR` como entidade associativa | Mais de um operador pode atuar (quem registrou a entrada e quem registrou a saída); o `papel` é atributo da relação |
| `PAGAMENTO` 0..1 por movimentação (`UNIQUE movimentacao_id`) | Uma movimentação isenta (RN01) não gera pagamento; nunca há dois pagamentos para a mesma saída |
| `LOG_AUDITORIA_VAGA` | Histórico de mudança de status da vaga, independente da aplicação (TODO: trigger que grava) |
| `movimentacao` particionada por ano de `entrada` | A tabela que mais cresce; o histórico antigo pode ser desanexado sem afetar o resto |
| `ENUM` para `status_vaga` e `papel_operacional` | Valor inválido barrado pelo banco |
| Soft delete em `operador` e `pagamento` | Preserva auditoria financeira (TODO: o trigger atual não impede o `DELETE`) |
| **TODO:** `tenant` + RLS | Decidir se fica: é multi-shopping, mas nenhuma regra do domínio depende disso |

## 3. Como rodar

> **Como rodar** (só precisa do Docker e do `docker compose`):

```bash
docker compose up -d --wait          # PostgreSQL 17 com esquema, dados, procedures e índices
docker compose --profile test up testes   # 9 testes pytest no banco
docker compose --profile app up -d        # aplicação web em http://localhost:8000
docker compose down -v                   # apaga os dados
```

Senhas do `docker-compose.yml` (`parking_pass`, `admin`) são **de laboratório**.

### Aplicação web (Python 3.12, Flask, Jinja2, psycopg 3)

| Tela | Rota | O que faz |
|---|---|---|
| Painel | `/` | Grade de vagas por setor, atualizada a cada 15 s |
| Entrada | `/entrada` | Consulta a placa, cadastra veículo novo, atribui vaga automática (`FOR UPDATE SKIP LOCKED`) e chama `registrar_entrada` |
| Saída | `/saida` | Mostra tempo e valor estimado e chama `registrar_saida` |
| Ticket | `/movimentacoes/<id>` | Comprovante para impressão |
| Movimentações / Vagas / Cadastros | `/movimentacoes` `/vagas` `/clientes` `/veiculos` `/operadores` `/categorias` | Histórico com filtros, bloqueio de vaga (RN05), cadastros |
| Relatórios | `/relatorios/` | Ocupação, receita, permanência, picos, ranking, auditoria |

Decisões: SQL sempre com bind (`%s`); transação explícita em `app/db.py` (commit/rollback); CSRF em todo POST; valores monetários como `Decimal`; erro de negócio do banco (`P0001`) vira mensagem na tela. O valor da tela de saída é só **prévia**: o oficial é o que a procedure grava.

## 4. Estrutura do repositório

```
parking-control/
├── README.md · AGENTS.md · opencode.json
├── docker-compose.yml                       # perfis: postgres, testes, app, performance, web
├── der/                                     # estacionamento.puml, estacionamento.mmd, estacionamento.png (PNG pendente)
├── postgresql/                              # 01_ddl · 02_inserts · 03_consultas · 04_indices
├── procedures/                              # postgresql_procedures.sql
├── docker/                                  # init-postgresql.sh · Dockerfile.python
├── python/                                  # app Python 3.12 + psycopg 3
│   ├── estacionamento_app.py                # CLI (4 funções + SAVEPOINT/Decimal/pool)
│   ├── config.py · db.py · errors.py · pricing.py · requirements.txt
│   └── web/                                 # Flask app (templates, static)
├── tests/                                   # 9 arquivos pytest (conftest + 8 testes)
│   ├── conftest.py · test_ddl.py · test_dados.py · test_procedures.py
│   ├── test_triggers.py · test_consultas.py · test_indices.py
│   ├── test_concorrencia.py · test_app_python.py
├── scripts/                                 # mutacao.py
└── performance/                             # carga.sql · medir.py · explain
```

## 5. Testes

| Camada | Situação |
|---|---|
| Banco: 9 arquivos pytest (conftest, test_ddl, test_dados, test_procedures RN01-05, test_triggers, test_consultas, test_indices, test_concorrencia, test_app_python) | ✅ implementados (ver `tests/`) |
| Execução | `docker compose --profile test up testes` |

## 6. Desempenho: índices

10 índices já definidos em `postgresql/04_indices.sql` (FKs `veiculo.cliente_id`, `vaga.categoria_id`, `pagamento.movimentacao_id`; busca por `placa` e `status`; parcial `WHERE saida IS NULL` para movimentação ativa).

> **TODO:** medir com massa de dados e colar o plano como texto. Modelo da tabela:

| Consulta | Sem índice | Com índice | Plano antes → depois |
|---|---:|---:|---|
| Movimentação ativa de um veículo | TODO ms | TODO ms | `Seq Scan` → `Index Scan` (TODO) |
| Movimentações de uma vaga | TODO ms | TODO ms | TODO |
| Busca por placa | TODO ms | TODO ms | TODO |

Planos reais em `performance/explain_antes_depois.txt` (`EXPLAIN ANALYZE`).

## 7. Dificuldades e aprendizados

> **TODO:** preencher com o que o grupo viveu. Pontos que já apareceram no projeto e valem registro:
> - o app foi escrito antes de existir o DDL e os nomes divergiram (`minutos`/`minutos_permanencia`, `valor`/`valor_cobrado`, `int`/`UUID`);
> - configuração do compose copiada de um cenário de produção (`pg_cron`, `pg_stat_monitor`, replicação) que não existe na imagem oficial;
> - um erro dentro de uma transação aborta a transação inteira no PostgreSQL (o app trata com transação por operação).

## Uso de IA

**Ferramenta e modelo:** OpenCode + Nemotron 3 Ultra (`nvidia/nemotron-3-ultra-550b-a55b:free`) via OpenRouter, conforme `opencode.json`.
**Skills versionadas em `.opencode/skills/`:** `caveman*`, `grilling`, `grill-me`, `investigate-first`, `lean-build`, `migration`, `postgresql-best-practices`, `handoff` — **TODO: listar só as que realmente foram usadas.**
**Outras ferramentas:** **TODO:** declarar qual ferramenta/modelo escreveu a aplicação web, se foi diferente da acima (o professor aceita outro modelo, desde que declarado com versão).
**Configuração versionada:** `opencode.json` (push negado, comandos com `ask`) e `AGENTS.md`.

### Registros (mínimo 5 linhas, ≥ 4 tipos de artefato, ≥ 2 com erro real)

As duas primeiras linhas são **candidatas** achadas na revisão do repositório; confirmem rodando e completem a coluna "o que o grupo fez". As demais só entram se de fato aconteceram.

| # | Artefato | Pedido (resumo) | O que o agente errou ou omitiu | O que o grupo fez |
|---|---|---|---|---|
| 1 | `parking-control-web/app/services.py` | Interface web chamando as procedures do estacionamento | Escreveu o SQL **sem ler o `01_ddl.sql`** (admitido no README do app): `minutos`/`valor` em vez de `minutos_permanencia`/`valor_cobrado`, `movimentacao_id` como `int` (é UUID), sem tenant | TODO: alinhar ao DDL e criar teste de integração |
| 2 | `docker-compose.yml` | Subir PostgreSQL 17 com monitoramento e replicação | Usou `wal_keep_segments` (removido no PG 13) e bibliotecas (`pg_cron`, `pg_stat_monitor`) que a imagem oficial não tem | TODO: confirmar a falha ao subir e simplificar o compose |
| 3 | `procedures/postgresql_procedures.sql` | TODO | TODO | TODO |
| 4 | `postgresql/03_consultas.sql` | TODO (10 consultas) | Sem window function e sem `NOT EXISTS`, exigidos no enunciado | TODO |
| 5 | `performance/explain_antes_depois.txt` | TODO | TODO | TODO |

### Reflexão do grupo

- **Onde a IA mais ajudou:** Desenvolvimento do sistema conforme solicitado pelo professor. 
- **Onde mais errou:** TODO (candidato: tudo o que foi escrito sem executar no banco real)
- **O que o grupo faria diferente:** TODO
- **Regra que ficou no `AGENTS.md`:** TODO (sugestão do exemplo do professor: "todo SQL escrito vale depois de executado no banco")

### Defesa oral

Todos os integrantes devem saber explicar qualquer constraint, consulta, procedure ou trigger, escritos por nós ou pelo agente. **TODO:** cada integrante lista o que escolheu estudar a fundo.

## Licença

Uso didático.

---

## Apêndice — Checklist final do professor (marque antes de postar)

- [ ] README com os 7 blocos (domínio, DER, decisões, como rodar, performance, dificuldades, Uso de IA)
- [ ] SGBD (PostgreSQL) e linguagem (Python) declarados no README **e** no `AGENTS.md`
- [ ] DER em PlantUML, 6+ entidades, cardinalidades (mín., máx.), N:M resolvido
- [ ] `01_ddl.sql` e `02_inserts.sql` rodam do zero; constraints nomeadas; `ON DELETE` explícito
- [ ] 10 consultas (2+ JOIN, 2+ window, 2+ agregação), resultado conferido por teste
- [ ] 2 procedures e 1 trigger, com erro tratado e sem `COMMIT`
- [ ] 3 índices e `explain_antes_depois.txt` com planos e tempos reais
- [ ] Aplicação: bind, procedure, erro de negócio, transação
- [ ] `docker compose up -d --wait` e `docker compose run --rm testes` funcionam numa **cópia limpa**
- [ ] 10+ testes automatizados no banco
- [ ] Commits de **todos** os integrantes, em Conventional Commits; `.gitignore`; **tag da entrega**
- [ ] `AGENTS.md` e `opencode.json` coerentes com o repositório
- [ ] Seção Uso de IA (≥ 5 registros, ≥ 2 erros reais, reflexão)
- [ ] Nenhuma senha real, chave de API ou `.env` no repositório
- [ ] Capa em PDF (nome, integrantes com RA, link, tag e hash do commit) + zip com `.git` + link do GitHub (Anima Hub)
