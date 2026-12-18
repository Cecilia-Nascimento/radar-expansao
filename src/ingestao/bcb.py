"""Ingestão do Banco Central - SGS (spec.md, Seções 2.5 e 5.2).

- dataInicial e dataFinal SEMPRE enviadas; janela de no máximo 10 anos por chamada.
- Incremental: a partir da última data na silver MENOS 30 dias (sobreposição para ajustes tardios).
"""

import logging
from datetime import date, timedelta

from sqlalchemy import text

from src import config
from src.controle import Execucao
from src.db import obter_engine
from src.ingestao.bronze import gravar_resposta
from src.ingestao.http import chamar_api

log = logging.getLogger(__name__)

FONTE = "BCB"


def _ultima_data_silver(serie: int) -> date | None:
    """Última data já carregada na silver para a série (None na primeira carga)."""
    with obter_engine().connect() as conexao:
        return conexao.execute(
            text("""
                SELECT max(f.data)
                FROM silver.fato_macro_diario f
                JOIN silver.dim_indicador i USING (cod_indicador)
                WHERE i.fonte = 'BCB' AND i.tabela_origem = :serie
            """),
            {"serie": str(serie)},
        ).scalar()


def _janelas(inicio: date, fim: date) -> list[tuple[date, date]]:
    """Divide o intervalo em janelas de no máximo BCB_JANELA_MAXIMA_ANOS anos."""
    janelas = []
    atual = inicio
    while atual <= fim:
        limite = date(atual.year + config.BCB_JANELA_MAXIMA_ANOS, atual.month, 1) - timedelta(days=1)
        janelas.append((atual, min(limite, fim)))
        atual = min(limite, fim) + timedelta(days=1)
    return janelas


def ingerir_bcb(execucao: Execucao) -> None:
    """Ingere as séries do SGS configuradas em src/config.py."""
    hoje = date.today()
    for serie, cfg in config.SERIES_BCB.items():
        ultima = _ultima_data_silver(serie)
        inicio = (ultima - timedelta(days=config.BCB_SOBREPOSICAO_DIAS)) if ultima \
            else date.fromisoformat(cfg["data_inicial"])
        log.info("BCB: série %s (%s) de %s a %s", serie, cfg["descricao"], inicio, hoje)

        for data_ini, data_fim in _janelas(inicio, hoje):
            url = (f"{config.BCB_URL_BASE}/bcdata.sgs.{serie}/dados?formato=json"
                   f"&dataInicial={data_ini:%d/%m/%Y}&dataFinal={data_fim:%d/%m/%Y}")
            parametros = {"serie": serie, "data_inicial": data_ini.isoformat(), "data_final": data_fim.isoformat()}
            resultado = chamar_api(execucao, FONTE, f"bcb_sgs_{serie}", url)
            if resultado is not None:
                status_http, conteudo = resultado
                gravar_resposta(execucao, FONTE, f"bcb_sgs_{serie}", parametros, url, status_http, conteudo)
