# Spec — Radar de Expansão · FarmaBem Popular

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

---

## 3. Modelo de dados

O banco tem quatro schemas:

| Schema | Conteúdo |
|---|---|
| `bronze` | Respostas brutas das APIs |
| `silver` | Modelo estrela tipado e limpo |
| `gold` | Tabelas que respondem às perguntas do `prd.md` |
| `controle` | Funcionamento do pipeline (execuções e falhas). Não guarda dado de negócio. |

Todas as tabelas são criadas por scripts DDL versionados em `sql/`. Nenhuma tabela é criada pelo `pandas`.

### 3.1 Bronze e controle

#### `bronze.resposta_api`

Tabela única de aterrissagem (*landing zone*) para todas as fontes. Todas as respostas compartilham o mesmo "envelope", e o `jsonb` aceita qualquer formato de conteúdo.

| Coluna | Tipo | Regra |
|---|---|---|
| `id_resposta` | `BIGINT` | PK, `GENERATED ALWAYS AS IDENTITY` |
| `id_execucao` | `UUID` | FK → `controle.execucao`. Qual execução gravou a resposta. |
| `fonte` | `TEXT` | `NOT NULL`, `CHECK (fonte IN ('IBGE', 'BCB'))` |
| `recurso` | `TEXT` | `NOT NULL`. Nome lógico: `ibge_localidades_municipios`, `ibge_agregado_6579`, `ibge_agregado_6579_periodos`, `bcb_sgs_432`… |
| `parametros` | `JSONB` | `NOT NULL`. Ex.: `{"tabela": 6579, "variavel": 9324, "periodo": "2026", "uf": 31}` |
| `url` | `TEXT` | `NOT NULL`. URL completa chamada. |
| `status_http` | `SMALLINT` | `NOT NULL` |
| `resposta` | `JSONB` | `NOT NULL`. O JSON inteiro, **sem nenhuma transformação**. |
| `hash_resposta` | `TEXT` | `NOT NULL`. SHA-256 do conteúdo da resposta. |
| `dt_ingestao` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` |

**Índice:** `(recurso, dt_ingestao DESC)`, para encontrar rapidamente a versão mais recente de cada recurso.

**Regras:**
- **Append-only:** a tabela nunca recebe `UPDATE` ou `DELETE`.
- **Lote** = combinação `recurso` + `parametros` (ex.: tabela 6579, MG, 2026).
- **Sem cópias repetidas:** antes de gravar, compara-se o `hash_resposta` com o da versão mais recente do mesmo lote. Se for igual, não grava (registra "sem mudança" em `controle.execucao`). Se for diferente, grava **uma nova linha**. É assim que as revisões do IBGE ficam guardadas como histórico.
- **Só respostas válidas:** só são gravadas respostas com status HTTP 200 e corpo JSON válido. Falhas vão para `controle.falha_chamada`.
- **Versão vigente:** a silver lê sempre a versão mais recente de cada lote (`DISTINCT ON (recurso, parametros) ... ORDER BY dt_ingestao DESC`).

#### `controle.execucao`

Uma linha por execução do pipeline.

| Coluna | Tipo | Regra |
|---|---|---|
| `id_execucao` | `UUID` | PK, `DEFAULT gen_random_uuid()` |
| `origem` | `TEXT` | `CHECK (origem IN ('manual', 'n8n'))` |
| `dt_inicio` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` |
| `dt_fim` | `TIMESTAMPTZ` | Preenchida ao final |
| `status` | `TEXT` | `CHECK (status IN ('em_andamento', 'sucesso', 'parcial', 'falha'))` |
| `qtd_chamadas` | `INTEGER` | Total de chamadas feitas |
| `qtd_gravadas` | `INTEGER` | Respostas novas gravadas na bronze |
| `qtd_sem_mudanca` | `INTEGER` | Respostas idênticas à versão anterior (não gravadas) |
| `qtd_falhas` | `INTEGER` | Chamadas que falharam após todas as tentativas |
| `mensagem` | `TEXT` | Resumo ou erro geral |

**Status:** `sucesso` = nenhuma falha · `parcial` = alguma fonte falhou, as outras foram processadas · `falha` = o pipeline não concluiu.

#### `controle.falha_chamada`

Uma linha por chamada que falhou.

| Coluna | Tipo | Regra |
|---|---|---|
| `id_falha` | `BIGINT` | PK, `GENERATED ALWAYS AS IDENTITY` |
| `id_execucao` | `UUID` | FK → `controle.execucao` |
| `fonte` | `TEXT` | `'IBGE'` ou `'BCB'` |
| `recurso` | `TEXT` | Mesmo padrão da bronze |
| `url` | `TEXT` | URL chamada |
| `tentativa` | `SMALLINT` | Número da tentativa (1 a 3) |
| `status_http` | `SMALLINT` | Pode ser nulo (ex.: timeout, sem resposta) |
| `erro` | `TEXT` | Mensagem de erro |
| `dt_falha` | `TIMESTAMPTZ` | `DEFAULT now()` |

#### `controle.vw_ultimo_periodo` (view)

Usada pelo n8n para decidir se há dado novo (Seção 5.5). Não armazena dados: é calculada a partir da bronze e da silver.

| Coluna | Origem |
|---|---|
| `recurso` | Ex.: `ibge_agregado_6579`, `bcb_sgs_432` |
| `ultimo_periodo` | IBGE: maior período presente na última versão de `/periodos` salva na bronze · BCB: maior data em `silver.fato_macro_diario` |
| `ultima_modificacao` | IBGE: maior data de `modificacao` nessa mesma versão · BCB: nulo |

### 3.2 Silver — modelo estrela

