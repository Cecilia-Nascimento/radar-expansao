"""Radar de Expansão · FarmaBem Popular - dashboard Streamlit (spec.md, Seção 1 e Etapa 7).

Lê APENAS a camada gold, com o usuário somente leitura `radar_app` (spec.md, Seção 6).
Credenciais: Secrets do Streamlit (nuvem) ou .streamlit/secrets.toml (local), nunca no código.

    streamlit run src/app/app.py
"""

import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

st.set_page_config(page_title="Radar de Expansão · FarmaBem Popular", page_icon="💊", layout="wide")

# Paleta categórica validada para daltonismo (slots 1-4, modo escuro, ordem fixa - nunca reciclada)
COR_SERIE = ["#338ced", "#e76624", "#00a888", "#d28e05"]
COR_SUPERFICIE = "#0e1117"   # fundo do tema escuro: separa segmentos empilhados (gap de 2 px)
CRITERIOS = ["População", "% 60+", "Crescimento", "PIB per capita"]

ROTULO_SINAL = {"favoravel": "🟢 Favorável", "neutro": "🟡 Neutro", "cautela": "🔴 Cautela",
                "sem dados suficientes": "⚪ Sem dados suficientes"}


# ----------------------------------------------------------------- Conexão --

def _tem_secrets() -> bool:
    """Existe um secrets.toml? (local: na pasta do projeto ou no perfil do usuário)"""
    return any(p.exists() for p in (Path.cwd() / ".streamlit" / "secrets.toml",
                                     Path.home() / ".streamlit" / "secrets.toml"))


def _credencial(nome: str, padrao: str | None = None) -> str:
    """Variável de ambiente primeiro; depois os Secrets do Streamlit.

    No Streamlit Cloud, os secrets de nível raiz também viram variáveis de ambiente.
    Só consultamos st.secrets se a variável não existir: acessar st.secrets sem um
    secrets.toml faz o Streamlit exibir avisos na tela.
    """
    valor = os.getenv(nome)
    if valor is None and _tem_secrets():
        try:
            valor = st.secrets.get(nome)
        except Exception:  # nenhum secrets.toml disponível
            valor = None
    if valor is None:
        valor = padrao
    if valor is None:
        st.error(f"Credencial '{nome}' não configurada (Secrets do app ou variável de ambiente).")
        st.stop()
    return str(valor)


@st.cache_resource
def obter_engine():
    url = URL.create(
        "postgresql+psycopg2",
        username=_credencial("DB_USER"), password=_credencial("DB_PASSWORD"),
        host=_credencial("DB_HOST"), port=int(_credencial("DB_PORT", "5432")),
        database=_credencial("DB_NAME", "postgres"),
        query={"sslmode": _credencial("DB_SSLMODE", "require")},
    )
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=3600)
def ler(sql: str) -> pd.DataFrame:
    """Consulta a gold (cache de 1 hora: os dados mudam no máximo uma vez por semana)."""
    with obter_engine().connect() as conexao:
        return pd.read_sql(sql, conexao)


# --------------------------------------------------------------- Formatação --

def numero(valor, casas: int = 0) -> str:
    """Formato brasileiro: 1.234.567,89"""
    if valor is None or pd.isna(valor):
        return "—"
    texto = f"{float(valor):,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def moeda(valor) -> str:
    return "—" if valor is None or pd.isna(valor) else f"R$ {numero(valor, 0)}"


# ------------------------------------------------------------------- Dados --

ranking = ler("SELECT * FROM gold.ranking_expansao ORDER BY posicao_brasil")
indicadores = ler("SELECT * FROM gold.indicadores_municipio")
macro = ler("SELECT * FROM gold.contexto_macro ORDER BY mes")
parametros = ler("SELECT * FROM gold.parametro").set_index("chave")

if ranking.empty or macro.empty:
    st.warning("A camada gold ainda não foi carregada. Execute o pipeline: python -m src.pipeline")
    st.stop()

pesos = {
    "populacao": float(parametros.loc["peso_populacao", "valor"]),
    "pct_60_mais": float(parametros.loc["peso_pct_60_mais", "valor"]),
    "crescimento": float(parametros.loc["peso_crescimento", "valor"]),
    "pib_per_capita": float(parametros.loc["peso_pib_per_capita", "valor"]),
}
pop_min = parametros.loc["pop_minima", "valor"]
pop_max = parametros.loc["pop_maxima", "valor"]
ano_pop = int(indicadores["ano_populacao"].max())
ano_pib = int(indicadores["ano_pib"].max())
atualizado = pd.to_datetime(ranking["dt_calculo"].max()).tz_convert("America/Sao_Paulo")

