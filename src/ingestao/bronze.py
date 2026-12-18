"""Gravação na bronze (spec.md, Seção 3.1).

Regras:
- grava a resposta EXATAMENTE como veio (jsonb), sem nenhuma transformação;
- append-only: só INSERT;
- sem cópias repetidas: se o hash for igual ao da versão mais recente do mesmo lote, não grava.
  Lote = recurso + parametros.
"""

import hashlib
import json
from datetime import date

from sqlalchemy import text

from src.controle import Execucao
from src.db import obter_engine


def calcular_hash(conteudo: object) -> str:
    """SHA-256 do JSON em forma canônica (chaves ordenadas), para comparar versões."""
    canonico = json.dumps(conteudo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def gravar_resposta(
    execucao: Execucao, fonte: str, recurso: str, parametros: dict,
    url: str, status_http: int, conteudo: object,
) -> bool:
    """Grava a resposta na bronze. Retorna True se gravou, False se era idêntica à anterior."""
    hash_resposta = calcular_hash(conteudo)
    parametros_json = json.dumps(parametros, sort_keys=True)

    with obter_engine().begin() as conexao:
        hash_anterior = conexao.execute(
            text("""
                SELECT hash_resposta
                FROM bronze.resposta_api
                WHERE recurso = :recurso AND parametros = CAST(:parametros AS jsonb)
                ORDER BY dt_ingestao DESC
                LIMIT 1
            """),
            {"recurso": recurso, "parametros": parametros_json},
        ).scalar()

        if hash_anterior == hash_resposta:
            execucao.qtd_sem_mudanca += 1
            return False

        conexao.execute(
            text("""
                INSERT INTO bronze.resposta_api
                    (id_execucao, fonte, recurso, parametros, url, status_http, resposta, hash_resposta)
                VALUES (:id_execucao, :fonte, :recurso, CAST(:parametros AS jsonb), :url,
                        :status_http, CAST(:resposta AS jsonb), :hash_resposta)
            """),
            {
                "id_execucao": execucao.id_execucao, "fonte": fonte, "recurso": recurso,
                "parametros": parametros_json, "url": url, "status_http": status_http,
                "resposta": json.dumps(conteudo, ensure_ascii=False), "hash_resposta": hash_resposta,
            },
        )
    execucao.qtd_gravadas += 1
    return True


def ultima_ingestao_do_lote(recurso: str, parametros: dict) -> date | None:
    """Data da versão mais recente de um lote na bronze (None se nunca foi ingerido)."""
    with obter_engine().connect() as conexao:
        return conexao.execute(
            text("""
                SELECT max(dt_ingestao)::date
                FROM bronze.resposta_api
                WHERE recurso = :recurso AND parametros = CAST(:parametros AS jsonb)
            """),
            {"recurso": recurso, "parametros": json.dumps(parametros, sort_keys=True)},
        ).scalar()