```mermaid
erDiagram
    dim_regiao ||--o{ dim_uf : contem
    dim_uf ||--o{ dim_municipio : contem
    dim_municipio ||--o{ fato_indicador_municipal : mede
    dim_indicador ||--o{ fato_indicador_municipal : define
    dim_indicador ||--o{ fato_macro_diario : define
    dim_indicador ||--o{ fato_macro_mensal : define
    dim_calendario ||--o{ fato_macro_diario : data
    dim_calendario ||--o{ fato_macro_mensal : mes
    dim_regiao {
        smallint cod_regiao PK
        char sigla
        text nome
    }
    dim_uf {
        smallint cod_uf PK
        char sigla
        text nome
        smallint cod_regiao FK
    }
    dim_municipio {
        integer cod_municipio PK
        text nome
        smallint cod_uf FK
    }
    dim_indicador {
        text cod_indicador PK
        text nome
        text unidade
        text fonte
        text periodicidade
        text grupo
    }
    dim_calendario {
        date data PK
        smallint ano
        smallint mes
        integer ano_mes
        boolean fl_fim_de_semana
    }
    fato_indicador_municipal {
        integer cod_municipio PK
        text cod_indicador PK
        smallint ano PK
        numeric valor
        bigint id_resposta FK
    }
    fato_macro_diario {
        date data PK
        text cod_indicador PK
        numeric valor
        bigint id_resposta FK
    }
    fato_macro_mensal {
        date data PK
        text cod_indicador PK
        numeric valor
        bigint id_resposta FK
    }
```

**Decisões de modelagem:**

1. **Formato longo** (`município, indicador, ano, valor`) com uma `dim_indicador`, em vez de uma coluna por indicador. Indicador novo = uma linha nova na dimensão, sem `ALTER TABLE`, e sem células vazias para anos em que o indicador não existe.
2. **Um grão por tabela fato:** diário (Selic, câmbio) e mensal (IPCA) ficam em fatos separados, para evitar somas e médias erradas entre granularidades.
3. **A silver guarda o dado no nível em que a fonte entrega:** as 9 faixas etárias do Censo ficam separadas. A soma de 60+ é feita na gold.
4. **Unidades padronizadas na silver:** o PIB é convertido de mil reais para **reais** (× 1.000).
5. **Calendário sem "dia útil":** dia útil depende de feriados, que nenhuma fonte publica. A `dim_calendario` tem apenas `fl_fim_de_semana`. A média mensal do câmbio usa os dias em que existe cotação, ou seja, a própria fonte define os dias úteis.
6. **Rastreabilidade:** toda tabela fato tem `id_resposta` → `bronze.resposta_api`.

#### Dimensões

**`silver.dim_regiao`** — fonte: `/v1/localidades/regioes`

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_regiao` | `SMALLINT` | PK |
| `sigla` | `CHAR(2)` | `UNIQUE NOT NULL` |
| `nome` | `TEXT` | `NOT NULL` |

**`silver.dim_uf`** — fonte: `/v1/localidades/estados`

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_uf` | `SMALLINT` | PK |
| `sigla` | `CHAR(2)` | `UNIQUE NOT NULL` |
| `nome` | `TEXT` | `NOT NULL` |
| `cod_regiao` | `SMALLINT` | FK → `dim_regiao` |

**`silver.dim_municipio`** — fonte: `/v1/localidades/municipios`

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_municipio` | `INTEGER` | PK (7 dígitos) |
| `nome` | `TEXT` | `NOT NULL`. Nome oficial da API de Localidades. |
| `cod_uf` | `SMALLINT` | FK → `dim_uf`. **Derivado dos 2 primeiros dígitos** de `cod_municipio`. `CHECK (cod_municipio / 100000 = cod_uf)` |

**`silver.dim_calendario`** — gerada por SQL (`generate_series`), não vem de API

| Coluna | Tipo | Regra |
|---|---|---|
| `data` | `DATE` | PK |
| `ano` | `SMALLINT` | |
| `mes` | `SMALLINT` | 1 a 12 |
| `dia` | `SMALLINT` | |
| `ano_mes` | `INTEGER` | `AAAAMM` (ex.: 202611). Liga com o formato de período do IPCA. |
| `trimestre` | `SMALLINT` | 1 a 4 |
| `dia_semana` | `SMALLINT` | ISO: 1 = segunda … 7 = domingo |
| `fl_fim_de_semana` | `BOOLEAN` | `dia_semana IN (6, 7)` |

Intervalo: de 01/01/2020 até 31/12 do ano seguinte ao atual. O limite é calculado na execução, nunca fixado.

**`silver.dim_indicador`** — dimensão de referência, mantida por script SQL (*seed*) em `sql/`

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_indicador` | `TEXT` | PK |
| `nome` | `TEXT` | `NOT NULL` |
| `unidade` | `TEXT` | Unidade **após** a padronização da silver |
| `fonte` | `TEXT` | `'IBGE'` ou `'BCB'` |
| `tabela_origem` | `TEXT` | Tabela do IBGE ou série do SGS |
| `variavel_origem` | `TEXT` | Variável do IBGE (nulo para o BCB) |
| `categoria_origem` | `TEXT` | Categoria da classificação do IBGE, no formato `classificação:categoria` (ex.: `287:93095`). Nula quando não há. |
| `periodicidade` | `TEXT` | `CHECK (periodicidade IN ('anual', 'mensal', 'diaria'))` |
| `grupo` | `TEXT` | Agrupamento usado pela gold (ex.: `pop_60_mais`) |

Conteúdo inicial:

