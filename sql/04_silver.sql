-- =============================================================================
-- 04_silver.sql
-- Modelo estrela da silver (spec.md, Seção 3.2).
-- Ordem: dimensões antes dos fatos (chaves estrangeiras).
-- Escrita pelo pipeline: upsert pela chave primária (INSERT ... ON CONFLICT).
-- =============================================================================

-- ---------------------------------------------------------------- Dimensões --

CREATE TABLE IF NOT EXISTS silver.dim_regiao (
    cod_regiao  SMALLINT PRIMARY KEY,
    sigla       CHAR(2)  NOT NULL UNIQUE,
    nome        TEXT     NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.dim_uf (
    cod_uf      SMALLINT PRIMARY KEY,
    sigla       CHAR(2)  NOT NULL UNIQUE,
    nome        TEXT     NOT NULL,
    cod_regiao  SMALLINT NOT NULL REFERENCES silver.dim_regiao (cod_regiao)
);

CREATE TABLE IF NOT EXISTS silver.dim_municipio (
    cod_municipio  INTEGER  PRIMARY KEY,
    nome           TEXT     NOT NULL,
    cod_uf         SMALLINT NOT NULL REFERENCES silver.dim_uf (cod_uf),
    -- A UF é derivada dos 2 primeiros dígitos do código (nunca do aninhamento da API).
    CONSTRAINT ck_dim_municipio_uf CHECK (cod_municipio / 100000 = cod_uf)
);

CREATE TABLE IF NOT EXISTS silver.dim_calendario (
    data              DATE     PRIMARY KEY,
    ano               SMALLINT NOT NULL,
    mes               SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
    dia               SMALLINT NOT NULL,
    ano_mes           INTEGER  NOT NULL,          -- AAAAMM, liga com o período do IPCA
    trimestre         SMALLINT NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    dia_semana        SMALLINT NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),  -- ISO: 1 = segunda
    fl_fim_de_semana  BOOLEAN  NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.dim_indicador (
    cod_indicador     TEXT PRIMARY KEY,
    nome              TEXT NOT NULL,
    unidade           TEXT NOT NULL,       -- unidade APÓS a padronização da silver
    fonte             TEXT NOT NULL CHECK (fonte IN ('IBGE', 'BCB')),
    tabela_origem     TEXT NOT NULL,       -- tabela do IBGE ou série do SGS
    variavel_origem   TEXT,                -- nulo para o BCB
    categoria_origem  TEXT,                -- formato 'classificacao:categoria' (ex.: '287:93095')
    periodicidade     TEXT NOT NULL CHECK (periodicidade IN ('anual', 'mensal', 'diaria')),
    grupo             TEXT                 -- usado pela gold (ex.: 'pop_60_mais')
);

-- --------------------------------------------------------------------- Fatos --

-- Grão: 1 município x 1 indicador x 1 ano
CREATE TABLE IF NOT EXISTS silver.fato_indicador_municipal (
    cod_municipio   INTEGER       NOT NULL REFERENCES silver.dim_municipio (cod_municipio),
    cod_indicador   TEXT          NOT NULL REFERENCES silver.dim_indicador (cod_indicador),
    ano             SMALLINT      NOT NULL,
    valor           NUMERIC(20,4),          -- nulo quando a fonte publicou '..', '...' ou 'X'
    id_resposta     BIGINT        NOT NULL REFERENCES bronze.resposta_api (id_resposta),
    dt_atualizacao  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (cod_municipio, cod_indicador, ano)
);

-- Grão: 1 dia x 1 indicador (Selic, câmbio). Só os dias publicados pela fonte.
CREATE TABLE IF NOT EXISTS silver.fato_macro_diario (
    data            DATE          NOT NULL REFERENCES silver.dim_calendario (data),
    cod_indicador   TEXT          NOT NULL REFERENCES silver.dim_indicador (cod_indicador),
    valor           NUMERIC(12,4),
    id_resposta     BIGINT        NOT NULL REFERENCES bronze.resposta_api (id_resposta),
    dt_atualizacao  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (data, cod_indicador)
);

-- Grão: 1 mês x 1 indicador (IPCA). data = primeiro dia do mês de referência.
CREATE TABLE IF NOT EXISTS silver.fato_macro_mensal (
    data            DATE          NOT NULL REFERENCES silver.dim_calendario (data),
    cod_indicador   TEXT          NOT NULL REFERENCES silver.dim_indicador (cod_indicador),
    valor           NUMERIC(10,4),
    id_resposta     BIGINT        NOT NULL REFERENCES bronze.resposta_api (id_resposta),
    dt_atualizacao  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (data, cod_indicador),
    CONSTRAINT ck_fato_macro_mensal_dia1 CHECK (EXTRACT(DAY FROM data) = 1)
);
