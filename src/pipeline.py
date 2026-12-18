"""Ponto de entrada do pipeline (spec.md, Seção 5.4).

    python -m src.pipeline [--origem manual|n8n] [--fontes ibge,bcb] [--modo incremental|completo]

Código de saída: 0 = sucesso ou sucesso parcial · 1 = falha.
"""

import argparse
import logging
import sys

from src.controle import finalizar_execucao, iniciar_execucao
from src.ingestao.bcb import ingerir_bcb
from src.ingestao.ibge import ingerir_ibge
from src.transformacao.gold import gerar_gold
from src.transformacao.qualidade import testar_silver
from src.transformacao.silver import carregar_silver

log = logging.getLogger("pipeline")


def main() -> int:
    parser = argparse.ArgumentParser(description="Pipeline do Radar de Expansão")
    parser.add_argument("--origem", choices=["manual", "n8n"], default="manual")
    parser.add_argument("--fontes", default="ibge,bcb", help="Fontes separadas por vírgula: ibge,bcb")
    parser.add_argument("--modo", choices=["incremental", "completo"], default="incremental")
    args = parser.parse_args()
    fontes = {f.strip().lower() for f in args.fontes.split(",") if f.strip()}

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    execucao = iniciar_execucao(args.origem)
    log.info("Execução %s iniciada (origem=%s, fontes=%s, modo=%s)",
             execucao.id_execucao, args.origem, ",".join(sorted(fontes)), args.modo)
    try:
        # ---------------------------------------------------------- Bronze --
        if "ibge" in fontes:
            ingerir_ibge(execucao)
        if "bcb" in fontes:
            ingerir_bcb(execucao)

        # ---------------------------------------------------------- Silver --
        log.info("Silver: carga (modo %s)", args.modo)
        carregar_silver(execucao.id_execucao, args.modo)
        testar_silver(execucao)

        # ------------------------------------------------------------ Gold --
        gerar_gold(execucao)

    except Exception as erro:  # falha que impede concluir o pipeline
        log.exception("Execução interrompida")
        finalizar_execucao(execucao, "falha", f"{type(erro).__name__}: {erro}")
        return 1

    status = "parcial" if execucao.qtd_falhas else "sucesso"
    finalizar_execucao(execucao, status)
    log.info("Execução finalizada: %s | chamadas=%s gravadas=%s sem_mudança=%s falhas=%s",
             status, execucao.qtd_chamadas, execucao.qtd_gravadas,
             execucao.qtd_sem_mudanca, execucao.qtd_falhas)
    return 0


if __name__ == "__main__":
    sys.exit(main())
