-- performance/carga.sql
-- Carga de dados para testes de performance: 200k movimentações, 50k veículos

SET LOCAL app.current_tenant_id = '1';

-- Limpar dados de teste anteriores (manter seeds)
DELETE FROM movimentacao WHERE veiculo_id IN (SELECT veiculo_id FROM veiculo WHERE placa LIKE 'PERF%');
DELETE FROM veiculo WHERE placa LIKE 'PERF%';
DELETE FROM cliente WHERE documento LIKE 'PERF%';
DELETE FROM vaga WHERE codigo LIKE 'PERF%';

-- Criar categorias extras se necessário
INSERT INTO categoria_vaga (tenant_id, descricao, valor_primeira_hora, valor_fracao_30min, ativo)
SELECT 1, 'Carro Performance', 25.00, 4.00, TRUE
WHERE NOT EXISTS (SELECT 1 FROM categoria_vaga WHERE descricao = 'Carro Performance');

INSERT INTO categoria_vaga (tenant_id, descricao, valor_primeira_hora, valor_fracao_30min, ativo)
SELECT 1, 'Moto Performance', 10.00, 3.00, TRUE
WHERE NOT EXISTS (SELECT 1 FROM categoria_vaga WHERE descricao = 'Moto Performance');

-- Pegar categoria_ids
\set cat_carro_perf (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro Performance')
\set cat_moto_perf (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Moto Performance')

-- Criar 1000 vagas (500 carro, 500 moto)
DO $$
DECLARE
    i INT;
    cat_carro INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro Performance');
    cat_moto INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Moto Performance');
BEGIN
    FOR i IN 1..500 LOOP
        INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status)
        VALUES (1, cat_carro, 'PERF-C' || LPAD(i::TEXT, 4, '0'), 'Perf-Carro', 'LIVRE')
        ON CONFLICT DO NOTHING;
    END LOOP;

    FOR i IN 1..500 LOOP
        INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status)
        VALUES (1, cat_moto, 'PERF-M' || LPAD(i::TEXT, 4, '0'), 'Perf-Moto', 'LIVRE')
        ON CONFLICT DO NOTHING;
    END LOOP;
END $$;

-- Criar 50.000 clientes e veículos
DO $$
DECLARE
    i INT;
    cli_id BIGINT;
    veic_id BIGINT;
    cat_carro INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro Performance');
    cat_moto INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Moto Performance');
    placas_carro TEXT[] := ARRAY(SELECT 'PERF' || LPAD(g::TEXT, 4, '0') || CHR(65 + (g % 26)) || LPAD((g * 7) % 100, 2, '0') FROM generate_series(1, 25000) g);
    placas_moto TEXT[] := ARRAY(SELECT 'PERF' || LPAD(g::TEXT, 4, '0') || CHR(65 + (g % 26)) || LPAD((g * 11) % 100, 2, '0') FROM generate_series(25001, 50000) g);
BEGIN
    FOR i IN 1..25000 LOOP
        INSERT INTO cliente (tenant_id, nome, documento)
        VALUES (1, 'Perf Cliente ' || i, 'PERF' || LPAD(i::TEXT, 10, '0'))
        ON CONFLICT DO NOTHING
        RETURNING cliente_id INTO cli_id;

        IF cli_id IS NULL THEN
            SELECT cliente_id INTO cli_id FROM cliente WHERE documento = 'PERF' || LPAD(i::TEXT, 10, '0');
        END IF;

        INSERT INTO veiculo (tenant_id, cliente_id, placa, modelo, cor)
        VALUES (1, cli_id, placas_carro[i], 'Modelo ' || (i % 50), 'Cor ' || (i % 10))
        ON CONFLICT DO NOTHING;
    END LOOP;

    FOR i IN 25001..50000 LOOP
        INSERT INTO cliente (tenant_id, nome, documento)
        VALUES (1, 'Perf Cliente ' || i, 'PERF' || LPAD(i::TEXT, 10, '0'))
        ON CONFLICT DO NOTHING
        RETURNING cliente_id INTO cli_id;

        IF cli_id IS NULL THEN
            SELECT cliente_id INTO cli_id FROM cliente WHERE documento = 'PERF' || LPAD(i::TEXT, 10, '0');
        END IF;

        INSERT INTO veiculo (tenant_id, cliente_id, placa, modelo, cor)
        VALUES (1, cli_id, placas_moto[i - 25000], 'Moto ' || (i % 30), 'Cor ' || (i % 8))
        ON CONFLICT DO NOTHING;
    END LOOP;
