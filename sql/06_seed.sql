-- =============================================================================
-- 06_seed.sql
-- Dados de referência: dim_indicador, dim_calendario e gold.parametro.
-- Idempotente (ON CONFLICT): executar de novo atualiza os valores.
-- O histórico de alterações destes valores é o próprio Git (git log sql/06_seed.sql).
-- =============================================================================

-- ------------------------------------------------------- silver.dim_indicador --
-- "Mapa" usado pela transformação: (tabela, variável, categoria) -> cod_indicador.
INSERT INTO silver.dim_indicador
    (cod_indicador, nome, unidade, fonte, tabela_origem, variavel_origem, categoria_origem, periodicidade, grupo)
VALUES
    ('populacao_estimada', 'População residente estimada',              'pessoas', 'IBGE', '6579',  '9324', NULL,         'anual',  'populacao'),
    ('pib',                'PIB a preços correntes',                    'R$',      'IBGE', '5938',  '37',   NULL,         'anual',  'pib'),
    ('pop_censo_total',    'População residente (Censo) - total',       'pessoas', 'IBGE', '9514',  '93',   '287:100362', 'anual',  'pop_censo_total'),
    ('pop_censo_60_64',    'População residente (Censo) - 60 a 64 anos','pessoas', 'IBGE', '9514',  '93',   '287:93095',  'anual',  'pop_60_mais'),
    ('pop_censo_65_69',    'População residente (Censo) - 65 a 69 anos','pessoas', 'IBGE', '9514',  '93',   '287:93096',  'anual',  'pop_60_mais'),
    ('pop_censo_70_74',    'População residente (Censo) - 70 a 74 anos','pessoas', 'IBGE', '9514',  '93',   '287:93097',  'anual',  'pop_60_mais'),
    ('pop_censo_75_79',    'População residente (Censo) - 75 a 79 anos','pessoas', 'IBGE', '9514',  '93',   '287:93098',  'anual',  'pop_60_mais'),
    ('pop_censo_80_84',    'População residente (Censo) - 80 a 84 anos','pessoas', 'IBGE', '9514',  '93',   '287:49108',  'anual',  'pop_60_mais'),
    ('pop_censo_85_89',    'População residente (Censo) - 85 a 89 anos','pessoas', 'IBGE', '9514',  '93',   '287:49109',  'anual',  'pop_60_mais'),
    ('pop_censo_90_94',    'População residente (Censo) - 90 a 94 anos','pessoas', 'IBGE', '9514',  '93',   '287:60040',  'anual',  'pop_60_mais'),
    ('pop_censo_95_99',    'População residente (Censo) - 95 a 99 anos','pessoas', 'IBGE', '9514',  '93',   '287:60041',  'anual',  'pop_60_mais'),
    ('pop_censo_100_mais', 'População residente (Censo) - 100 anos ou mais','pessoas','IBGE','9514', '93',   '287:6653',   'anual',  'pop_60_mais'),
    ('ipca_geral_mensal',  'IPCA - índice geral - variação mensal',     '%',       'IBGE', '7060',  '63',   '315:7169',   'mensal', 'ipca'),
    ('ipca_geral_12m',     'IPCA - índice geral - acumulado 12 meses',  '%',       'IBGE', '7060',  '2265', '315:7169',   'mensal', 'ipca'),
    ('ipca_farma_mensal',  'IPCA - produtos farmacêuticos - variação mensal',    '%', 'IBGE', '7060', '63',   '315:7662', 'mensal', 'ipca'),
    ('ipca_farma_12m',     'IPCA - produtos farmacêuticos - acumulado 12 meses', '%', 'IBGE', '7060', '2265', '315:7662', 'mensal', 'ipca'),
    ('selic_meta',         'Meta Selic',                                '% a.a.',  'BCB',  '432',   NULL,   NULL,         'diaria', 'juros'),
    ('cambio_dolar_compra','Dólar comercial - compra',                  'R$',      'BCB',  '10813', NULL,   NULL,         'diaria', 'cambio')