| `cod_indicador` | Origem | Unidade | Periodicidade | `grupo` |
|---|---|---|---|---|
| `populacao_estimada` | 6579 · var 9324 | pessoas | anual | `populacao` |
| `pib` | 5938 · var 37 | R$ | anual | `pib` |
| `pop_censo_total` | 9514 · var 93 · cat 100362 | pessoas | anual | `pop_censo_total` |
| `pop_censo_60_64` | 9514 · var 93 · cat 93095 | pessoas | anual | `pop_60_mais` |
| `pop_censo_65_69` | 9514 · var 93 · cat 93096 | pessoas | anual | `pop_60_mais` |
| `pop_censo_70_74` | 9514 · var 93 · cat 93097 | pessoas | anual | `pop_60_mais` |
| `pop_censo_75_79` | 9514 · var 93 · cat 93098 | pessoas | anual | `pop_60_mais` |
| `pop_censo_80_84` | 9514 · var 93 · cat 49108 | pessoas | anual | `pop_60_mais` |
| `pop_censo_85_89` | 9514 · var 93 · cat 49109 | pessoas | anual | `pop_60_mais` |
| `pop_censo_90_94` | 9514 · var 93 · cat 60040 | pessoas | anual | `pop_60_mais` |
| `pop_censo_95_99` | 9514 · var 93 · cat 60041 | pessoas | anual | `pop_60_mais` |
| `pop_censo_100_mais` | 9514 · var 93 · cat 6653 | pessoas | anual | `pop_60_mais` |
| `ipca_geral_mensal` | 7060 · var 63 · cat 7169 | % | mensal | `ipca` |
| `ipca_geral_12m` | 7060 · var 2265 · cat 7169 | % | mensal | `ipca` |
| `ipca_farma_mensal` | 7060 · var 63 · cat 7662 | % | mensal | `ipca` |
| `ipca_farma_12m` | 7060 · var 2265 · cat 7662 | % | mensal | `ipca` |
| `selic_meta` | SGS 432 | % a.a. | diaria | `juros` |
| `cambio_dolar_compra` | SGS 10813 | R$ | diaria | `cambio` |

A transformação usa esta tabela como **mapa**: a combinação (tabela, variável, categoria) da resposta do IBGE é traduzida para um `cod_indicador`. Incluir um indicador novo é uma alteração de dados no *seed*, não de código.

#### Fatos

