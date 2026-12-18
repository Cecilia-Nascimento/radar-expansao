"""Ingestão do IBGE: Localidades e Agregados (spec.md, Seções 2.2, 2.3, 2.4 e 5.2).

Carga incremental dos Agregados - um lote é (re)buscado quando:
  - nunca foi ingerido; OU
  - a data de 'modificacao' do período no IBGE é igual ou posterior à última ingestão do lote
    (o IBGE revisou o dado depois que o buscamos).
Isso cobre períodos novos, revisões e lotes que falharam em execuções anteriores.
"""

import logging
from datetime import datetime

from src import config
from src.controle import Execucao
from src.ingestao.bronze import gravar_resposta, ultima_ingestao_do_lote
from src.ingestao.http import chamar_api

log = logging.getLogger(__name__)

FONTE = "IBGE"


def _buscar_e_gravar(execucao: Execucao, recurso: str, parametros: dict, url: str) -> object | None:
    """Chama a API e grava na bronze. Retorna o JSON (ou None se a chamada falhou)."""
    resultado = chamar_api(execucao, FONTE, recurso, url)
    if resultado is None:
        return None
    status_http, conteudo = resultado
    gravar_resposta(execucao, FONTE, recurso, parametros, url, status_http, conteudo)
    return conteudo


# ------------------------------------------------------------- Localidades --

def ingerir_localidades(execucao: Execucao) -> list[int]:
    """Busca regiões, estados e municípios (carga completa). Retorna os códigos das UFs."""
    base = f"{config.IBGE_URL_BASE}/v1/localidades"
    for nivel in ("regioes", "estados", "municipios"):
        conteudo = _buscar_e_gravar(execucao, f"ibge_localidades_{nivel}", {}, f"{base}/{nivel}")
        if nivel == "estados":
            estados = conteudo
    if not estados:
        raise RuntimeError("Não foi possível obter a lista de UFs do IBGE: a ingestão dos Agregados depende dela.")
    # As UFs são lidas da API, nunca de uma lista fixa no código (spec.md, 2.4)
    return sorted(estado["id"] for estado in estados)


# --------------------------------------------------------------- Agregados --

def _periodos_disponiveis(execucao: Execucao, tabela: int) -> dict[str, datetime] | None:
    """Consulta /periodos, grava os metadados na bronze e retorna {periodo: data_modificacao}."""
    url = f"{config.IBGE_URL_BASE}/v3/agregados/{tabela}/periodos"
    conteudo = _buscar_e_gravar(execucao, f"ibge_agregado_{tabela}_periodos", {"tabela": tabela}, url)
    if conteudo is None:
        return None
    inicial = config.AGREGADOS_IBGE[tabela]["periodo_inicial"]
    return {
        item["id"]: datetime.strptime(item["modificacao"], "%d/%m/%Y").date()
        for item in conteudo
        if item["id"] >= inicial          # mesmo comprimento ('2024', '202001') -> comparação de texto ok
    }


def _lote_desatualizado(recurso: str, parametros: dict, modificacao) -> bool:
    """True se o lote nunca foi ingerido ou se o IBGE o modificou depois da última ingestão."""
    ultima = ultima_ingestao_do_lote(recurso, parametros)
    return ultima is None or modificacao >= ultima


def _montar_url(tabela: int, periodos: str, localidades: str) -> str:
    cfg = config.AGREGADOS_IBGE[tabela]
    url = (f"{config.IBGE_URL_BASE}/v3/agregados/{tabela}/periodos/{periodos}"
           f"/variaveis/{cfg['variaveis']}?localidades={localidades}")
    if cfg["classificacao"]:
        url += f"&classificacao={cfg['classificacao']}"
    return url


def ingerir_agregado(execucao: Execucao, tabela: int, ufs: list[int]) -> None:
    """Ingere uma tabela dos Agregados em lotes (1 UF x 1 período; IPCA: 1 ano por chamada)."""
    recurso = f"ibge_agregado_{tabela}"
    periodos = _periodos_disponiveis(execucao, tabela)
    if periodos is None:
        log.error("Sem metadados de períodos da tabela %s - tabela ignorada nesta execução", tabela)
        return

    if config.AGREGADOS_IBGE[tabela]["nivel"] == "N1":
        # IPCA (Brasil): um lote por ano, com todos os meses disponíveis daquele ano
        anos: dict[str, list[str]] = {}
        for periodo in sorted(periodos):
            anos.setdefault(periodo[:4], []).append(periodo)
        for ano, meses in anos.items():
            parametros = {"tabela": tabela, "ano": int(ano)}
            modificacao = max(periodos[m] for m in meses)
            if _lote_desatualizado(recurso, parametros, modificacao):
                url = _montar_url(tabela, "|".join(meses), "N1[all]")
                _buscar_e_gravar(execucao, recurso, parametros, url)
        return

    # Municípios: um lote por UF e por período
    for periodo, modificacao in sorted(periodos.items()):
        for uf in ufs:
            parametros = {"tabela": tabela, "periodo": periodo, "uf": uf}
            if _lote_desatualizado(recurso, parametros, modificacao):
                url = _montar_url(tabela, periodo, f"N6[N3[{uf}]]")
                _buscar_e_gravar(execucao, recurso, parametros, url)
        log.info("Tabela %s, período %s: concluída", tabela, periodo)


def ingerir_ibge(execucao: Execucao) -> None:
    """Ponto de entrada da ingestão do IBGE."""
    log.info("IBGE: localidades")
    ufs = ingerir_localidades(execucao)
    for tabela, cfg in config.AGREGADOS_IBGE.items():
        log.info("IBGE: tabela %s (%s)", tabela, cfg["descricao"])
        ingerir_agregado(execucao, tabela, ufs)
