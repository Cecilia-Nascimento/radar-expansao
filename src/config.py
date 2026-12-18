"""Constantes do projeto (spec.md, Seções 2 e 5).

Tudo que é "regra de acesso às APIs" fica aqui, em um único lugar.
Nenhum outro módulo deve repetir URLs, códigos de tabela ou períodos iniciais.
"""

# ----------------------------------------------------------- Acesso às APIs --

USER_AGENT = "radar-expansao/1.0 (projeto academico)"

IBGE_URL_BASE = "https://servicodados.ibge.gov.br/api"
BCB_URL_BASE = "https://api.bcb.gov.br/dados/serie"

TIMEOUT_SEGUNDOS = 60
TENTATIVAS = 3
ESPERAS_RETRY_SEGUNDOS = (5, 15, 45)  # espera crescente entre tentativas (backoff)

PAUSA_IBGE_SEGUNDOS = 1
PAUSA_BCB_SEGUNDOS = 3

# Limite documentado do SGS para séries diárias: janela máxima por chamada
BCB_JANELA_MAXIMA_ANOS = 10
# Sobreposição na carga incremental do BCB (captura ajustes tardios)
BCB_SOBREPOSICAO_DIAS = 30

# --------------------------------------------------------- IBGE Agregados --
# Cada tabela: variáveis, classificações fixas, nível territorial, período inicial e lote.
# Os períodos iniciais vêm do prd.md (carrega-se só o que as perguntas de negócio usam).

AGREGADOS_IBGE = {
    6579: {
        "descricao": "População residente estimada",
        "variaveis": "9324",
        "classificacao": None,
        "nivel": "N6",           # municípios, um lote por UF
        "periodo_inicial": "2024",
    },
    5938: {
        "descricao": "PIB dos Municípios",
        "variaveis": "37",
        "classificacao": None,
        "nivel": "N6",
        "periodo_inicial": "2022",
    },
    9514: {
        "descricao": "Censo 2022 - população por idade",
        "variaveis": "93",
        # Sexo e Forma de declaração fixados no Total; Idade = Total + faixas de 60 anos ou mais (nível 1)
        "classificacao": "2[6794]|286[113635]|287[100362,93095,93096,93097,93098,49108,49109,60040,60041,6653]",
        # Classificações fixadas no "Total": a silver valida que vieram assim (spec.md, 4.3)
        "categorias_fixas": {"2": "6794", "286": "113635"},
        "nivel": "N6",
        "periodo_inicial": "2022",
    },
    7060: {
        "descricao": "IPCA - índice geral e produtos farmacêuticos",
        "variaveis": "63|2265",
        "classificacao": "315[7169,7662]",
        "nivel": "N1",           # Brasil, 12 meses por chamada
        "periodo_inicial": "202001",
    },
}

# ------------------------------------------------------------------ BCB SGS --

SERIES_BCB = {
    432: {"descricao": "Meta Selic", "data_inicial": "2020-01-01"},
    10813: {"descricao": "Dólar comercial - compra", "data_inicial": "2020-01-01"},
}