**`silver.fato_indicador_municipal`** — grão: **1 município × 1 indicador × 1 ano**

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_municipio` | `INTEGER` | PK, FK → `dim_municipio` |
| `cod_indicador` | `TEXT` | PK, FK → `dim_indicador` |
| `ano` | `SMALLINT` | PK |
| `valor` | `NUMERIC(20,4)` | Nulo quando a fonte publicou `"-"` ou `"..."` |
| `id_resposta` | `BIGINT` | FK → `bronze.resposta_api` |
| `dt_atualizacao` | `TIMESTAMPTZ` | `DEFAULT now()`, atualizada a cada upsert |

**`silver.fato_macro_diario`** — grão: **1 dia × 1 indicador** (Selic, câmbio)

| Coluna | Tipo | Regra |
|---|---|---|
| `data` | `DATE` | PK, FK → `dim_calendario` |
| `cod_indicador` | `TEXT` | PK, FK → `dim_indicador` |
| `valor` | `NUMERIC(12,4)` | |
| `id_resposta` | `BIGINT` | FK → `bronze.resposta_api` |
| `dt_atualizacao` | `TIMESTAMPTZ` | `DEFAULT now()` |

Guarda **exatamente os dias publicados pela fonte**: sem preenchimento de buracos (*forward fill*).

**`silver.fato_macro_mensal`** — grão: **1 mês × 1 indicador** (IPCA)

| Coluna | Tipo | Regra |
|---|---|---|
| `data` | `DATE` | PK, FK → `dim_calendario`. **Primeiro dia** do mês de referência (202611 → 2026-11-01). |
| `cod_indicador` | `TEXT` | PK, FK → `dim_indicador` |
| `valor` | `NUMERIC(10,4)` | Variação em % |
| `id_resposta` | `BIGINT` | FK → `bronze.resposta_api` |
| `dt_atualizacao` | `TIMESTAMPTZ` | `DEFAULT now()` |

**Escrita em todas as tabelas da silver:** upsert pela chave primária (`INSERT ... ON CONFLICT (pk) DO UPDATE`). Reprocessar o mesmo dado não duplica linhas. A chave primária é o que garante a remoção de duplicados exigida pelo enunciado.

### 3.3 Gold — tabelas de negócio

Cada tabela da gold responde a pelo menos uma pergunta do `prd.md`.

| Tabela | Grão | Perguntas |
|---|---|---|
| `gold.parametro` | 1 parâmetro | Explicação do ranking no Streamlit |
| `gold.indicadores_municipio` | 1 município (**todos**) | P2, P3 |
| `gold.ranking_expansao` | 1 município **elegível com dados completos** | P1 |
| `gold.contexto_macro` | 1 mês | P4, P5 |

**Escrita:** recarga completa (`TRUNCATE` + `INSERT`) **dentro de uma única transação**. O Streamlit nunca enxerga uma tabela vazia ou pela metade: ou vê a versão anterior inteira, ou a nova inteira.

#### `gold.parametro`

Regras de negócio configuráveis. Mantida por script *seed* em `sql/`. **O histórico de alterações é o próprio Git** (`git log` do arquivo de seed), com o motivo de cada mudança na mensagem do commit.

| Coluna | Tipo | Regra |
|---|---|---|
| `chave` | `TEXT` | PK |
| `valor` | `NUMERIC(12,4)` | `NOT NULL` |
| `categoria` | `TEXT` | `CHECK (categoria IN ('peso', 'filtro', 'limite_macro'))` |
| `unidade` | `TEXT` | Ex.: `fração`, `habitantes`, `p.p.`, `%`, `meses` |
| `descricao` | `TEXT` | Explicação em linguagem de negócio. É lida pelo Streamlit. |

Conteúdo inicial:

| `chave` | `valor` | `categoria` | `unidade` | `descricao` |
|---|---|---|---|---|
| `peso_populacao` | 0.30 | peso | fração | Tamanho do mercado: volume potencial de clientes |
| `peso_pct_60_mais` | 0.30 | peso | fração | Proporção de idosos, maiores consumidores de medicamentos de uso contínuo |
| `peso_crescimento` | 0.25 | peso | fração | Potencial de ampliação da demanda |
| `peso_pib_per_capita` | 0.15 | peso | fração | Peso reduzido: mede produção, não renda das famílias |
| `pop_minima` | 50000 | filtro | habitantes | Abaixo disso, mercado pequeno para o modelo de loja |
| `pop_maxima` | 500000 | filtro | habitantes | Acima disso, fora da estratégia atual (aluguel e concorrência) |
| `limite_selic_pp` | 0.25 | limite_macro | p.p. | Variação mínima da Selic em 12 meses para sinalizar mudança |
| `limite_ipca_pp` | 0.25 | limite_macro | p.p. | Variação mínima do IPCA 12m para sinalizar aceleração ou desaceleração |
| `meses_comparacao_ipca` | 3 | limite_macro | meses | Janela de comparação do IPCA 12m |
| `limite_cambio_pct` | 5 | limite_macro | % | Variação mínima do câmbio em 12 meses para sinalizar mudança |

**Validação obrigatória:** antes de calcular o ranking, o pipeline verifica se a soma dos parâmetros da categoria `peso` é **exatamente 1**. Se não for, o pipeline **interrompe com erro** e não publica um ranking distorcido. (Um `CHECK` do Postgres não compara várias linhas, por isso a validação fica no pipeline.)

#### `gold.indicadores_municipio`

Uma linha por município do Brasil, elegível ou não.

| Coluna | Tipo | Origem / regra |
|---|---|---|
| `cod_municipio` | `INTEGER` | PK |
| `nome_municipio` | `TEXT` | `dim_municipio` |
| `sigla_uf` | `CHAR(2)` | `dim_uf` |
| `nome_regiao` | `TEXT` | `dim_regiao` |
| `populacao` | `INTEGER` | `populacao_estimada` do ano mais recente disponível |
| `ano_populacao` | `SMALLINT` | Ano da estimativa usada |
| `populacao_2022` | `INTEGER` | `pop_censo_total` (Censo 2022) |
| `crescimento_pct` | `NUMERIC(8,2)` | `(populacao / populacao_2022 − 1) × 100` |
| `pop_60_mais` | `INTEGER` | Soma dos indicadores do grupo `pop_60_mais` (nível 1 do Censo) |
| `pct_60_mais` | `NUMERIC(6,2)` | `pop_60_mais / populacao_2022 × 100` |
| `pib` | `NUMERIC(20,2)` | PIB em R$ do `ano_pib` |
| `ano_pib` | `SMALLINT` | Ver regra do PIB per capita |
| `populacao_ano_pib` | `INTEGER` | População do mesmo `ano_pib` |
| `pib_per_capita` | `NUMERIC(14,2)` | `pib / populacao_ano_pib` |
| `fl_elegivel` | `BOOLEAN` | `populacao` entre `pop_minima` e `pop_maxima` (`gold.parametro`) |
| `fl_dados_completos` | `BOOLEAN` | `TRUE` se os 4 critérios do ranking estão preenchidos |
| `dt_calculo` | `TIMESTAMPTZ` | Momento do cálculo |

**Regra do PIB per capita (ano comum):**
- `pop(Y)` = `populacao_estimada` do ano Y; se não existir e Y = 2022, `pop_censo_total`.
- `ano_pib` = **maior ano Y em que existem `pib(Y)` e `pop(Y)`** para o município.
- Nunca se divide o PIB de um ano pela população de outro.
- Hoje o resultado é **2022** (PIB 2022 ÷ Censo 2022). Quando o PIB 2024 for publicado, passa automaticamente a **2024** (PIB 2024 ÷ estimativa 2024).

**Rastreabilidade:** as colunas `ano_*` permitem voltar à silver pela chave (`cod_municipio`, `cod_indicador`, `ano`) e, de lá, à bronze pelo `id_resposta`.

#### `gold.ranking_expansao`

Uma linha por município com `fl_elegivel = TRUE` **e** `fl_dados_completos = TRUE`. Os elegíveis sem dados completos **não são descartados em silêncio**: aparecem em `gold.indicadores_municipio` com `fl_dados_completos = FALSE`, e o Streamlit os lista.

| Coluna | Tipo | Regra |
|---|---|---|
| `cod_municipio` | `INTEGER` | PK |
| `nome_municipio`, `sigla_uf`, `nome_regiao` | `TEXT` | Para exibição |
| `populacao`, `pct_60_mais`, `crescimento_pct`, `pib_per_capita` | — | Valores dos critérios (de `gold.indicadores_municipio`) |
| `nota_populacao` | `NUMERIC(5,2)` | `PERCENT_RANK() OVER (ORDER BY populacao) × 100` |
| `nota_pct_60_mais` | `NUMERIC(5,2)` | `PERCENT_RANK() OVER (ORDER BY pct_60_mais) × 100` |
| `nota_crescimento` | `NUMERIC(5,2)` | `PERCENT_RANK() OVER (ORDER BY crescimento_pct) × 100` |
| `nota_pib_per_capita` | `NUMERIC(5,2)` | `PERCENT_RANK() OVER (ORDER BY pib_per_capita) × 100` |
| `nota_final` | `NUMERIC(5,2)` | Soma de cada nota × seu peso em `gold.parametro` |
| `posicao_brasil` | `INTEGER` | `RANK() OVER (ORDER BY nota_final DESC, populacao DESC)` |
| `posicao_regiao` | `INTEGER` | Idem, `PARTITION BY nome_regiao` |
| `posicao_uf` | `INTEGER` | Idem, `PARTITION BY sigla_uf` |
| `dt_calculo` | `TIMESTAMPTZ` | Momento do cálculo |

**Por que percentil e não min-max:** o min-max usa só o menor e o maior valor como régua. Um único outlier (ex.: município com royalties de petróleo no PIB per capita) espremeria todos os outros perto de zero. O percentil mede a **posição relativa** ("melhor que X% dos elegíveis"), é robusto a outliers e espalha as notas de forma uniforme.

**Universo de comparação fixo:** as notas são calculadas contra **todos os elegíveis do Brasil**, uma única vez. Filtros de região ou UF no Streamlit **não recalculam** as notas: um município tem a mesma nota em qualquer visão. As posições regional e estadual vêm das colunas `posicao_regiao` e `posicao_uf`.

**Desempate:** em caso de nota final igual, fica à frente o município com maior população.

#### `gold.contexto_macro`

Uma linha por mês **completo**, de jan/2020 até o último mês encerrado. O mês corrente não entra, porque a média parcial do câmbio distorceria a comparação.

| Coluna | Tipo | Regra |
|---|---|---|
| `mes` | `DATE` | PK. Primeiro dia do mês. |
| `ano_mes` | `INTEGER` | `AAAAMM` |
| `selic_fim_mes` | `NUMERIC(6,2)` | Valor da Selic meta no último dia do mês (taxa de política: vale até a próxima decisão) |
| `selic_var_12m_pp` | `NUMERIC(6,2)` | `selic_fim_mes − selic_fim_mes de 12 meses antes` |
| `cambio_medio` | `NUMERIC(10,4)` | Média do câmbio nos dias com cotação no mês |
| `cambio_var_12m_pct` | `NUMERIC(8,2)` | Variação % da média em relação ao mesmo mês do ano anterior |
| `ipca_geral_mensal` | `NUMERIC(6,2)` | `ipca_geral_mensal` |
| `ipca_geral_12m` | `NUMERIC(6,2)` | `ipca_geral_12m` |
| `ipca_geral_12m_var_pp` | `NUMERIC(6,2)` | `ipca_geral_12m − ipca_geral_12m de N meses antes` (N = `meses_comparacao_ipca`) |
| `ipca_farma_mensal` | `NUMERIC(6,2)` | `ipca_farma_mensal` |
| `ipca_farma_12m` | `NUMERIC(6,2)` | `ipca_farma_12m` |
| `dif_farma_geral_12m_pp` | `NUMERIC(6,2)` | `ipca_farma_12m − ipca_geral_12m` |
| `leitura_farma` | `TEXT` | `'abaixo da inflação geral'` / `'acima da inflação geral'` / `'em linha com a inflação geral'` (diferença de até ±0,10 p.p.). **Descritiva: não entra na classificação.** |
| `sinal_selic` | `TEXT` | `'favoravel'` / `'neutro'` / `'cautela'` |
| `sinal_ipca` | `TEXT` | Idem |
| `sinal_cambio` | `TEXT` | Idem |
| `classificacao_geral` | `TEXT` | `'favoravel'` / `'neutro'` / `'cautela'` / `'sem dados suficientes'` |
| `justificativa` | `TEXT` | Texto gerado a partir dos três sinais e das variações |
| `dt_calculo` | `TIMESTAMPTZ` | Momento do cálculo |

**Regras dos sinais** (limites em `gold.parametro`):

| Sinal | 🟢 `favoravel` | 🟡 `neutro` | 🔴 `cautela` |
|---|---|---|---|
| `sinal_selic` | `selic_var_12m_pp < −limite_selic_pp` | Entre os limites | `selic_var_12m_pp > limite_selic_pp` |
| `sinal_ipca` | `ipca_geral_12m_var_pp < −limite_ipca_pp` | Entre os limites | `ipca_geral_12m_var_pp > limite_ipca_pp` |
| `sinal_cambio` | `cambio_var_12m_pct < −limite_cambio_pct` | Entre os limites | `cambio_var_12m_pct > limite_cambio_pct` |

**Regra da classificação geral (assimétrica, por prudência):**

| Condição | Classificação |
|---|---|
| Algum sinal nulo | `sem dados suficientes` |
| 2 ou 3 sinais `cautela` | `cautela` |
| 2 ou 3 sinais `favoravel` **e nenhum** `cautela` | `favoravel` |
| Demais combinações | `neutro` |

Exemplos: 🟢🟢🟢 → favorável · 🟢🟢🟡 → favorável · 🟢🟢🔴 → **neutro** · 🔴🔴🟢 → cautela · 🟡🟡🟡 → neutro.

A regra exige mais para recomendar investir do que para recomendar cautela, coerente com uma decisão de expansão.

**Por que o IPCA farmacêutico não é um sinal:** para uma farmácia, a direção "boa" é ambígua. Remédio subindo acima da inflação pode significar receita maior por venda ou perda de acesso do público B, C e D. Além disso, o preço é regulado (CMED). Transformar o indicador em verde ou vermelho seria criar uma regra que os dados não sustentam. Ele é apresentado de forma **descritiva** (P5).

---

## 4. Regras de transformação

### 4.1 Bronze → Silver: qual versão é processada

- **Versão vigente:** para cada lote (`recurso` + `parametros`), a silver usa **apenas a resposta mais recente** da bronze:
  ```sql
  SELECT DISTINCT ON (recurso, parametros) *
  FROM bronze.resposta_api
  ORDER BY recurso, parametros, dt_ingestao DESC;
  ```
- **Modo incremental** (padrão): processa só os lotes que receberam uma nova versão na execução atual (`id_execucao`).
- **Modo completo:** reprocessa todas as versões vigentes. É usado na primeira carga ou para corrigir uma regra de transformação, **sem chamar as APIs de novo**.
- Os dois modos são seguros para repetir (idempotentes), porque a escrita é upsert pela chave primária.

### 4.2 Regras gerais de limpeza

| Regra | Detalhe |
|---|---|
| **Símbolos do IBGE** | Comparação por **igualdade exata** do texto (após remover espaços nas pontas), nunca por "contém". Ver tabela abaixo. |
| **Números negativos** | `"-0.07"` é um número válido (deflação), não um símbolo. A regra de igualdade exata garante isso. |
| **Conversão numérica** | Texto com ponto decimal (`"0.14"`, `"5.3430"`) → `NUMERIC`. Nunca `FLOAT` para valores financeiros. |
| **Códigos** | Códigos de município, UF e região → `INTEGER`/`SMALLINT` em todas as tabelas (texto nos Agregados, número nas Localidades). |
| **Nomes** | Nomes de localidade vêm **apenas** da API de Localidades. Os nomes que aparecem nas respostas dos Agregados (`"Abadia dos Dourados - MG"`, `"Abadia dos Dourados (MG)"`) são ignorados. O cruzamento é sempre pelo código. |
| **Unidades** | PIB: mil reais × 1.000 → reais. Demais indicadores mantêm a unidade da fonte. |
| **Duplicados** | Eliminados pela chave primária de cada tabela (upsert). |

**Símbolos especiais do IBGE** (legenda oficial do SIDRA):

| Símbolo | Significado oficial | Tratamento na silver |
|---|---|---|
| `-` | Zero absoluto, não resultante de cálculo ou arredondamento | **`0`** |
| `..` | Valor não se aplica | `NULL` |
| `...` | Valor não disponível | `NULL` |
| `X` | Valor inibido para não identificar o informante | `NULL` |

> **Nota sobre o enunciado:** o enunciado orienta tratar `"-"` como nulo. A legenda oficial do IBGE, porém, define `"-"` como **zero absoluto** (ex.: nenhuma pessoa com 100 anos ou mais num município pequeno). Convertê-lo para nulo transformaria "sabemos que é zero" em "não sabemos", o que poderia excluir indevidamente um município do ranking por "dado incompleto". Por isso segue-se a semântica oficial. `..`, `...` e `X` viram nulo.

**Formatos de período:**

| Origem | Formato | Conversão |
|---|---|---|
| IBGE anual | `"2024"` | `ano SMALLINT = 2024` |
| IBGE mensal | `"202611"` | `data DATE = 2026-11-01` (primeiro dia do mês) |
| BCB diário | `"13/12/2026"` | `data DATE = 2026-12-13` |

### 4.3 Achatamento genérico do IBGE Agregados

Todas as tabelas dos Agregados (6579, 5938, 9514, 7060) têm a mesma estrutura, e **uma única função** percorre os quatro níveis:

```
variáveis[]                          → id da variável
  └─ resultados[]                    → um bloco por combinação de categorias
       ├─ classificacoes[]           → {id_classificação: {id_categoria: nome}}
       └─ series[]                   → um bloco por localidade
            ├─ localidade.id         → código da localidade
            └─ serie{período: valor} → uma linha por par período/valor
