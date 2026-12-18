-- =============================================================================
-- gold.indicadores_municipio  (spec.md, Seção 3.3) - responde P2 e P3
-- Uma linha por município do Brasil, elegível ou não.
-- Executado pelo pipeline dentro de uma transação (TRUNCATE + INSERT).
-- =============================================================================

TRUNCATE gold.indicadores_municipio;

INSERT INTO gold.indicadores_municipio (
    cod_municipio, nome_municipio, sigla_uf, nome_regiao,
    populacao, ano_populacao, populacao_2022, crescimento_pct,
    pop_60_mais, pct_60_mais,
    pib, ano_pib, populacao_ano_pib, pib_per_capita,
    fl_elegivel, fl_dados_completos, dt_calculo
)
WITH parametros AS (
    SELECT max(valor) FILTER (WHERE chave = 'pop_minima') AS pop_minima,
           max(valor) FILTER (WHERE chave = 'pop_maxima') AS pop_maxima
    FROM gold.parametro
),
fato AS (
    SELECT f.cod_municipio, f.cod_indicador, f.ano, f.valor, i.grupo
    FROM silver.fato_indicador_municipal f
    JOIN silver.dim_indicador i USING (cod_indicador)
),
-- População: estimativa do ano mais recente disponível
populacao_atual AS (
    SELECT DISTINCT ON (cod_municipio) cod_municipio, ano, valor
    FROM fato
    WHERE cod_indicador = 'populacao_estimada' AND valor IS NOT NULL
    ORDER BY cod_municipio, ano DESC
),
-- Censo 2022: total e soma das faixas de 60 anos ou mais (nível 1 -> sem dupla contagem)
censo AS (
    SELECT cod_municipio,
           sum(valor) FILTER (WHERE grupo = 'pop_censo_total') AS total,
           sum(valor) FILTER (WHERE grupo = 'pop_60_mais')     AS pop_60_mais
    FROM fato
    WHERE ano = 2022 AND grupo IN ('pop_censo_total', 'pop_60_mais')
    GROUP BY cod_municipio
),
-- pop(Y): estimativa do ano Y; se não existir e Y = 2022, o Censo
populacao_por_ano AS (
    SELECT DISTINCT ON (cod_municipio, ano) cod_municipio, ano, valor
    FROM (
        SELECT cod_municipio, ano, valor, 1 AS prioridade
        FROM fato WHERE cod_indicador = 'populacao_estimada' AND valor IS NOT NULL
        UNION ALL
        SELECT cod_municipio, 2022, total, 2 FROM censo WHERE total IS NOT NULL
    ) x
    ORDER BY cod_municipio, ano, prioridade
),
-- Regra do ano comum: maior ano Y com PIB(Y) e pop(Y). Nunca mistura anos.
pib_per_capita AS (
    SELECT DISTINCT ON (f.cod_municipio)
           f.cod_municipio, f.ano AS ano_pib, f.valor AS pib, p.valor AS populacao_ano_pib
    FROM fato f
    JOIN populacao_por_ano p ON p.cod_municipio = f.cod_municipio AND p.ano = f.ano
    WHERE f.cod_indicador = 'pib' AND f.valor IS NOT NULL AND p.valor > 0
    ORDER BY f.cod_municipio, f.ano DESC
)
SELECT m.cod_municipio,
       m.nome,
       u.sigla,
       r.nome,
       pa.valor::integer,
       pa.ano,
       c.total::integer,
       round((pa.valor / nullif(c.total, 0) - 1) * 100, 2),
       c.pop_60_mais::integer,
       round(c.pop_60_mais / nullif(c.total, 0) * 100, 2),
       round(pp.pib, 2),
       pp.ano_pib,
       pp.populacao_ano_pib::integer,
       round(pp.pib / pp.populacao_ano_pib, 2),
       coalesce(pa.valor BETWEEN prm.pop_minima AND prm.pop_maxima, false),
       (pa.valor IS NOT NULL AND c.total IS NOT NULL AND c.pop_60_mais IS NOT NULL AND pp.pib IS NOT NULL),
       now()
FROM silver.dim_municipio m
JOIN silver.dim_uf u     ON u.cod_uf = m.cod_uf
JOIN silver.dim_regiao r ON r.cod_regiao = u.cod_regiao
LEFT JOIN populacao_atual pa ON pa.cod_municipio = m.cod_municipio
LEFT JOIN censo c            ON c.cod_municipio = m.cod_municipio
LEFT JOIN pib_per_capita pp  ON pp.cod_municipio = m.cod_municipio
CROSS JOIN parametros prm;
