-- =============================================================================
-- gold.contexto_macro  (spec.md, Seção 3.3) - responde P4 e P5
-- Uma linha por mês COMPLETO, de jan/2020 até o último mês encerrado.
-- Selic = último valor do mês (taxa de política) · Câmbio = média dos dias com cotação.
-- =============================================================================

TRUNCATE gold.contexto_macro;

INSERT INTO gold.contexto_macro (
    mes, ano_mes, selic_fim_mes, selic_var_12m_pp, cambio_medio, cambio_var_12m_pct,
    ipca_geral_mensal, ipca_geral_12m, ipca_geral_12m_var_pp,
    ipca_farma_mensal, ipca_farma_12m, dif_farma_geral_12m_pp, leitura_farma,
    sinal_selic, sinal_ipca, sinal_cambio, classificacao_geral, justificativa, dt_calculo
)
WITH parametros AS (
    SELECT max(valor) FILTER (WHERE chave = 'limite_selic_pp')                 AS limite_selic,
           max(valor) FILTER (WHERE chave = 'limite_ipca_pp')                  AS limite_ipca,
           max(valor) FILTER (WHERE chave = 'meses_comparacao_ipca')::integer  AS meses_ipca,
           max(valor) FILTER (WHERE chave = 'limite_cambio_pct')               AS limite_cambio
    FROM gold.parametro
),
meses AS (
    SELECT DISTINCT date_trunc('month', data)::date AS mes, ano_mes
    FROM silver.dim_calendario
    WHERE data >= DATE '2020-01-01'
      AND data <  date_trunc('month', current_date)       -- só meses completos
),
selic AS (
    SELECT DISTINCT ON (date_trunc('month', data)) date_trunc('month', data)::date AS mes, valor
    FROM silver.fato_macro_diario
    WHERE cod_indicador = 'selic_meta'
    ORDER BY date_trunc('month', data), data DESC
),
cambio AS (
    SELECT date_trunc('month', data)::date AS mes, avg(valor) AS valor
    FROM silver.fato_macro_diario
    WHERE cod_indicador = 'cambio_dolar_compra'
    GROUP BY 1
),
ipca AS (
    SELECT data AS mes,
           max(valor) FILTER (WHERE cod_indicador = 'ipca_geral_mensal') AS geral_mensal,
           max(valor) FILTER (WHERE cod_indicador = 'ipca_geral_12m')    AS geral_12m,
           max(valor) FILTER (WHERE cod_indicador = 'ipca_farma_mensal') AS farma_mensal,
           max(valor) FILTER (WHERE cod_indicador = 'ipca_farma_12m')    AS farma_12m
    FROM silver.fato_macro_mensal
    GROUP BY data
),
base AS (
    SELECT m.mes, m.ano_mes,
           s.valor AS selic_fim_mes,
           s.valor - lag(s.valor, 12) OVER w                     AS selic_var_12m_pp,
           c.valor AS cambio_medio,
           (c.valor / lag(c.valor, 12) OVER w - 1) * 100          AS cambio_var_12m_pct,
           i.geral_mensal, i.geral_12m,
           i.geral_12m - lag(i.geral_12m, p.meses_ipca) OVER w    AS ipca_geral_12m_var_pp,
           i.farma_mensal, i.farma_12m,
           i.farma_12m - i.geral_12m                              AS dif_farma_geral,
           p.limite_selic, p.limite_ipca, p.meses_ipca, p.limite_cambio
    FROM meses m
    LEFT JOIN selic  s ON s.mes = m.mes
    LEFT JOIN cambio c ON c.mes = m.mes
    LEFT JOIN ipca   i ON i.mes = m.mes
    CROSS JOIN parametros p
    WINDOW w AS (ORDER BY m.mes)
),
sinais AS (
    SELECT b.*,
           CASE WHEN selic_var_12m_pp IS NULL THEN NULL
                WHEN selic_var_12m_pp < -limite_selic THEN 'favoravel'
                WHEN selic_var_12m_pp >  limite_selic THEN 'cautela'
                ELSE 'neutro' END AS sinal_selic,
           CASE WHEN ipca_geral_12m_var_pp IS NULL THEN NULL
                WHEN ipca_geral_12m_var_pp < -limite_ipca THEN 'favoravel'
                WHEN ipca_geral_12m_var_pp >  limite_ipca THEN 'cautela'
                ELSE 'neutro' END AS sinal_ipca,
           CASE WHEN cambio_var_12m_pct IS NULL THEN NULL
                WHEN cambio_var_12m_pct < -limite_cambio THEN 'favoravel'
                WHEN cambio_var_12m_pct >  limite_cambio THEN 'cautela'
                ELSE 'neutro' END AS sinal_cambio
    FROM base b
),
contagem AS (
    SELECT s.*,
           (sinal_selic = 'favoravel')::int + (sinal_ipca = 'favoravel')::int + (sinal_cambio = 'favoravel')::int AS qtd_favoravel,
           (sinal_selic = 'cautela')::int   + (sinal_ipca = 'cautela')::int   + (sinal_cambio = 'cautela')::int   AS qtd_cautela
    FROM sinais s
)
SELECT mes, ano_mes,
       round(selic_fim_mes, 2), round(selic_var_12m_pp, 2),
       round(cambio_medio, 4),  round(cambio_var_12m_pct, 2),
       round(geral_mensal, 2),  round(geral_12m, 2), round(ipca_geral_12m_var_pp, 2),
       round(farma_mensal, 2),  round(farma_12m, 2), round(dif_farma_geral, 2),
       CASE WHEN dif_farma_geral IS NULL THEN NULL
            WHEN dif_farma_geral < -0.10 THEN 'abaixo da inflação geral'
            WHEN dif_farma_geral >  0.10 THEN 'acima da inflação geral'
            ELSE 'em linha com a inflação geral' END,
       sinal_selic, sinal_ipca, sinal_cambio,
       -- Regra assimétrica (prudência): favorável só sem nenhum sinal de cautela
       CASE WHEN sinal_selic IS NULL OR sinal_ipca IS NULL OR sinal_cambio IS NULL THEN 'sem dados suficientes'
            WHEN qtd_cautela >= 2 THEN 'cautela'
            WHEN qtd_favoravel >= 2 AND qtd_cautela = 0 THEN 'favoravel'
            ELSE 'neutro' END,
       CASE WHEN sinal_selic IS NULL OR sinal_ipca IS NULL OR sinal_cambio IS NULL
            THEN 'Histórico insuficiente para comparar os três indicadores neste mês.'
            ELSE format('Selic: %s p.p. em 12 meses (%s). IPCA 12m: %s p.p. em %s meses (%s). Câmbio: %s%% em 12 meses (%s).',
                        replace(to_char(selic_var_12m_pp, 'FMSG990.00'), '.', ','), replace(sinal_selic, 'favoravel', 'favorável'),
                        replace(to_char(ipca_geral_12m_var_pp, 'FMSG990.00'), '.', ','), meses_ipca, replace(sinal_ipca, 'favoravel', 'favorável'),
                        replace(to_char(cambio_var_12m_pct, 'FMSG990.00'), '.', ','), replace(sinal_cambio, 'favoravel', 'favorável'))
       END,
       now()
FROM contagem
ORDER BY mes;