```

Cada combinação vira **uma linha**: `tabela, variável, categorias, código da localidade, período, valor bruto`.

⚠️ A função percorre **todos** os itens de `resultados[]`, nunca só o primeiro: na tabela 9514 há um bloco por faixa etária, e na 7060 um por categoria do IPCA.

**Mapeamento para `cod_indicador`:** a combinação (tabela, variável, categoria) é procurada na `silver.dim_indicador`. O campo `categoria_origem` usa o formato `classificação:categoria` (ex.: `287:93095`, `315:7169`). Nas tabelas com mais de uma classificação (9514), as classificações fixadas no "Total" (Sexo `2:6794`, Forma de declaração `286:113635`) são **validadas**: se vier outra categoria, a chamada estava errada.

**Combinação não mapeada → erro.** Se aparecer uma combinação que não existe na `dim_indicador`, o pipeline **interrompe com erro**, em vez de descartar o dado em silêncio. É sinal de configuração incorreta.

**Destino:**
- localidade N6 (município), período anual → `fato_indicador_municipal`;
- localidade N1 (Brasil), período mensal → `fato_macro_mensal`.

### 4.4 Localidades → dimensões

| Origem | Destino | Regras |
|---|---|---|
| `/regioes` | `dim_regiao` | `id` → `cod_regiao`; `sigla`; `nome` |
| `/estados` | `dim_uf` | `id` → `cod_uf`; `regiao.id` → `cod_regiao` |
| `/municipios` | `dim_municipio` | `id` → `cod_municipio`; `cod_uf` = `cod_municipio / 100000` (2 primeiros dígitos). O aninhamento (`microrregiao` ou `regiao-imediata`) **não é usado** para obter a UF. Quando a UF do aninhamento existir, ela é comparada com a derivada do código, como teste de qualidade. |

Ordem de carga: `dim_regiao` → `dim_uf` → `dim_municipio` (respeita as chaves estrangeiras).

`silver.dim_calendario` é gerada por SQL (`generate_series`), de 01/01/2020 até 31/12 do ano seguinte ao atual.

### 4.5 BCB → `fato_macro_diario`

| Origem | Destino |
|---|---|
| `data` (`"dd/mm/aaaa"`) | `data DATE` |
| `valor` (texto) | `valor NUMERIC(12,4)` |
| série 432 | `cod_indicador = 'selic_meta'` |
| série 10813 | `cod_indicador = 'cambio_dolar_compra'` |

Grava **exatamente os dias publicados pela fonte**. Sem preenchimento de dias faltantes (*forward fill*).

### 4.6 Silver → Gold

As regras de cálculo da gold estão descritas na Seção 3.3. Elas são implementadas em scripts SQL versionados em `sql/gold/`, executados nesta ordem:

1. `gold.parametro` (seed)
2. Validação: soma dos pesos = 1
3. `gold.indicadores_municipio`
4. `gold.ranking_expansao` (depende da anterior)
5. `gold.contexto_macro`

### 4.7 Testes de qualidade de dados

Executados ao final de cada carga. Uma falha **crítica** interrompe o pipeline antes da gold. Uma falha de **alerta** é registrada em `controle.execucao.mensagem` e o pipeline continua.

| Teste | Nível |
|---|---|
| Total de municípios na `dim_municipio` = total retornado pela API de Localidades | Crítico |
| UF derivada do código = UF do aninhamento (quando existir) | Crítico |
| Todo `cod_municipio` dos fatos existe na `dim_municipio` (garantido por FK) | Crítico |
| Soma dos pesos em `gold.parametro` = 1 | Crítico |
| Soma das faixas 60+ ≤ população total do Censo, por município | Crítico |
| `pct_60_mais` entre 0 e 100 | Crítico |
| IPCA 12m calculado a partir dos 12 meses de variação mensal ≈ IPCA 12m oficial (tolerância de 0,05 p.p.) | Alerta |
| Número de municípios elegíveis sem dados completos | Alerta (informativo) |

---

## 5. Carga incremental e automação

### 5.1 Princípio

Cada execução busca **apenas o que é novo ou foi revisado** pela fonte. Para isso, combina três mecanismos:

| Mecanismo | O que evita |
|---|---|
| Comparação de **período e data de modificação** com o que já foi salvo | Chamar a API para dados que não mudaram |
| **Hash** da resposta (Seção 3.1) | Gravar na bronze uma cópia idêntica, caso a chamada aconteça mesmo assim |
| **Upsert** na silver | Duplicar linhas ao reprocessar |

**Primeira execução:** como não há nada salvo, tudo a partir do período inicial de cada fonte é considerado "novo". A carga inicial e a incremental usam **o mesmo código**.

### 5.2 Regra por fonte

| Fonte | Como detecta o que é novo | O que busca |
|---|---|---|
| **IBGE Agregados** (6579, 5938, 9514, 7060) | Consulta `/agregados/{tabela}/periodos` (os metadados também são gravados na bronze). Um **lote** é buscado se **nunca foi ingerido** ou se a **data de `modificacao`** do período no IBGE for **igual ou posterior à última ingestão** daquele lote (o IBGE revisou o dado depois que o buscamos). A mesma regra recupera lotes que falharam em execuções anteriores. | Só os períodos novos ou revisados, a partir do período inicial da fonte, em lotes (1 UF × 1 período; IPCA: 12 meses por chamada) |
| **IBGE Localidades** | Não há metadado de período | Sempre as 3 chamadas (volume pequeno). O hash evita gravar se nada mudou. |
| **BCB SGS** (432, 10813) | Última data presente em `silver.fato_macro_diario` para o indicador | `dataInicial` = última data salva **menos 30 dias** (janela de sobreposição, para capturar ajustes tardios); `dataFinal` = hoje. Janelas de até 10 anos. |

**Períodos iniciais** (definidos no `prd.md` e mantidos em `src/config.py`):

| Fonte | Período inicial |
|---|---|
| 6579 | 2024 |
| 5938 | 2022 |
| 9514 | 2022 |
| 7060 | 202001 |
| BCB (432, 10813) | 01/01/2020 |

**Por que comparar a data de modificação, e não só o período:** a exploração mostrou que o IBGE revisa dados antigos. A estimativa de população de 2025 foi revisada em 28/08/2026, e a publicação de dez/2025 do PIB revisou 2021 e 2022. Uma carga que olhasse só "apareceu ano novo?" nunca perceberia essas revisões, e o ranking ficaria com valores desatualizados.

### 5.3 Atualização das camadas

| Camada | Comportamento em cada execução |
|---|---|
| Bronze | Recebe só respostas novas ou alteradas (hash diferente) |
| Silver | Processa só os lotes que receberam nova versão na execução (modo incremental, Seção 4.1) |
| Gold | **Sempre recalculada por inteiro.** É pequena, e alguns resultados mudam mesmo sem dado novo (ex.: a virada do mês inclui um novo mês completo em `contexto_macro`). |

### 5.4 Ponto de entrada do pipeline

```
python -m src.pipeline [--origem manual|n8n] [--fontes ibge,bcb] [--modo incremental|completo]
```

| Argumento | Padrão | Uso |
|---|---|---|
| `--origem` | `manual` | Registrada em `controle.execucao.origem` |
| `--fontes` | `ibge,bcb` | Permite processar só uma fonte |
| `--modo` | `incremental` | `completo` reprocessa a silver a partir de toda a bronze, sem chamar as APIs |

**Código de saída:** `0` = sucesso ou sucesso parcial (detalhes em `controle.execucao`) · diferente de `0` = falha (o pipeline não concluiu ou um teste crítico de qualidade falhou).

### 5.5 Workflow do n8n

```mermaid
flowchart TD
    A["Schedule Trigger<br/>segunda-feira, 10h"] --> B["Postgres<br/>último período salvo<br/>controle.vw_ultimo_periodo"]
    A --> C["HTTP Request<br/>IBGE /periodos<br/>6579 · 5938 · 9514 · 7060"]
    B --> D["Code<br/>compara período e modificação"]
    C --> D
    D --> E{"Há dado novo<br/>no IBGE?"}
    E -->|sim| F["Execute Command<br/>python -m src.pipeline<br/>--origem n8n --fontes ibge,bcb"]
    E -->|não| G["Execute Command<br/>python -m src.pipeline<br/>--origem n8n --fontes bcb"]
    F --> H{"Código de saída = 0?"}
    G --> H
    H -->|sim| I["Postgres<br/>lê resumo em controle.execucao"]
    H -->|não| J["Alerta de falha<br/>opcional: e-mail"]
