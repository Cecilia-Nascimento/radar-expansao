"""Bronze -> Silver (spec.md, Seções 3.2, 4.1, 4.3, 4.4 e 4.5).

- Lê sempre a VERSÃO VIGENTE (mais recente) de cada lote da bronze.
- Modo incremental: só os lotes que ganharam versão nova nesta execução.
- Modo completo: todas as versões vigentes (reprocessa sem chamar as APIs).
- Escrita: upsert pela chave primária, em blocos de 1.000 linhas (execute_values).
"""

import logging
import uuid
from collections.abc import Iterable
from decimal import Decimal

from psycopg2.extras import execute_values
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src import config
from src.db import obter_engine
from src.transformacao.achatamento import achatar_agregado
from src.transformacao.limpeza import converter_data_bcb, converter_periodo_mensal, converter_valor

log = logging.getLogger(__name__)

MIL = Decimal(1000)


# ------------------------------------------------------------------ Apoio --

def _lotes_vigentes(conexao: Connection, recurso: str, id_execucao: uuid.UUID | None) -> list:
    """Versão mais recente de cada lote do recurso. Com id_execucao, só os gravados nessa execução."""
    linhas = conexao.execute(
        text("""
            SELECT id_resposta, parametros, resposta, id_execucao
            FROM (
                SELECT DISTINCT ON (parametros) id_resposta, parametros, resposta, id_execucao, dt_ingestao
                FROM bronze.resposta_api
                WHERE recurso = :recurso
                ORDER BY parametros, dt_ingestao DESC
            ) vigente
            ORDER BY dt_ingestao
        """),
        {"recurso": recurso},
    ).all()
    if id_execucao is None:
        return linhas
    return [linha for linha in linhas if linha.id_execucao == id_execucao]


def _upsert(conexao: Connection, tabela: str, colunas: list[str], chaves: list[str],
            linhas: Iterable[tuple], tem_dt_atualizacao: bool = True) -> int:
    """INSERT ... ON CONFLICT DO UPDATE em blocos. Remove chaves repetidas (fica a última)."""
    posicoes_chave = [colunas.index(c) for c in chaves]
    unicas = {tuple(linha[i] for i in posicoes_chave): linha for linha in linhas}
    if not unicas:
        return 0
    atualizar = [f"{c} = EXCLUDED.{c}" for c in colunas if c not in chaves]
    if tem_dt_atualizacao:
        atualizar.append("dt_atualizacao = now()")
    sql = (f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES %s "
           f"ON CONFLICT ({', '.join(chaves)}) DO UPDATE SET {', '.join(atualizar)}")
    cursor = conexao.connection.cursor()
    execute_values(cursor, sql, list(unicas.values()), page_size=1000)
    return len(unicas)


def _mapa_indicadores(conexao: Connection) -> dict:
    """(tabela, variavel, 'classificacao:categoria' ou None) -> cod_indicador, a partir da dim_indicador."""
    linhas = conexao.execute(text("""
        SELECT cod_indicador, tabela_origem, variavel_origem, categoria_origem
        FROM silver.dim_indicador WHERE fonte = 'IBGE'
    """)).all()
    return {(l.tabela_origem, l.variavel_origem, l.categoria_origem): l.cod_indicador for l in linhas}


def _identificar_indicador(mapa: dict, tabela: int, linha: dict) -> str:
    """Traduz uma linha achatada para cod_indicador. Combinação não mapeada -> ERRO (spec.md, 4.3)."""
    cfg = config.AGREGADOS_IBGE[tabela]
    categorias = dict(linha["categorias"])

    # Classificações fixadas no Total: valida e remove (se vier outra categoria, a chamada estava errada)
    for classificacao, categoria_esperada in cfg.get("categorias_fixas", {}).items():
        recebida = categorias.pop(classificacao, None)
        if recebida != categoria_esperada:
            raise ValueError(f"Tabela {tabela}: classificação {classificacao} veio com categoria "
                             f"{recebida}, esperado {categoria_esperada}")

    if len(categorias) > 1:
        raise ValueError(f"Tabela {tabela}: mais de uma classificação variável: {categorias}")
    categoria = next((f"{c}:{k}" for c, k in categorias.items()), None)

    chave = (str(tabela), linha["variavel"], categoria)
    if chave not in mapa:
        raise ValueError(f"Combinação não mapeada na silver.dim_indicador: {chave}")
    return mapa[chave]


# ------------------------------------------------------ Localidades (4.4) --

def _uf_do_aninhamento(municipio: dict) -> int | None:
    """UF pelo aninhamento, usada SÓ como teste de qualidade (pode vir null)."""
    for caminho in (("microrregiao", "mesorregiao", "UF"), ("regiao-imediata", "regiao-intermediaria", "UF")):
        no = municipio
        for chave in caminho:
            no = no.get(chave) if isinstance(no, dict) else None
        if isinstance(no, dict) and "id" in no:
            return int(no["id"])
    return None


