-- =============================================================================
-- 07_views.sql
-- View usada pelo n8n para decidir se há dado novo (spec.md, Seções 3.1 e 5.5).
-- =============================================================================

CREATE OR REPLACE VIEW controle.vw_ultimo_periodo AS
WITH periodos_ibge AS (
    -- Última versão salva dos metadados /periodos de cada tabela do IBGE
    SELECT DISTINCT ON (recurso)
           replace(recurso, '_periodos', '') AS recurso,
           resposta
    FROM bronze.resposta_api
    WHERE fonte = 'IBGE'
      AND recurso LIKE 'ibge_agregado_%_periodos'
    ORDER BY recurso, dt_ingestao DESC
)
SELECT p.recurso,
       max(e ->> 'id')                                   AS ultimo_periodo,
       max(to_date(e ->> 'modificacao', 'DD/MM/YYYY'))   AS ultima_modificacao
FROM periodos_ibge p
CROSS JOIN LATERAL jsonb_array_elements(p.resposta) AS e
GROUP BY p.recurso

UNION ALL

SELECT 'bcb_sgs_' || i.tabela_origem     AS recurso,
       to_char(max(f.data), 'YYYY-MM-DD') AS ultimo_periodo,
       NULL::date                         AS ultima_modificacao
FROM silver.fato_macro_diario f
JOIN silver.dim_indicador i USING (cod_indicador)
GROUP BY i.tabela_origem;
