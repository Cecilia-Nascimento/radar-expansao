# Spec: Radar de Expansão · FarmaBem Popular

> **Especificação técnica**: como o sistema é construído.
> O *quê* e o *porquê* de negócio estão no [`prd.md`](prd.md).
> As evidências que embasam as decisões estão em [`docs/exploracao-apis.md`](docs/exploracao-apis.md).

| Campo | Valor |
|---|---|
| Versão | 1.0 (em construção) |
| Última atualização | 2026-12-13 |

---

## 1. Visão geral da arquitetura

O Radar de Expansão é um **Lakehouse em três camadas** (arquitetura medalhão) sobre PostgreSQL. Ele é alimentado por duas APIs públicas e consumido por um dashboard Streamlit.

### 1.1 Diagrama

```mermaid
flowchart LR
    subgraph FONTES["Fontes públicas"]
        IBGE_LOC["IBGE Localidades<br/>regiões · UFs · municípios"]
        IBGE_AGR["IBGE Agregados<br/>6579 · 5938 · 9514 · 7060"]
        BCB["BCB SGS<br/>432 Selic · 10813 câmbio"]
    end

    subgraph ORQ["Orquestração"]
        N8N["n8n<br/>agendamento semanal"]
        PY["python -m src.pipeline"]
    end

    subgraph LAKE["Lakehouse · PostgreSQL (Supabase)"]
        BRONZE[("bronze<br/>JSON bruto em jsonb<br/>append-only")]
        SILVER[("silver<br/>modelo estrela<br/>tipado e limpo")]
        GOLD[("gold<br/>tabelas de negócio")]
    end

    APP["Streamlit<br/>Radar de Expansão"]

    N8N -.->|consulta último período| BRONZE
    N8N -->|dispara| PY
    IBGE_LOC & IBGE_AGR & BCB -->|requests| PY
    PY -->|ingestão| BRONZE
    BRONZE -->|Python · pandas| SILVER
    SILVER -->|SQL| GOLD
    GOLD -->|somente leitura| APP
```

### 1.2 Responsabilidade de cada camada

| Camada | Responsabilidade | Tecnologia | Estratégia de escrita |
|---|---|---|---|
| **Bronze** | Guardar a resposta da API **exatamente como veio**, com os metadados da chamada | Python (`requests`) | **Append-only**: nunca atualiza nem apaga |
| **Silver** | Achatar o JSON, tipar, limpar e modelar em **estrela** | Python (`pandas`) | **Upsert** pela chave natural (`INSERT ... ON CONFLICT`) |
| **Gold** | Responder às perguntas do `prd.md` | SQL (scripts em `sql/gold/`) | **Recarga completa** (`TRUNCATE` + `INSERT`) |

**Divisão Python × SQL:** o Python transforma a **estrutura** (JSON aninhado → tabela). O SQL transforma o **conteúdo** (tabelas → resposta de negócio). As regras do ranking ficam em SQL versionado, legível para qualquer avaliador.

### 1.3 Princípios de arquitetura

1. **Rastreabilidade:** todo valor da gold pode ser seguido até o registro da bronze que o originou.
2. **Bronze imutável:** a bronze é o histórico do que cada fonte publicou e quando. Se algo der errado nas camadas de cima, reprocessa-se a partir dela, sem chamar as APIs de novo.
3. **Regras, não valores fixos:** anos, períodos e totais são descobertos nos metadados das APIs, nunca escritos no código.
4. **Falha isolada:** a falha de uma fonte não interrompe as demais. Falhas vão para o log de execução, não para a bronze.
5. **Menor privilégio:** cada componente acessa só o que precisa (seção de segurança).

### 1.4 Stack

| Componente | Tecnologia | Uso |
|---|---|---|
| Linguagem | Python 3.11 | Ingestão e transformação |
| Bibliotecas | `requests`, `pandas`, `SQLAlchemy`, `psycopg2-binary`, `python-dotenv` | Chamadas HTTP, transformação, conexão com o banco, variáveis de ambiente |
| Banco | PostgreSQL gerenciado (Supabase, região São Paulo) | Schemas `bronze`, `silver` e `gold` |
| Orquestração | n8n (instalação local via npm) | Agendamento e verificação de dados novos |
| Dashboard | Streamlit (Streamlit Community Cloud) | Visualização pública |
| Versionamento | Git + GitHub | Código, documentação e workflow exportado |

---

## 2. Fontes de dados

### 2.1 Regras gerais de acesso

| Regra | IBGE | BCB |
|---|---|---|
| URL base | `https://servicodados.ibge.gov.br/api` | `https://api.bcb.gov.br/dados/serie` |
| Identificação | Header `User-Agent: radar-expansao/1.0 (projeto acadêmico)` | Idem (obrigatório: há indício de bloqueio por cliente) |
| Pausa entre chamadas | 1 s | 3 s |
| Timeout | 60 s | 60 s |
| Retry | 3 tentativas com espera crescente (5 s, 15 s, 45 s) | Idem |
| Validação | Status HTTP 200 **e** corpo JSON válido | Idem (erros podem vir como página HTML) |

### 2.2 IBGE — Localidades (dimensões)

Carga completa a cada execução (volume pequeno).

