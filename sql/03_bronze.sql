-- =============================================================================
-- 03_bronze.sql
-- Tabela única de aterrissagem (landing zone) para todas as fontes (spec.md, Seção 3.1).
-- Regra: APPEND-ONLY. Nunca recebe UPDATE nem DELETE (garantido também por permissão, 08_roles.sql).
-- =============================================================================

CREATE TABLE IF NOT EXISTS bronze.resposta_api (
    id_resposta    BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_execucao    UUID        NOT NULL REFERENCES controle.execucao (id_execucao),
    fonte          TEXT        NOT NULL CHECK (fonte IN ('IBGE', 'BCB')),
    recurso        TEXT        NOT NULL,   -- ex.: ibge_agregado_6579, bcb_sgs_432
    parametros     JSONB       NOT NULL,   -- ex.: {"tabela": 6579, "periodo": "2026", "uf": 31}
    url            TEXT        NOT NULL,
    status_http    SMALLINT    NOT NULL,
    resposta       JSONB       NOT NULL,   -- o JSON inteiro, sem nenhuma transformação
    hash_resposta  TEXT        NOT NULL,   -- SHA-256 do conteúdo (evita cópias repetidas)
    dt_ingestao    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Encontra rapidamente a versão mais recente de cada recurso.
CREATE INDEX IF NOT EXISTS ix_resposta_api_recurso_dt
    ON bronze.resposta_api (recurso, dt_ingestao DESC);

COMMENT ON TABLE bronze.resposta_api IS
    'Respostas das APIs exatamente como vieram. Append-only. Lote = recurso + parametros.';
