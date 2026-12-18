-- =============================================================================
-- 08_roles.sql
-- Usuários e permissões (spec.md, Seção 6) - princípio do menor privilégio.
-- AS SENHAS NÃO FICAM AQUI. Depois de executar este script, defina-as no SQL Editor:
--   ALTER ROLE radar_pipeline WITH PASSWORD '...';
--   ALTER ROLE radar_app      WITH PASSWORD '...';
-- =============================================================================

-- Cria os usuários se ainda não existirem (sem senha: não conseguem logar até receber uma)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'radar_pipeline') THEN
        CREATE ROLE radar_pipeline LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'radar_app') THEN
        CREATE ROLE radar_app LOGIN;
    END IF;
END
$$;

-- ------------------------------------------------- radar_pipeline (Python/n8n) --
GRANT USAGE ON SCHEMA bronze, silver, gold, controle TO radar_pipeline;

-- Bronze: só lê e insere. SEM UPDATE/DELETE/TRUNCATE -> append-only garantido pelo banco.
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA bronze TO radar_pipeline;

-- Silver: upsert (INSERT ... ON CONFLICT DO UPDATE exige INSERT, UPDATE e SELECT)
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA silver TO radar_pipeline;
GRANT EXECUTE ON FUNCTION silver.fn_atualizar_calendario() TO radar_pipeline;

-- Gold: recarga completa (TRUNCATE + INSERT). Parâmetros só leitura.
GRANT SELECT, INSERT, TRUNCATE ON ALL TABLES IN SCHEMA gold TO radar_pipeline;
REVOKE INSERT, TRUNCATE ON gold.parametro FROM radar_pipeline;

-- Controle: registra execuções e falhas
GRANT SELECT, INSERT, UPDATE ON controle.execucao      TO radar_pipeline;
GRANT SELECT, INSERT         ON controle.falha_chamada TO radar_pipeline;
GRANT SELECT                 ON controle.vw_ultimo_periodo TO radar_pipeline;

-- ---------------------------------------------------------- radar_app (Streamlit) --
GRANT USAGE  ON SCHEMA gold TO radar_app;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO radar_app;

-- ------------------------------------------- Permissões para tabelas futuras --
ALTER DEFAULT PRIVILEGES IN SCHEMA bronze GRANT SELECT, INSERT ON TABLES TO radar_pipeline;
ALTER DEFAULT PRIVILEGES IN SCHEMA silver GRANT SELECT, INSERT, UPDATE ON TABLES TO radar_pipeline;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold   GRANT SELECT, INSERT, TRUNCATE ON TABLES TO radar_pipeline;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold   GRANT SELECT ON TABLES TO radar_app;