```

| Nó | Função |
|---|---|
| **Schedule Trigger** | Toda segunda-feira às 10h (fuso `America/Sao_Paulo`). O n8n roda localmente, então o computador precisa estar ligado nesse horário. |
| **Postgres** (último período) | Lê a view `controle.vw_ultimo_periodo`: último período e última data de modificação salvos por tabela do IBGE, e última data do BCB. |
| **HTTP Request** | Consulta os metadados `/periodos` das 4 tabelas do IBGE. |
| **Code** | Compara o que a API oferece com o que está salvo. |
| **IF** | Decide quais fontes processar. O BCB sempre é processado, porque publica dados novos a cada dia útil. |
| **Execute Command** | Executa o pipeline Python, que faz a comparação detalhada por lote e atualiza as 3 camadas. |
| **IF** (código de saída) | Separa sucesso de falha. |
| **Postgres** (resumo) | Lê o resultado da execução (chamadas, gravações, falhas) para registro no histórico do n8n. |

**Por que a verificação acontece no n8n e também no Python:** o n8n faz uma checagem **resumida** (há período novo ou revisado em alguma tabela?) e decide **quais fontes** processar. Isso deixa a lógica visível no workflow, como pede o enunciado. O Python faz a checagem **detalhada**, lote a lote, que seria complexa demais para nós visuais.

**Evidência exigida:** o workflow é exportado para `n8n/workflow.json`, e o print de uma execução bem-sucedida fica em `docs/`.

**Observação:** em versões recentes do n8n, o nó *Execute Command* pode vir desabilitado por padrão, por segurança. A liberação é feita por variável de ambiente na inicialização do n8n (ver Seção 7).

---

## 6. Segurança

### 6.1 Princípio do menor privilégio

Cada componente se conecta ao banco com um usuário próprio, que acessa apenas o necessário.

| Usuário (role) | Usado por | Permissões |
|---|---|---|
| `postgres` (administrador) | Execução manual dos scripts DDL no SQL Editor do Supabase | Total. **Nunca** usado pelo pipeline, pelo n8n ou pelo Streamlit. |
| `radar_pipeline` | Pipeline Python e n8n | `USAGE` nos schemas `bronze`, `silver`, `gold` e `controle`; `SELECT`, `INSERT`, `UPDATE` e `TRUNCATE` nas tabelas. **Sem** `CREATE`/`DROP` (a estrutura só muda por script DDL). **Sem** `UPDATE` e `DELETE` na bronze (append-only garantido por permissão, não só por convenção). |
| `radar_app` | Streamlit | `USAGE` no schema `gold` e `SELECT` nas tabelas da gold. **Nada mais.** Se a credencial vazar, ninguém consegue alterar dados nem ler a bronze. |

Os privilégios padrão (`ALTER DEFAULT PRIVILEGES`) garantem que tabelas criadas no futuro recebam as mesmas permissões.

### 6.2 Credenciais

| Onde | Como |
|---|---|
| Desenvolvimento local | Arquivo `.env` (ignorado pelo Git). O `.env.example` versionado contém só os nomes das variáveis. |
| Streamlit Community Cloud | *Secrets* do app (painel do Streamlit). Localmente, `.streamlit/secrets.toml` (ignorado pelo Git). |
| n8n | Gerenciador de credenciais do próprio n8n (criptografado). |
| Senhas dos usuários do banco | Definidas manualmente no SQL Editor (`ALTER ROLE ... PASSWORD`). **Nunca** gravadas em scripts versionados. |

Variáveis de conexão, separadas em vez de uma URL pronta: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`. A conexão é montada com `sqlalchemy.engine.URL.create()`, que faz o *encoding* de caracteres especiais da senha.