# ----------------------------------------------------------------- Filtros --

st.sidebar.header("Filtros")
regioes = sorted(ranking["nome_regiao"].unique())
regioes_sel = st.sidebar.multiselect("Região", regioes, placeholder="Todas")
ufs_disponiveis = sorted(ranking.loc[ranking["nome_regiao"].isin(regioes_sel or regioes), "sigla_uf"].unique())
ufs_sel = st.sidebar.multiselect("UF", ufs_disponiveis, placeholder="Todas")

filtrado = ranking[ranking["nome_regiao"].isin(regioes_sel or regioes)
                   & ranking["sigla_uf"].isin(ufs_sel or ufs_disponiveis)]
st.sidebar.caption("As notas são sempre relativas a **todos os elegíveis do Brasil**: "
                   "os filtros não mudam a nota de nenhum município.")
st.sidebar.divider()
st.sidebar.caption(f"Dados atualizados em {atualizado:%d/%m/%Y %H:%M}")

# ----------------------------------------------------------------- Cabeçalho --

st.title("💊 Radar de Expansão · FarmaBem Popular")
st.caption(f"Onde abrir as próximas unidades: municípios de {numero(pop_min)} a {numero(pop_max)} "
           f"habitantes, ranqueados com dados oficiais do IBGE e do Banco Central.")

# ------------------------------------------------------- Recomendação (30 s) --

st.subheader("📍 As 5 cidades recomendadas")
if filtrado.empty:
    st.info("Nenhum município elegível com os filtros selecionados.")
else:
    top5 = filtrado.head(5)
    colunas = st.columns(len(top5))
    for coluna, (_, cidade) in zip(colunas, top5.iterrows()):
        with coluna:
            st.metric(f"{int(cidade['posicao_brasil'])}º · {cidade['nome_municipio']} ({cidade['sigla_uf']})",
                      f"{numero(cidade['nota_final'], 1)} pts")
            st.caption(f"{numero(cidade['populacao'])} hab. · {numero(cidade['pct_60_mais'], 1)}% com 60+ · "
                       f"crescimento {numero(cidade['crescimento_pct'], 1)}%")

ultimo = macro.dropna(subset=["sinal_selic", "sinal_ipca", "sinal_cambio"]).iloc[-1]
st.subheader("⏱️ O momento favorece expandir agora?")
classificacao = ROTULO_SINAL[ultimo["classificacao_geral"]]
st.markdown(f"**{classificacao}** em {pd.to_datetime(ultimo['mes']):%m/%Y} — {ultimo['justificativa']}")
st.caption(f"Remédios: IPCA farmacêutico de {numero(ultimo['ipca_farma_12m'], 2)}% em 12 meses, "
           f"{ultimo['leitura_farma']} ({numero(ultimo['ipca_geral_12m'], 2)}%).")

st.divider()

aba_ranking, aba_municipio, aba_macro, aba_metodo = st.tabs(
    ["🏆 Ranking", "🔎 Município", "📈 Momento econômico", "🧮 Como calculamos"])

# ------------------------------------------------------------------ Ranking --

