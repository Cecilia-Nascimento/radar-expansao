-- =============================================================================
-- gold.ranking_expansao  (spec.md, Seção 3.3) - responde P1
-- Universo: municípios elegíveis (50 mil a 500 mil hab.) com os 4 critérios preenchidos.
-- Nota de cada critério = percentil (0 a 100) contra TODOS os elegíveis do Brasil.
-- Pesos lidos de gold.parametro (soma validada pelo pipeline antes desta etapa).
-- =============================================================================

TRUNCATE gold.ranking_expansao;

INSERT INTO gold.ranking_expansao (
    cod_municipio, nome_municipio, sigla_uf, nome_regiao,
    populacao, pct_60_mais, crescimento_pct, pib_per_capita,
    nota_populacao, nota_pct_60_mais, nota_crescimento, nota_pib_per_capita,
    nota_final, posicao_brasil, posicao_regiao, posicao_uf, dt_calculo
)
WITH pesos AS (
    SELECT max(valor) FILTER (WHERE chave = 'peso_populacao')      AS p_populacao,
           max(valor) FILTER (WHERE chave = 'peso_pct_60_mais')    AS p_60_mais,
           max(valor) FILTER (WHERE chave = 'peso_crescimento')    AS p_crescimento,
           max(valor) FILTER (WHERE chave = 'peso_pib_per_capita') AS p_pib_per_capita
    FROM gold.parametro
),
notas AS (
    SELECT i.*,
           round((percent_rank() OVER (ORDER BY populacao)      * 100)::numeric, 2) AS nota_populacao,
           round((percent_rank() OVER (ORDER BY pct_60_mais)    * 100)::numeric, 2) AS nota_pct_60_mais,
           round((percent_rank() OVER (ORDER BY crescimento_pct)* 100)::numeric, 2) AS nota_crescimento,
           round((percent_rank() OVER (ORDER BY pib_per_capita) * 100)::numeric, 2) AS nota_pib_per_capita
    FROM gold.indicadores_municipio i
    WHERE fl_elegivel AND fl_dados_completos
),
final AS (
    SELECT n.*,
           round(n.nota_populacao      * p.p_populacao
               + n.nota_pct_60_mais    * p.p_60_mais
               + n.nota_crescimento    * p.p_crescimento
               + n.nota_pib_per_capita * p.p_pib_per_capita, 2) AS nota_final
    FROM notas n CROSS JOIN pesos p
)
SELECT cod_municipio, nome_municipio, sigla_uf, nome_regiao,
       populacao, pct_60_mais, crescimento_pct, pib_per_capita,
       nota_populacao, nota_pct_60_mais, nota_crescimento, nota_pib_per_capita,
       nota_final,
       rank() OVER (ORDER BY nota_final DESC, populacao DESC),
       rank() OVER (PARTITION BY nome_regiao ORDER BY nota_final DESC, populacao DESC),
       rank() OVER (PARTITION BY sigla_uf    ORDER BY nota_final DESC, populacao DESC),
       now()
FROM final;