### 6.3 Conexão com o Supabase

- **Session pooler** (não a conexão direta, que é somente IPv6 e não funciona no Streamlit Cloud).
- No pooler, o usuário tem o formato `<role>.<project_ref>` (ex.: `radar_pipeline.abcdefghij`).
- `sslmode=require` em todas as conexões.
- **Data API desabilitada** na criação do projeto: os schemas não ficam expostos via REST.

### 6.4 Disponibilidade

O plano gratuito do Supabase **pausa o projeto após cerca de 7 dias sem atividade**. Como o n8n roda localmente e depende do computador ligado, um agendamento no **GitHub Actions** executa uma consulta simples (`SELECT 1`) semanalmente, mantendo o banco ativo para o dashboard público.

---

## 7. Como rodar o projeto

### 7.1 Pré-requisitos

Python 3.11 · Node.js 20 ou superior (para o n8n) · Git · conta no Supabase · conta no Streamlit Community Cloud.

### 7.2 Banco de dados

No **SQL Editor** do Supabase, executar os scripts de `sql/` **nesta ordem**:

| Script | Conteúdo |
|---|---|
| `01_schemas.sql` | Schemas `bronze`, `silver`, `gold` e `controle` |
| `02_controle.sql` | Tabelas de controle |
| `03_bronze.sql` | `bronze.resposta_api` e índice |
| `04_silver.sql` | Dimensões e fatos |
| `05_gold.sql` | Tabelas da gold |
| `06_seed.sql` | `dim_indicador`, `dim_calendario` e `gold.parametro` |
| `07_views.sql` | `controle.vw_ultimo_periodo` |
| `08_roles.sql` | Usuários `radar_pipeline` e `radar_app` e permissões |

