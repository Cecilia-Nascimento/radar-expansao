-- =============================================================================
-- 02_controle.sql
-- Tabelas de controle do pipeline (spec.md, Seção 3.1).
-- Criadas antes da bronze porque bronze.resposta_api referencia controle.execucao.
-- =============================================================================

CREATE TABLE IF NOT EXISTS controle.execucao (
    id_execucao      UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    origem           TEXT        NOT NULL DEFAULT 'manual'
                                 CHECK (origem IN ('manual', 'n8n')),
    dt_inicio        TIMESTAMPTZ NOT NULL DEFAULT now(),
    dt_fim           TIMESTAMPTZ,
    status           TEXT        NOT NULL DEFAULT 'em_andamento'
                                 CHECK (status IN ('em_andamento', 'sucesso', 'parcial', 'falha')),
    qtd_chamadas     INTEGER     NOT NULL DEFAULT 0,
    qtd_gravadas     INTEGER     NOT NULL DEFAULT 0,
    qtd_sem_mudanca  INTEGER     NOT NULL DEFAULT 0,
    qtd_falhas       INTEGER     NOT NULL DEFAULT 0,
    mensagem         TEXT
);

COMMENT ON TABLE controle.execucao IS 'Uma linha por execução do pipeline';

CREATE TABLE IF NOT EXISTS controle.falha_chamada (
    id_falha     BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_execucao  UUID        NOT NULL REFERENCES controle.execucao (id_execucao),
    fonte        TEXT        NOT NULL CHECK (fonte IN ('IBGE', 'BCB')),
    recurso      TEXT        NOT NULL,
    url          TEXT        NOT NULL,
    tentativa    SMALLINT    NOT NULL,
    status_http  SMALLINT,              -- nulo quando não houve resposta (ex.: timeout)
    erro         TEXT        NOT NULL,
    dt_falha     TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE controle.falha_chamada IS 'Uma linha por tentativa de chamada que falhou';
