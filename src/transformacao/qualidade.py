"""Testes de qualidade da silver (spec.md, Seção 4.7).

Crítico -> levanta erro e interrompe o pipeline antes da gold.
Alerta  -> registrado em controle.execucao.mensagem; o pipeline continua.
"""

import logging

from sqlalchemy import text

from src.controle import Execucao
from src.db import obter_engine

log = logging.getLogger(__name__)


class FalhaQualidade(Exception):
    """Falha crítica de qualidade de dados."""


def testar_silver(execucao: Execucao) -> None:
    with obter_engine().connect() as conexao:
        # Crítico: total de municípios = total da última resposta da API de Localidades
        esperado, obtido = conexao.execute(text("""
            SELECT
                (SELECT jsonb_array_length(resposta) FROM bronze.resposta_api
                  WHERE recurso = 'ibge_localidades_municipios' ORDER BY dt_ingestao DESC LIMIT 1),
                (SELECT count(*) FROM silver.dim_municipio)
        """)).one()
        if esperado != obtido:
            raise FalhaQualidade(f"dim_municipio tem {obtido} municípios; a API retornou {esperado}")
        log.info("Qualidade: %s municípios (igual à API)", obtido)

        # Crítico: soma das faixas 60+ <= população total do Censo, por município
        violacoes = conexao.execute(text("""
            SELECT count(*) FROM (
                SELECT f.cod_municipio
                FROM silver.fato_indicador_municipal f
                JOIN silver.dim_indicador i USING (cod_indicador)
                WHERE f.ano = 2022 AND i.grupo IN ('pop_60_mais', 'pop_censo_total')
                GROUP BY f.cod_municipio
                HAVING sum(f.valor) FILTER (WHERE i.grupo = 'pop_60_mais')
                     > sum(f.valor) FILTER (WHERE i.grupo = 'pop_censo_total')
            ) x
        """)).scalar()
        if violacoes:
            raise FalhaQualidade(f"{violacoes} municípios com população 60+ maior que o total")

        # Alerta: IPCA 12m composto a partir das variações mensais ~ IPCA 12m oficial (±0,05 p.p.)
        divergencias = conexao.execute(text("""
            WITH mensal AS (
                SELECT data, cod_indicador, valor,
                       (exp(sum(ln(1 + valor / 100)) OVER w) - 1) * 100 AS composto,
                       count(*) OVER w AS meses
                FROM silver.fato_macro_mensal
                WHERE cod_indicador IN ('ipca_geral_mensal', 'ipca_farma_mensal')
                WINDOW w AS (PARTITION BY cod_indicador ORDER BY data ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
            )
            SELECT count(*)
            FROM mensal m
            JOIN silver.fato_macro_mensal o
              ON o.data = m.data AND o.cod_indicador = replace(m.cod_indicador, '_mensal', '_12m')
            WHERE m.meses = 12 AND abs(m.composto - o.valor) > 0.05
        """)).scalar()
        if divergencias:
            alerta = f"Alerta de qualidade: {divergencias} meses com IPCA 12m divergente do composto mensal"
            execucao.alertas.append(alerta)
            log.warning(alerta)
        else:
            log.info("Qualidade: IPCA 12m oficial confere com o composto das variações mensais")
