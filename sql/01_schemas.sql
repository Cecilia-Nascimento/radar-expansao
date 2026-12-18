-- =============================================================================
-- 01_schemas.sql
-- Cria os quatro schemas do projeto (spec.md, Seção 3).
-- Idempotente: pode ser executado mais de uma vez sem erro.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS bronze;    -- respostas brutas das APIs
CREATE SCHEMA IF NOT EXISTS silver;    -- modelo estrela tipado e limpo
CREATE SCHEMA IF NOT EXISTS gold;      -- tabelas de negócio
CREATE SCHEMA IF NOT EXISTS controle;  -- funcionamento do pipeline (execuções e falhas)

COMMENT ON SCHEMA bronze   IS 'Respostas das APIs exatamente como vieram (append-only)';
COMMENT ON SCHEMA silver   IS 'Modelo estrela: dimensões e fatos tipados e limpos';
COMMENT ON SCHEMA gold     IS 'Tabelas que respondem às perguntas do prd.md';
COMMENT ON SCHEMA controle IS 'Execuções e falhas do pipeline (não guarda dado de negócio)';