def carregar_localidades(conexao: Connection, id_execucao: uuid.UUID | None) -> None:
    """Regiões -> UFs -> municípios (ordem das chaves estrangeiras)."""
    for lote in _lotes_vigentes(conexao, "ibge_localidades_regioes", id_execucao):
        n = _upsert(conexao, "silver.dim_regiao", ["cod_regiao", "sigla", "nome"], ["cod_regiao"],
                    [(r["id"], r["sigla"], r["nome"]) for r in lote.resposta], tem_dt_atualizacao=False)
        log.info("dim_regiao: %s linhas", n)

    for lote in _lotes_vigentes(conexao, "ibge_localidades_estados", id_execucao):
        n = _upsert(conexao, "silver.dim_uf", ["cod_uf", "sigla", "nome", "cod_regiao"], ["cod_uf"],
                    [(e["id"], e["sigla"], e["nome"], e["regiao"]["id"]) for e in lote.resposta],
                    tem_dt_atualizacao=False)
        log.info("dim_uf: %s linhas", n)

    for lote in _lotes_vigentes(conexao, "ibge_localidades_municipios", id_execucao):
        linhas = []
        for m in lote.resposta:
            cod_municipio = int(m["id"])
            cod_uf = cod_municipio // 100000          # UF = 2 primeiros dígitos do código
            uf_aninhada = _uf_do_aninhamento(m)
            if uf_aninhada is not None and uf_aninhada != cod_uf:
                raise ValueError(f"Município {cod_municipio}: UF do código ({cod_uf}) "
                                 f"difere da UF do aninhamento ({uf_aninhada})")
            linhas.append((cod_municipio, m["nome"], cod_uf))
        n = _upsert(conexao, "silver.dim_municipio", ["cod_municipio", "nome", "cod_uf"],
                    ["cod_municipio"], linhas, tem_dt_atualizacao=False)
        log.info("dim_municipio: %s linhas", n)


# ------------------------------------------------- IBGE Agregados (4.3) --

def carregar_agregados(conexao: Connection, id_execucao: uuid.UUID | None) -> None:
    """Achata as tabelas do IBGE e grava nos fatos municipal (N6) ou macro mensal (N1)."""
    mapa = _mapa_indicadores(conexao)
    for tabela in config.AGREGADOS_IBGE:
        municipais, mensais = [], []
        lotes = _lotes_vigentes(conexao, f"ibge_agregado_{tabela}", id_execucao)
        for lote in lotes:
            for linha in achatar_agregado(lote.resposta):
                cod_indicador = _identificar_indicador(mapa, tabela, linha)
                valor = converter_valor(linha["valor_bruto"])
                if cod_indicador == "pib" and valor is not None:
                    valor = valor * MIL                     # mil reais -> reais
                if linha["nivel"] == "N6":
                    municipais.append((linha["cod_localidade"], cod_indicador, int(linha["periodo"]),
                                       valor, lote.id_resposta))
                elif linha["nivel"] == "N1":
                    mensais.append((converter_periodo_mensal(linha["periodo"]), cod_indicador,
                                    valor, lote.id_resposta))
                else:
                    raise ValueError(f"Nível territorial inesperado: {linha['nivel']}")

        n1 = _upsert(conexao, "silver.fato_indicador_municipal",
                     ["cod_municipio", "cod_indicador", "ano", "valor", "id_resposta"],
                     ["cod_municipio", "cod_indicador", "ano"], municipais)
        n2 = _upsert(conexao, "silver.fato_macro_mensal",
                     ["data", "cod_indicador", "valor", "id_resposta"],
                     ["data", "cod_indicador"], mensais)
        log.info("Tabela %s: %s lotes -> %s linhas municipais, %s linhas mensais", tabela, len(lotes), n1, n2)


# ---------------------------------------------------------------- BCB (4.5) --

CODIGO_BCB = {432: "selic_meta", 10813: "cambio_dolar_compra"}


def carregar_bcb(conexao: Connection, id_execucao: uuid.UUID | None) -> None:
    """Grava exatamente os dias publicados pela fonte (sem forward fill)."""
    for serie, cod_indicador in CODIGO_BCB.items():
        linhas = []
        lotes = _lotes_vigentes(conexao, f"bcb_sgs_{serie}", id_execucao)
        for lote in lotes:   # ordenados por data de ingestão: a versão mais nova prevalece
            for item in lote.resposta:
                linhas.append((converter_data_bcb(item["data"]), cod_indicador,
                               converter_valor(item["valor"]), lote.id_resposta))
        n = _upsert(conexao, "silver.fato_macro_diario", ["data", "cod_indicador", "valor", "id_resposta"],
                    ["data", "cod_indicador"], linhas)
        log.info("BCB %s: %s lotes -> %s dias", serie, len(lotes), n)


# ------------------------------------------------------------ Orquestração --

def carregar_silver(id_execucao: uuid.UUID, modo: str) -> None:
    """Executa a carga da silver em UMA transação: ou tudo entra, ou nada entra."""
    filtro = None if modo == "completo" else id_execucao
    with obter_engine().begin() as conexao:
        conexao.execute(text("SELECT silver.fn_atualizar_calendario()"))
        carregar_localidades(conexao, filtro)
        carregar_agregados(conexao, filtro)
        carregar_bcb(conexao, filtro)
