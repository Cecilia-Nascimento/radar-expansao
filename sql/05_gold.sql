-- =============================================================================
-- 05_gold.sql
-- Tabelas da gold (spec.md, Seção 3.3).
-- O conteúdo é calculado pelos scripts de sql/gold/ (TRUNCATE + INSERT em transação).
-- =============================================================================

-- Regras de negócio configuráveis (pesos, filtro, limites). Lida pelo Streamlit.
CREATE TABLE IF NOT EXISTS gold.parametro (
    chave      TEXT          PRIMARY KEY,
    valor      NUMERIC(12,4) NOT NULL,
    categoria  TEXT          NOT NULL CHECK (categoria IN ('peso', 'filtro', 'limite_macro')),
    unidade    TEXT          NOT NULL,
    descricao  TEXT          NOT NULL
);

-- Uma linha por município do Brasil. Responde P2 e P3.
CREATE TABLE IF NOT EXISTS gold.indicadores_municipio (
    cod_municipio       INTEGER       PRIMARY KEY,
    nome_municipio      TEXT          NOT NULL,
    sigla_uf            CHAR(2)       NOT NULL,
    nome_regiao         TEXT          NOT NULL,
    populacao           INTEGER,
    ano_populacao       SMALLINT,
    populacao_2022      INTEGER,
    crescimento_pct     NUMERIC(8,2),
    pop_60_mais         INTEGER,
    pct_60_mais         NUMERIC(6,2),
    pib                 NUMERIC(20,2),
    ano_pib             SMALLINT,
    populacao_ano_pib   INTEGER,
    pib_per_capita      NUMERIC(14,2),
    fl_elegivel         BOOLEAN       NOT NULL,
    fl_dados_completos  BOOLEAN       NOT NULL,
    dt_calculo          TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- Uma linha por município elegível com dados completos. Responde P1.
CREATE TABLE IF NOT EXISTS gold.ranking_expansao (
    cod_municipio        INTEGER       PRIMARY KEY,
    nome_municipio       TEXT          NOT NULL,
    sigla_uf             CHAR(2)       NOT NULL,
    nome_regiao          TEXT          NOT NULL,
    populacao            INTEGER       NOT NULL,
    pct_60_mais          NUMERIC(6,2)  NOT NULL,
    crescimento_pct      NUMERIC(8,2)  NOT NULL,
    pib_per_capita       NUMERIC(14,2) NOT NULL,
    nota_populacao       NUMERIC(5,2)  NOT NULL,
    nota_pct_60_mais     NUMERIC(5,2)  NOT NULL,
    nota_crescimento     NUMERIC(5,2)  NOT NULL,
    nota_pib_per_capita  NUMERIC(5,2)  NOT NULL,
    nota_final           NUMERIC(5,2)  NOT NULL,
    posicao_brasil       INTEGER       NOT NULL,
    posicao_regiao       INTEGER       NOT NULL,
    posicao_uf           INTEGER       NOT NULL,
    dt_calculo           TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- Uma linha por mês completo. Responde P4 e P5.
CREATE TABLE IF NOT EXISTS gold.contexto_macro (
    mes                     DATE          PRIMARY KEY,
    ano_mes                 INTEGER       NOT NULL,
    selic_fim_mes           NUMERIC(6,2),
    selic_var_12m_pp        NUMERIC(6,2),
    cambio_medio            NUMERIC(10,4),
    cambio_var_12m_pct      NUMERIC(8,2),
    ipca_geral_mensal       NUMERIC(6,2),
    ipca_geral_12m          NUMERIC(6,2),
    ipca_geral_12m_var_pp   NUMERIC(6,2),
    ipca_farma_mensal       NUMERIC(6,2),
    ipca_farma_12m          NUMERIC(6,2),
    dif_farma_geral_12m_pp  NUMERIC(6,2),
    leitura_farma           TEXT,
    sinal_selic             TEXT CHECK (sinal_selic  IN ('favoravel', 'neutro', 'cautela')),
    sinal_ipca              TEXT CHECK (sinal_ipca   IN ('favoravel', 'neutro', 'cautela')),
    sinal_cambio            TEXT CHECK (sinal_cambio IN ('favoravel', 'neutro', 'cautela')),
    classificacao_geral     TEXT NOT NULL
                            CHECK (classificacao_geral IN ('favoravel', 'neutro', 'cautela', 'sem dados suficientes')),
    justificativa           TEXT NOT NULL,
    dt_calculo              TIMESTAMPTZ   NOT NULL DEFAULT now()
);