ON CONFLICT (cod_indicador) DO UPDATE SET
    nome = EXCLUDED.nome, unidade = EXCLUDED.unidade, fonte = EXCLUDED.fonte,
    tabela_origem = EXCLUDED.tabela_origem, variavel_origem = EXCLUDED.variavel_origem,
    categoria_origem = EXCLUDED.categoria_origem, periodicidade = EXCLUDED.periodicidade,
    grupo = EXCLUDED.grupo;

-- ------------------------------------------------------ silver.dim_calendario --
-- Função reutilizável: o pipeline a executa a cada carga para estender o calendário.
-- Intervalo: 01/01/2020 até 31/12 do ano seguinte ao atual (calculado, nunca fixo).
CREATE OR REPLACE FUNCTION silver.fn_atualizar_calendario()
RETURNS INTEGER
LANGUAGE sql
AS $$
    WITH dias AS (
        SELECT d::date AS data
        FROM generate_series(
            DATE '2020-01-01',
            (date_trunc('year', current_date) + INTERVAL '2 years' - INTERVAL '1 day')::date,
            INTERVAL '1 day'
        ) AS d
    ), ins AS (
        INSERT INTO silver.dim_calendario
            (data, ano, mes, dia, ano_mes, trimestre, dia_semana, fl_fim_de_semana)
        SELECT data,
               EXTRACT(YEAR    FROM data)::smallint,
               EXTRACT(MONTH   FROM data)::smallint,
               EXTRACT(DAY     FROM data)::smallint,
               (EXTRACT(YEAR FROM data) * 100 + EXTRACT(MONTH FROM data))::integer,
               EXTRACT(QUARTER FROM data)::smallint,
               EXTRACT(ISODOW  FROM data)::smallint,
               EXTRACT(ISODOW  FROM data) IN (6, 7)
        FROM dias
        ON CONFLICT (data) DO NOTHING
        RETURNING 1
    )
    SELECT count(*)::integer FROM ins;
$$;

SELECT silver.fn_atualizar_calendario();

-- ----------------------------------------------------------- gold.parametro --
INSERT INTO gold.parametro (chave, valor, categoria, unidade, descricao) VALUES
    ('peso_populacao',        0.30,   'peso',         'fração',     'Tamanho do mercado: volume potencial de clientes'),
    ('peso_pct_60_mais',      0.30,   'peso',         'fração',     'Proporção de idosos, maiores consumidores de medicamentos de uso contínuo'),
    ('peso_crescimento',      0.25,   'peso',         'fração',     'Potencial de ampliação da demanda'),
    ('peso_pib_per_capita',   0.15,   'peso',         'fração',     'Peso reduzido: mede produção, não renda das famílias'),
    ('pop_minima',            50000,  'filtro',       'habitantes', 'Abaixo disso, mercado pequeno para o modelo de loja'),
    ('pop_maxima',            500000, 'filtro',       'habitantes', 'Acima disso, fora da estratégia atual (aluguel e concorrência)'),
    ('limite_selic_pp',       0.25,   'limite_macro', 'p.p.',       'Variação mínima da Selic em 12 meses para sinalizar mudança'),
    ('limite_ipca_pp',        0.25,   'limite_macro', 'p.p.',       'Variação mínima do IPCA 12m para sinalizar aceleração ou desaceleração'),
    ('meses_comparacao_ipca', 3,      'limite_macro', 'meses',      'Janela de comparação do IPCA 12m'),
    ('limite_cambio_pct',     5,      'limite_macro', '%',          'Variação mínima do câmbio em 12 meses para sinalizar mudança')
ON CONFLICT (chave) DO UPDATE SET
    valor = EXCLUDED.valor, categoria = EXCLUDED.categoria,
    unidade = EXCLUDED.unidade, descricao = EXCLUDED.descricao;