with aba_ranking:
    st.markdown(f"**{len(filtrado)} municípios** no recorte selecionado.")
    quantidade = st.slider("Quantos municípios exibir no gráfico", 5, 30, 15)

    contribuicoes = filtrado.head(quantidade).assign(
        **{
            "População": lambda d: d["nota_populacao"] * pesos["populacao"],
            "% 60+": lambda d: d["nota_pct_60_mais"] * pesos["pct_60_mais"],
            "Crescimento": lambda d: d["nota_crescimento"] * pesos["crescimento"],
            "PIB per capita": lambda d: d["nota_pib_per_capita"] * pesos["pib_per_capita"],
            "Município": lambda d: d["posicao_brasil"].astype(str) + "º " + d["nome_municipio"] + " (" + d["sigla_uf"] + ")",
        }
    ).melt(id_vars=["Município", "posicao_brasil"],
           value_vars=["População", "% 60+", "Crescimento", "PIB per capita"],
           var_name="Critério", value_name="Pontos")
    contribuicoes["ordem_criterio"] = contribuicoes["Critério"].map({c: i for i, c in enumerate(CRITERIOS)})

    grafico = alt.Chart(contribuicoes).mark_bar(stroke=COR_SUPERFICIE, strokeWidth=2).encode(
        x=alt.X("sum(Pontos):Q", title="Nota final (pontos de cada critério)",
                axis=alt.Axis(grid=True, gridOpacity=0.15)),
        y=alt.Y("Município:N", sort=alt.SortField("posicao_brasil"), title=None,
                axis=alt.Axis(labelLimit=260, labelOverlap=False)),
        color=alt.Color("Critério:N", sort=CRITERIOS,
                        scale=alt.Scale(domain=CRITERIOS, range=COR_SERIE),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("ordem_criterio:Q"),
        tooltip=["Município", "Critério", alt.Tooltip("Pontos:Q", format=".1f")],
    ).properties(height=max(300, quantidade * 32))
    st.altair_chart(grafico, use_container_width=True)
    st.caption("Cada barra mostra **por que** o município está nessa posição: "
               "quanto cada critério contribuiu para a nota final.")

    tabela = filtrado[["posicao_brasil", "posicao_regiao", "posicao_uf", "nome_municipio", "sigla_uf",
                       "nome_regiao", "populacao", "pct_60_mais", "crescimento_pct", "pib_per_capita",
                       "nota_final"]]
    st.dataframe(
        tabela, hide_index=True, use_container_width=True,
        column_config={
            "posicao_brasil": st.column_config.NumberColumn("Pos. Brasil", format="%dº"),
            "posicao_regiao": st.column_config.NumberColumn("Pos. região", format="%dº"),
            "posicao_uf": st.column_config.NumberColumn("Pos. UF", format="%dº"),
            "nome_municipio": "Município", "sigla_uf": "UF", "nome_regiao": "Região",
            "populacao": st.column_config.NumberColumn(f"População ({ano_pop})", format="%d"),
            "pct_60_mais": st.column_config.NumberColumn("% 60+ (2022)", format="%.1f%%"),
            "crescimento_pct": st.column_config.NumberColumn(f"Crescimento 2022–{ano_pop}", format="%.1f%%"),
            "pib_per_capita": st.column_config.NumberColumn(f"PIB per capita ({ano_pib})", format="R$ %d"),
            "nota_final": st.column_config.ProgressColumn("Nota final", min_value=0, max_value=100, format="%.1f"),
        },
    )

# ---------------------------------------------------------------- Município --

with aba_municipio:
    base = indicadores[indicadores["sigla_uf"].isin(ufs_sel or indicadores["sigla_uf"].unique())]
    base = base.assign(rotulo=base["nome_municipio"] + " (" + base["sigla_uf"] + ")").sort_values("rotulo")
    escolhido = st.selectbox("Município", base["rotulo"], index=None, placeholder="Digite para buscar…")
    if escolhido:
        m = base[base["rotulo"] == escolhido].iloc[0]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(f"População ({numero(m['ano_populacao'])})".replace(".", ""), numero(m["populacao"]))
        c2.metric(f"Crescimento desde 2022", f"{numero(m['crescimento_pct'], 1)}%")
        c3.metric("População com 60+ (Censo 2022)", f"{numero(m['pct_60_mais'], 1)}%")
        c4.metric(f"PIB per capita ({'' if pd.isna(m['ano_pib']) else int(m['ano_pib'])})", moeda(m["pib_per_capita"]))
        no_ranking = ranking[ranking["cod_municipio"] == m["cod_municipio"]]
        if not no_ranking.empty:
            r = no_ranking.iloc[0]
            st.success(f"**{int(r['posicao_brasil'])}º no Brasil** · {int(r['posicao_regiao'])}º na região · "
                       f"{int(r['posicao_uf'])}º na UF · nota final {numero(r['nota_final'], 1)}")
        elif not m["fl_elegivel"]:
            st.info(f"Fora do perfil de expansão: o filtro considera municípios de "
                    f"{numero(pop_min)} a {numero(pop_max)} habitantes.")
        else:
            st.warning("Elegível, mas sem todos os dados necessários para entrar no ranking.")

    incompletos = indicadores[indicadores["fl_elegivel"] & ~indicadores["fl_dados_completos"]]
    with st.expander(f"Municípios elegíveis sem dados completos ({len(incompletos)})"):
        st.caption("Ficam fora do ranking, mas não são descartados em silêncio.")
        st.dataframe(incompletos[["nome_municipio", "sigla_uf", "populacao"]], hide_index=True)

# ------------------------------------------------------- Momento econômico --

with aba_macro:
    periodo = macro[pd.to_datetime(macro["mes"]) >= pd.Timestamp("2021-01-01")].copy()
    periodo["mes"] = pd.to_datetime(periodo["mes"])

    def linhas(colunas: dict, titulo: str, eixo: str):
        dados = periodo.melt(id_vars="mes", value_vars=list(colunas), var_name="serie", value_name="valor")
        dados["serie"] = dados["serie"].map(colunas)
        nomes = list(colunas.values())
        return alt.Chart(dados).mark_line(strokeWidth=2).encode(
            x=alt.X("mes:T", title=None, axis=alt.Axis(format="%m/%Y", grid=False)),
            y=alt.Y("valor:Q", title=eixo, scale=alt.Scale(zero=False), axis=alt.Axis(gridOpacity=0.15)),
            color=alt.Color("serie:N", title=None, sort=nomes,
                            scale=alt.Scale(domain=nomes, range=COR_SERIE[:len(nomes)]),
                            legend=alt.Legend(orient="top") if len(nomes) > 1 else None),
            tooltip=[alt.Tooltip("mes:T", format="%m/%Y"), "serie", alt.Tooltip("valor:Q", format=".2f")],
        ).properties(title=titulo, height=260)

    col1, col2 = st.columns(2)
    col1.altair_chart(linhas({"selic_fim_mes": "Selic meta"}, "Juros: Selic meta (fim do mês)", "% a.a."),
                      use_container_width=True)
    col2.altair_chart(linhas({"cambio_medio": "Dólar (média do mês)"}, "Câmbio: dólar comercial", "R$"),
                      use_container_width=True)
    st.altair_chart(linhas({"ipca_geral_12m": "IPCA geral", "ipca_farma_12m": "Produtos farmacêuticos"},
                           "Inflação acumulada em 12 meses: geral × produtos farmacêuticos", "%"),
                    use_container_width=True)

    st.markdown("**Leitura mês a mês**")
    leitura = macro.tail(12).iloc[::-1].copy()
    leitura["mes"] = pd.to_datetime(leitura["mes"]).dt.strftime("%m/%Y")
    for coluna in ["sinal_selic", "sinal_ipca", "sinal_cambio", "classificacao_geral"]:
        leitura[coluna] = leitura[coluna].map(ROTULO_SINAL)
    st.dataframe(leitura[["mes", "sinal_selic", "sinal_ipca", "sinal_cambio", "classificacao_geral", "justificativa"]],
                 hide_index=True, use_container_width=True,
                 column_config={"mes": "Mês", "sinal_selic": "Selic", "sinal_ipca": "IPCA", "sinal_cambio": "Câmbio",
                                "classificacao_geral": "Classificação", "justificativa": "Justificativa"})

# ------------------------------------------------------------ Como calculamos --

with aba_metodo:
    st.markdown(f"""
#### 1. Filtro: quem pode entrar
Só municípios com **{numero(pop_min)} a {numero(pop_max)} habitantes** (estimativa IBGE {ano_pop}),
o perfil em que a FarmaBem já opera com sucesso.

#### 2. Quatro critérios, cada um vira uma nota de 0 a 100
A nota é o **percentil**: nota 80 significa "melhor que 80% dos municípios elegíveis do Brasil".
O percentil é usado no lugar de uma régua de mínimo e máximo porque não é distorcido por valores extremos.
""")
    explicacao = parametros[parametros["categoria"] == "peso"][["valor", "descricao"]].reset_index()
    explicacao["valor"] = (explicacao["valor"].astype(float) * 100).round(0).astype(int).astype(str) + "%"
    explicacao["chave"] = explicacao["chave"].map({
        "peso_populacao": f"População ({ano_pop})", "peso_pct_60_mais": "% da população com 60+ (Censo 2022)",
        "peso_crescimento": f"Crescimento populacional 2022–{ano_pop}", "peso_pib_per_capita": f"PIB per capita ({ano_pib})"})
    st.dataframe(explicacao, hide_index=True, use_container_width=True,
                 column_config={"chave": "Critério", "valor": "Peso", "descricao": "Por quê"})
    st.markdown(f"""
#### 3. Nota final
Soma das quatro notas multiplicadas pelos pesos. Em caso de empate, fica à frente o município mais populoso.

#### 4. Cuidados na leitura
- Os indicadores têm **anos de referência diferentes**: população {ano_pop}, PIB {ano_pib}, faixa etária do Censo 2022.
- O **PIB per capita mede produção, não renda das famílias**. Municípios com royalties de petróleo ou grandes
  indústrias (ex.: Maricá/RJ) aparecem com valores muito altos — por isso o critério tem peso baixo.
- O ranking indica **onde aprofundar a análise**. A decisão final depende de visita de campo e estudo de ponto comercial.
- O momento econômico (Selic, câmbio e IPCA) **não entra na nota**: é igual para todos os municípios e
  responde a outra pergunta — *quando* expandir.

#### Fontes
IBGE (Localidades; tabelas 6579, 5938, 9514 e 7060) e Banco Central (SGS 432 e 10813).
""")
