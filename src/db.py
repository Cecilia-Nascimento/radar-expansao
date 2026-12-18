"""Conexão com o banco (spec.md, Seção 6).

As credenciais vêm do arquivo .env (nunca do código). A URL é montada com
URL.create(), que faz o encoding de caracteres especiais da senha.

Teste da conexão:
    python -m src.db
"""

import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

load_dotenv()


def _obter_variavel(nome: str) -> str:
    """Lê uma variável obrigatória do ambiente, com mensagem clara se faltar."""
    valor = os.getenv(nome)
    if not valor:
        raise RuntimeError(f"Variável de ambiente '{nome}' não definida. Confira o arquivo .env")
    return valor


@lru_cache
def obter_engine() -> Engine:
    """Cria (uma única vez) o engine do SQLAlchemy a partir do .env."""
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=_obter_variavel("DB_USER"),
        password=_obter_variavel("DB_PASSWORD"),
        host=_obter_variavel("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "postgres"),
        query={"sslmode": os.getenv("DB_SSLMODE", "require")},
    )
    # pool_pre_ping: testa a conexão antes de usar (o pooler pode fechar conexões ociosas)
    return create_engine(url, pool_pre_ping=True)


def testar_conexao() -> None:
    """Confere usuário, acesso às tabelas e o bloqueio de UPDATE na bronze."""
    with obter_engine().connect() as conexao:
        usuario = conexao.execute(text("SELECT current_user")).scalar()
        print(f"Conectado como: {usuario}")

        qtd_parametros = conexao.execute(text("SELECT count(*) FROM gold.parametro")).scalar()
        print(f"gold.parametro: {qtd_parametros} linhas (esperado: 10)")

        qtd_indicadores = conexao.execute(text("SELECT count(*) FROM silver.dim_indicador")).scalar()
        print(f"silver.dim_indicador: {qtd_indicadores} linhas (esperado: 18)")

        soma_pesos = conexao.execute(
            text("SELECT sum(valor) FROM gold.parametro WHERE categoria = 'peso'")
        ).scalar()
        print(f"Soma dos pesos: {soma_pesos} (esperado: 1.0000)")

    # A bronze é append-only: o banco deve RECUSAR um UPDATE.
    try:
        with obter_engine().begin() as conexao:
            conexao.execute(text("UPDATE bronze.resposta_api SET url = url WHERE false"))
        print("ATENÇÃO: o UPDATE na bronze foi permitido. Revise o 08_roles.sql.")
    except Exception:
        print("UPDATE na bronze recusado pelo banco (append-only garantido)")


if __name__ == "__main__":
    testar_conexao()