```
GET /v1/localidades/regioes
GET /v1/localidades/estados
GET /v1/localidades/municipios
```

| Endpoint | Uso | Observação |
|---|---|---|
| `/regioes` | `dim_regiao` | 5 registros |
| `/estados` | `dim_uf` | 27 registros |
| `/municipios` | `dim_municipio` | ~5.571 registros. A UF é derivada dos 2 primeiros dígitos do código: o caminho por `microrregiao` pode ser `null` (ex.: Boa Esperança do Norte/MT, 5101837) |

### 2.3 IBGE — Agregados (indicadores)

| Tabela | Indicador | Variável | Classificações | Nível | Períodos carregados | Lote |
|---|---|---|---|---|---|---|
| 6579 | População residente estimada | 9324 | — | N6 | ≥ 2024 | 1 UF × 1 ano |
| 5938 | PIB a preços correntes (mil R$) | 37 | — | N6 | ≥ 2022 | 1 UF × 1 ano |
| 9514 | População residente — Censo 2022 | 93 | Sexo, Idade, Forma de declaração | N6 | 2022 | 1 UF |
| 7060 | IPCA — variação mensal e acumulada em 12 meses | 63 e 2265 | Geral/grupo/item | N1 | ≥ 202001 | 1 ano (12 meses) |

**Por que esses períodos:** carrega-se apenas o que as perguntas do `prd.md` usam.

- População **desde 2024**: primeira estimativa pós-Censo 2022. Cobre o crescimento (Censo 2022 → estimativa mais recente) e o denominador do PIB per capita quando o PIB 2024 for publicado.
- PIB **desde 2022**: ano comum com o Censo 2022, usado no PIB per capita.
- IPCA e BCB **desde jan/2020**: início da tabela 7060. Os três indicadores macro cobrem o mesmo período.

**Modelos de chamada** (`{uf}` = código da UF; `{ano}` = período):

```
# População estimada
GET /v3/agregados/6579/periodos/{ano}/variaveis/9324?localidades=N6[N3[{uf}]]

# PIB municipal
GET /v3/agregados/5938/periodos/{ano}/variaveis/37?localidades=N6[N3[{uf}]]

# Censo 2022 por idade (Total + faixas de 60 anos ou mais)
GET /v3/agregados/9514/periodos/2022/variaveis/93?localidades=N6[N3[{uf}]]&classificacao=2[6794]|286[113635]|287[100362,93095,93096,93097,93098,49108,49109,60040,60041,6653]

# IPCA (Índice geral + Produtos farmacêuticos), 12 meses por chamada
GET /v3/agregados/7060/periodos/{AAAA01}|{AAAA02}|...|{AAAA12}/variaveis/63|2265?localidades=N1[all]&classificacao=315[7169,7662]
```

**Categorias do Censo 2022 (classificação 287 — Idade):**
- `100362` = Total (denominador do % 60+ e população de 2022)
- `93095, 93096, 93097, 93098, 49108, 49109, 60040, 60041, 6653` = faixas de 60–64 a 100+ (todas de **nível 1**)
- ⚠️ As categorias são hierárquicas (nível 0/1/2). Somar apenas o nível 1, para não haver dupla contagem.

**Categorias do IPCA (classificação 315):**
- `7169` = Índice geral
- `7662` = Produtos farmacêuticos (item 6101). Não usar `7661`, que inclui produtos óticos.

**Metadados usados pela carga incremental:**
```
GET /v3/agregados/{tabela}/periodos     → lista de períodos com a data de "modificacao"
```

### 2.4 Estratégia para o limite de volume do IBGE

A API do IBGE recusa respostas muito grandes (todos os municípios × vários anos × várias variáveis). A ingestão divide as chamadas em **lotes de 1 UF × 1 período**:

- **Respostas pequenas:** cada lote tem no máximo ~850 municípios (MG, a maior UF em número de municípios).
- **Retry granular:** a falha de um lote não exige refazer os demais.
- **Rastreabilidade:** cada registro da bronze corresponde a um lote identificável (tabela, UF, período).
- **Volume estimado da carga inicial:** ~170 chamadas ao IBGE (≈ 3 min, com 1 s de pausa).

As UFs são lidas de `/v1/localidades/estados`, nunca de uma lista fixa no código.

### 2.5 Banco Central — SGS

| Série | Indicador | Frequência na API | A partir de |
|---|---|---|---|
| 432 | Meta Selic (% a.a.) | Diária, **todos os dias corridos** (só muda nas decisões do Copom) | 01/01/2020 |
| 10813 | Dólar comercial — compra (R$) | Diária, **somente dias úteis** | 01/01/2020 |

```
GET /bcdata.sgs.{serie}/dados?formato=json&dataInicial={dd/MM/aaaa}&dataFinal={dd/MM/aaaa}
```

- `dataInicial` e `dataFinal` são **sempre** enviadas, e a janela de cada chamada tem **no máximo 10 anos**. Intervalos maiores são divididos em várias janelas.
- Sem datas, a API não devolve uma mensagem amigável, e sim a mesma página HTML de uma queda real. Por isso a regra é de **prevenção**.
- Resposta: lista plana `[{"data": "dd/mm/aaaa", "valor": "13.75"}]`, com data e valor como texto.