"""Registro de execuções e falhas do pipeline (spec.md, Seção 3.1 - schema controle)."""

import json
import uuid
from dataclasses import dataclass, field

from sqlalchemy import text

from src.db import obter_engine


@dataclass
class Execucao:
    """Contexto de uma execução: identificador e contadores que vão para controle.execucao."""

    id_execucao: uuid.UUID
    qtd_chamadas: int = 0
    qtd_gravadas: int = 0
    qtd_sem_mudanca: int = 0
    qtd_falhas: int = 0
    alertas: list[str] = field(default_factory=list)


def iniciar_execucao(origem: str) -> Execucao:
    """Cria a linha da execução com status 'em_andamento'."""
    with obter_engine().begin() as conexao:
        id_execucao = conexao.execute(
            text("INSERT INTO controle.execucao (origem) VALUES (:origem) RETURNING id_execucao"),
            {"origem": origem},
        ).scalar_one()
    return Execucao(id_execucao=id_execucao)


def registrar_falha(
    execucao: Execucao, fonte: str, recurso: str, url: str,
    tentativa: int, status_http: int | None, erro: str,
) -> None:
    """Registra uma tentativa de chamada que falhou. Falhas NÃO vão para a bronze."""
    with obter_engine().begin() as conexao:
        conexao.execute(
            text("""
                INSERT INTO controle.falha_chamada
                    (id_execucao, fonte, recurso, url, tentativa, status_http, erro)
                VALUES (:id_execucao, :fonte, :recurso, :url, :tentativa, :status_http, :erro)
            """),
            {
                "id_execucao": execucao.id_execucao, "fonte": fonte, "recurso": recurso,
                "url": url, "tentativa": tentativa, "status_http": status_http,
                "erro": erro[:2000],
            },
        )


def finalizar_execucao(execucao: Execucao, status: str, mensagem: str | None = None) -> None:
    """Grava status final, contadores e mensagem (inclui os alertas acumulados)."""
    partes = [m for m in [mensagem, *execucao.alertas] if m]
    with obter_engine().begin() as conexao:
        conexao.execute(
            text("""
                UPDATE controle.execucao
                SET dt_fim = now(), status = :status,
                    qtd_chamadas = :qtd_chamadas, qtd_gravadas = :qtd_gravadas,
                    qtd_sem_mudanca = :qtd_sem_mudanca, qtd_falhas = :qtd_falhas,
                    mensagem = :mensagem
                WHERE id_execucao = :id_execucao
            """),
            {
                "status": status, "qtd_chamadas": execucao.qtd_chamadas,
                "qtd_gravadas": execucao.qtd_gravadas, "qtd_sem_mudanca": execucao.qtd_sem_mudanca,
                "qtd_falhas": execucao.qtd_falhas,
                "mensagem": " | ".join(partes)[:4000] if partes else None,
                "id_execucao": execucao.id_execucao,
            },
        )
