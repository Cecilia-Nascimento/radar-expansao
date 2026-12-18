"""Achatamento genérico do IBGE Agregados (spec.md, Seção 4.3).

Todas as tabelas dos Agregados (6579, 5938, 9514, 7060) têm a mesma estrutura:

    variáveis[]                          -> id da variável
      └─ resultados[]                    -> um bloco por combinação de categorias
           ├─ classificacoes[]           -> {id_classificacao: {id_categoria: nome}}
           └─ series[]                   -> um bloco por localidade
                ├─ localidade.id         -> código da localidade
                └─ serie{periodo: valor} -> uma linha por par período/valor

ATENÇÃO: percorre TODOS os itens de resultados[], nunca só o primeiro
(na 9514 há um bloco por faixa etária; na 7060, um por categoria do IPCA).
"""

from collections.abc import Iterator


def achatar_agregado(resposta: list) -> Iterator[dict]:
    """Gera uma linha por variável x categorias x localidade x período."""
    for variavel in resposta:
        for resultado in variavel["resultados"]:
            # {"287": "93095", "2": "6794", ...} -> classificação: categoria
            categorias = {
                str(classificacao["id"]): str(next(iter(classificacao["categoria"])))
                for classificacao in resultado.get("classificacoes", [])
            }
            for serie in resultado["series"]:
                localidade = serie["localidade"]
                for periodo, valor in serie["serie"].items():
                    yield {
                        "variavel": str(variavel["id"]),
                        "categorias": categorias,
                        "cod_localidade": int(localidade["id"]),   # texto na API -> inteiro
                        "nivel": localidade["nivel"]["id"],
                        "periodo": periodo,                         # o ano/mês é a CHAVE do objeto
                        "valor_bruto": valor,
                    }