END $$;

-- Criar 200.000 movimentações (últimos 90 dias)
DO $$
DECLARE
    i INT;
    v_veiculo_id BIGINT;
    v_vaga_id BIGINT;
    v_entrada TIMESTAMPTZ;
    v_saida TIMESTAMPTZ;
    v_minutos INT;
    v_valor NUMERIC(10,2);
    v_op_id BIGINT := (SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin');
    cat_carro INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro Performance');
    cat_moto INT := (SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Moto Performance');
BEGIN
    FOR i IN 1..200000 LOOP
        -- Selecionar veículo aleatório
        SELECT veiculo_id INTO v_veiculo_id
        FROM veiculo
        WHERE placa LIKE 'PERF%'
        ORDER BY random()
        LIMIT 1;

        -- Selecionar vaga da mesma categoria
        SELECT v.vaga_id INTO v_vaga_id
        FROM vaga v
        JOIN veiculo ve ON ve.veiculo_id = v_veiculo_id
        JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
        WHERE v.status = 'LIVRE'
          AND cv.descricao = (SELECT descricao FROM categoria_vaga c2 JOIN veiculo v2 ON v2.categoria_id = c2.categoria_id WHERE v2.veiculo_id = v_veiculo_id)
        ORDER BY random()
        LIMIT 1;

        IF v_vaga_id IS NULL THEN
            CONTINUE;
        END IF;

        -- Data aleatória nos últimos 90 dias
        v_entrada := (NOW() - INTERVAL '90 days') + (random() * INTERVAL '90 days');

        -- 80% chance de ter saída
        IF random() < 0.8 THEN
            v_minutos := 15 + floor(random() * 720); -- 15min a 12h
            v_saida := v_entrada + (v_minutos || ' minutes')::INTERVAL;

            -- Calcular valor baseado na categoria
            SELECT c.valor_primeira_hora, c.valor_fracao_30min
            INTO STRICT v_valor, v_valor
            FROM veiculo ve
            JOIN vaga v ON v.vaga_id = v_vaga_id
            JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
            WHERE ve.veiculo_id = v_veiculo_id;

            -- Lógica simplificada de cobrança
            IF v_minutos <= 15 THEN
                v_valor := 0;
            ELSIF v_minutos <= 60 THEN
                v_valor := (SELECT valor_primeira_hora FROM categoria_vaga c
                    JOIN vaga v ON v.categoria_id = c.categoria_id
                    WHERE v.vaga_id = v_vaga_id);
            ELSE
                v_valor := (SELECT valor_primeira_hora FROM categoria_vaga c
                    JOIN vaga v ON v.categoria_id = c.categoria_id
                    WHERE v.vaga_id = v_vaga_id) +
                    ceil((v_minutos - 60) / 30.0) *
                    (SELECT valor_fracao_30min FROM categoria_vaga c
                        JOIN vaga v ON v.categoria_id = c.categoria_id
                        WHERE v.vaga_id = v_vaga_id);
                -- Teto diária
                IF v_valor > 98 THEN v_valor := 98; END IF;
            END IF;

            INSERT INTO movimentacao (tenant_id, veiculo_id, vaga_id, entrada, saida, minutos_permanencia, valor_cobrado)
            VALUES (1, v_veiculo_id, v_vaga_id, v_entrada, v_saida, v_minutos, v_valor);

            INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
            VALUES (currval('movimentacao_movimentacao_id_seq'::regclass), v_op_id, 'ENTRADA', 1),
                   (currval('movimentacao_movimentacao_id_seq'::regclass), v_op_id, 'SAIDA', 1);

            IF v_valor > 0 THEN
                INSERT INTO pagamento (tenant_id, movimentacao_id, valor)
                VALUES (1, currval('movimentacao_movimentacao_id_seq'::regclass), v_valor);
            END IF;
        ELSE
            -- Movimentação ativa (sem saída)
            INSERT INTO movimentacao (tenant_id, veiculo_id, vaga_id, entrada)
            VALUES (1, v_veiculo_id, v_vaga_id, v_entrada);

            INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
            VALUES (currval('movimentacao_movimentacao_id_seq'::regclass), v_op_id, 'ENTRADA', 1);

            UPDATE vaga SET status = 'OCUPADA' WHERE vaga_id = v_vaga_id;
        END IF;

        IF i % 10000 = 0 THEN
            RAISE NOTICE 'Inseridos % movimentações', i;
        END IF;
    END LOOP;
END $$;

-- Atualizar estatísticas
ANALYZE;