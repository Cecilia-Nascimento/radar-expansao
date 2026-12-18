"""Silver -> Gold (spec.md, Seções 3.3 e 4.6).

Executa os scripts de sql/gold/ em ordem, TODOS numa única transação:
o Streamlit vê a versão anterior inteira ou a nova inteira, nunca uma tabela vazia.
"""

import logging
from pathlib import Path

from sqlalchemy import text

from src.controle import Execucao
from src.db import obter_engine
from src.transformacao.qualidade import FalhaQualidade

log = logging.getLogger(__name__)

PASTA_SQL_GOLD = Path(__file__).resolve().parents[2] / "sql" / "gold"


def validar_pesos(conexao) -> None:
    """Crítico: a soma dos pesos precisa ser exatamente 1 (spec.md, 3.3)."""
    soma = conexao.execute(text("SELECT sum(valor) FROM gold.parametro WHERE categoria = 'peso'")).scalar()
    if soma is None or abs(soma - 1) > 0.0001:
        raise FalhaQualidade(f"Soma dos pesos em gold.parametro = {soma} (deveria ser 1). Ranking não publicado.")


def gerar_gold(execucao: Execucao) -> None:
    with obter_engine().begin() as conexao:
        validar_pesos(conexao)
        for arquivo in sorted(PASTA_SQL_GOLD.glob("*.sql")):
            # cursor direto: o arquivo tem vários comandos e usa '%' em textos
            conexao.connection.cursor().execute(arquivo.read_text(encoding="utf-8"))
            log.info("Gold: %s executado", arquivo.name)

        # Testes de qualidade da gold, ANTES do commit: se falhar, nada é publicado
        fora_da_faixa = conexao.execute(text(
            "SELECT count(*) FROM gold.indicadores_municipio WHERE pct_60_mais NOT BETWEEN 0 AND 100"
        )).scalar()
        if fora_da_faixa:
            raise FalhaQualidade(f"{fora_da_faixa} municípios com pct_60_mais fora de 0-100")

        resumo = conexao.execute(text("""
            SELECT count(*) FILTER (WHERE fl_elegivel)                              AS elegiveis,
                   count(*) FILTER (WHERE fl_elegivel AND NOT fl_dados_completos)   AS incompletos,
                   (SELECT count(*) FROM gold.ranking_expansao)                     AS ranqueados,
                   (SELECT count(*) FROM gold.contexto_macro)                       AS meses
            FROM gold.indicadores_municipio
        """)).one()
        log.info("Gold: %s elegíveis, %s no ranking, %s meses de contexto macro",
                 resumo.elegiveis, resumo.ranqueados, resumo.meses)
        if resumo.incompletos:
            alerta = f"Alerta: {resumo.incompletos} municípios elegíveis sem dados completos (fora do ranking)"
            execucao.alertas.append(alerta)
            log.warning(alerta)