Depois, definir as senhas manualmente (fora de qualquer arquivo versionado):
```sql
ALTER ROLE radar_pipeline WITH PASSWORD '...';
ALTER ROLE radar_app WITH PASSWORD '...';
```

### 7.3 Ambiente Python (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # depois, preencher o .env
```

Se o PowerShell bloquear a ativação do ambiente virtual:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 7.4 Pipeline

```powershell
python -m src.pipeline --modo completo     # primeira carga
python -m src.pipeline                     # execuções seguintes (incremental)
```

### 7.5 Dashboard

```powershell
streamlit run src/app/app.py
```

Deploy: Streamlit Community Cloud → apontar para `src/app/app.py`, Python 3.11, e cadastrar as credenciais do `radar_app` em *Secrets*.

### 7.6 n8n

```powershell
npm install -g n8n
$env:GENERIC_TIMEZONE = "America/Sao_Paulo"
$env:NODES_EXCLUDE = "[]"        # libera o nó Execute Command, se vier desabilitado
n8n start
```

No editor do n8n (`http://localhost:5678`):
1. Importar `n8n/workflow.json`.
2. Criar a credencial Postgres com o usuário `radar_pipeline` (Session pooler, SSL).
3. No nó *Execute Command*, usar o Python do ambiente virtual:
   `cd /d C:\caminho\do\projeto && .venv\Scripts\python.exe -m src.pipeline --origem n8n`
4. Ativar o workflow.
