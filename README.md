# Radar de Expansão · FarmaBem Popular

> **Onde abrir as próximas farmácias — e se o momento econômico favorece expandir agora.**
> Lakehouse (bronze → silver → gold) que cruza dados oficiais do **IBGE** e do **Banco Central**, atualizado automaticamente pelo **n8n** e entregue num dashboard **Streamlit**.

### 🔗 [Abrir o dashboard publicado](https://radar-expansao-farmabem.streamlit.app/)

Projeto Integrador 2 · Pós-graduação em Engenharia de Dados & IA (Xperiun) · **DataFlow Squad**: Cecilia Nascimento, Gustavo Gutierrez, Cesar Ramos, Rogério Soares e Geovana Costa

---

## 1. O problema

A **FarmaBem Popular** é uma rede regional de farmácias populares de bairro (classes B, C e D), consolidada no Sudeste, que planeja abrir **5 unidades por ano**. Hoje a escolha das cidades é feita pela experiência dos gestores e pela observação da concorrência, e já levou a investimentos que não deram o retorno esperado.

Os dados para uma decisão melhor são públicos e gratuitos. O que faltava era **engenharia de dados** para capturá-los, organizá-los e transformá-los numa recomendação clara.

O Radar responde a duas decisões da diretoria:

| Decisão | Pergunta | Fonte |
|---|---|---|
| **Onde** abrir | Quais municípios de médio porte têm maior potencial? | IBGE |
| **Quando** abrir | O momento econômico favorece investir agora? | Banco Central + IPCA |

Detalhes do cliente, das perguntas de negócio e dos critérios em [`prd.md`](prd.md).

## 2. O que o Radar recomenda

Ranking de **municípios entre 50 mil e 500 mil habitantes**, com quatro critérios convertidos em notas de 0 a 100 (percentil contra todos os elegíveis do Brasil):

| Critério | Peso | Por quê |
|---|---|---|
| População | 30% | Tamanho do mercado |
| % da população com 60 anos ou mais | 30% | Maiores consumidores de medicamentos de uso contínuo |
| Crescimento populacional desde o Censo 2022 | 25% | Potencial de ampliação da demanda |
| PIB per capita | 15% | Peso baixo: mede produção, não a renda das famílias |

**Resultado (dez/2026):** as 5 cidades recomendadas são **Maricá (RJ), Vitória (ES), Volta Redonda (RJ), Balneário Camboriú (SC) e Petrópolis (RJ)**. O momento econômico está em **cautela**: a Selic caiu 1,25 p.p. em 12 meses, mas a inflação acelerou e o dólar subiu. Os medicamentos estão subindo **abaixo** da inflação geral.

> **Caso Maricá:** o 1º colocado tem PIB per capita de R$ 802 mil, inflado pelos royalties de petróleo. O uso de percentil (em vez de mínimo-máximo) e o peso baixo do critério impediram que esse valor distorcesse o restante do ranking. O caso está documentado como limitação, e tratar valores extremos é um dos próximos passos.

![Dashboard — recomendação](docs/dashboard-topo.png)
![Dashboard — contribuição de cada critério](docs/dashboard-ranking.png)

## 3. Arquitetura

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

    N8N -.->|consulta último período salvo| LAKE
    N8N -->|dispara| PY
    IBGE_LOC & IBGE_AGR & BCB -->|requests| PY
    PY -->|ingestão| BRONZE
    BRONZE -->|Python · pandas| SILVER
    SILVER -->|SQL| GOLD
    GOLD -->|somente leitura| APP
```

| Camada | O que guarda | Como é escrita |
|---|---|---|
| **Bronze** | A resposta de cada chamada **exatamente como veio** (jsonb), com fonte, recurso, parâmetros, URL, hash e data | Append-only, **garantido por permissão** (o usuário do pipeline não tem UPDATE/DELETE) |
| **Silver** | Modelo estrela: 5 dimensões (região, UF, município, calendário, indicador) e 3 fatos (municipal anual, macro diário, macro mensal) | Upsert pela chave primária, em transação única |
| **Gold** | `indicadores_municipio`, `ranking_expansao`, `contexto_macro` e `parametro` (pesos e limites) | Recalculada por inteiro, em transação única, a partir de SQL versionado |

**Rastreabilidade:** toda linha dos fatos da silver guarda o `id_resposta` da bronze de onde veio. Qualquer número da gold pode ser seguido até o JSON original, a URL chamada e a data da ingestão.

**Destaques de engenharia:**
- **Carga incremental:** um lote só é buscado se nunca foi ingerido ou se o IBGE o revisou depois da última ingestão (o IBGE revisa dados antigos, como mostrou a exploração). 1ª carga: 178 chamadas · execução seguinte: 9 chamadas, 0 gravações.
- **Lotes de 1 UF × 1 período** para respeitar o limite de volume da API do IBGE.
- **Cliente HTTP resiliente:** User-Agent próprio, retry com espera crescente e validação de JSON (a API do BCB devolve páginas HTML quando falha).
- **Testes de qualidade:** total de municípios igual ao da API, soma das faixas 60+ ≤ população total, IPCA 12m oficial igual ao composto mensal, soma dos pesos = 1 e gold nunca vazia.
- **Segurança:** usuários de banco com menor privilégio (`radar_pipeline` e `radar_app`), Data API do Supabase desligada, credenciais só em `.env`/Secrets, conexão do n8n com verificação do certificado do Supabase.

Especificação completa em [`spec.md`](spec.md). Evidências da exploração das APIs em [`docs/exploracao-apis.md`](docs/exploracao-apis.md).

## 4. Automação

O **n8n** roda toda segunda-feira às 10h: consulta o último período salvo no banco, compara com os metadados atuais do IBGE e decide quais fontes processar. Em seguida executa o pipeline Python, que atualiza as três camadas, e verifica o código de saída.

![Execução do n8n](docs/n8n-execucao.png)

Workflow exportado em [`n8n/workflow.json`](n8n/workflow.json). Um agendamento no **GitHub Actions** consulta o banco duas vezes por semana para que o Supabase gratuito não pause.

## 5. Apresentação

**DataFlow Squad** · Pós-graduação em Engenharia de Dados e IA, Xperiun Data Analytics
Cecilia Nascimento · Gustavo Gutierrez · Cesar Ramos · Rogério Soares · Geovana Costa

[![Capa da apresentação](docs/apresentacao-capa.png)](docs/apresentacao.pdf)

📄 [Apresentação completa (PDF)](docs/apresentacao.pdf)

## 6. Como rodar

Pré-requisitos: Python 3.11, Node.js 20+, conta no Supabase.

```powershell
# 1. Banco: executar sql/01_schemas.sql ... sql/08_roles.sql no SQL Editor do Supabase
#    e definir as senhas dos usuários radar_pipeline e radar_app

# 2. Ambiente Python
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env          # preencher com o usuário radar_pipeline

# 3. Pipeline
python -m src.pipeline --modo completo   # primeira carga
python -m src.pipeline                   # execuções seguintes (incremental)

# 4. Dashboard (credenciais do radar_app em .streamlit/secrets.toml)
streamlit run src/app/app.py

# 5. n8n
$env:NODE_OPTIONS = "--use-system-ca"; $env:NODES_EXCLUDE = "[]"; $env:GENERIC_TIMEZONE = "America/Sao_Paulo"
n8n start                                # importar n8n/workflow.json
```

**Ao importar o workflow no n8n:**
- Ajuste o caminho do projeto nos dois nós *Execute Command* (`cd /d "..."`).
- Crie a credencial Postgres com o usuário `radar_pipeline`, SSL **Require** e o certificado CA do Supabase (Project Settings › Database › SSL Configuration).

Passo a passo detalhado na Seção 7 do [`spec.md`](spec.md).

## 7. Estrutura do repositório

```
├── prd.md · spec.md · agents.md      # planejamento (antes do código)
├── docs/                             # exploração das APIs e prints
├── prompts/                          # registro do uso de IA
├── sql/                              # DDL, seeds, view, permissões e SQL da gold
├── src/
│   ├── ingestao/                     # APIs → bronze
│   ├── transformacao/                # bronze → silver → gold, testes de qualidade
│   ├── app/                          # dashboard Streamlit
│   └── pipeline.py                   # ponto de entrada
├── n8n/workflow.json
└── .github/workflows/                # mantém o Supabase ativo
```

## 8. Como eu usei IA neste projeto

O projeto foi construído com o **Claude** como parceiro de desenvolvimento (planejamento, código, SQL e documentação). O **ChatGPT** foi usado apenas como apoio para ideias gerenciais e de mercado, como o perfil do cliente e o raciocínio de negócio por trás da expansão de uma rede de farmácias. O processo com a IA pode ser auditado:

1. **Documentação antes do código.** `prd.md`, `spec.md` e `agents.md` foram escritos e commitados antes da primeira linha de Python. O `agents.md` define as regras que a IA deve seguir neste repositório, e quase todas vieram de problemas reais encontrados na exploração das APIs.
2. **Decisões discutidas, não aceitas.** Cada decisão foi explicada antes de entrar nos documentos. Contestei a IA em vários pontos, e ela também contestou propostas minhas, sempre com argumento técnico.
3. **Validação com dados reais.** A IA testava o código antes de entregar; eu executava com os dados reais e conferia os números.
4. **Erros registrados.** Os erros da IA que identifiquei (e os meus) estão documentados em [`prompts/`](prompts/).

Exemplos de correções feitas durante o processo:
- O texto do prd afirmava que crescimento populacional indica "baixa saturação", algo que os dados não comprovam. **Corrigi.**
- A IA concluiu duas vezes que a API do BCB estava instável. **Observei** que ela funcionava uma vez por navegador, o que levou à hipótese de bloqueio por cliente e ao User-Agent próprio na ingestão.
- **Propus** min-max para as notas, e a IA mostrou, com o caso dos royalties de petróleo, por que o percentil era melhor. O caso Maricá confirmou isso com os dados reais.
- O pipeline relatou "sucesso" com a gold **vazia**. **Percebi** o ranking sem linhas, e foram acrescentados testes que impedem esse cenário.

Registro completo, etapa por etapa, em [`prompts/`](prompts/).

## 9. Limitações e próximos passos

- **Concorrência:** número de farmácias por município (CNES/DATASUS ou Receita Federal). É a principal melhoria.
- **Renda domiciliar** no lugar do PIB per capita, ou tratamento de valores extremos (ex.: limitar ao percentil 95).
- **Histórico de rankings** (snapshots), para acompanhar a evolução das posições.
- **Medicamentos de uso contínuo** (antidiabéticos e anti-hipertensivos no IPCA), ligados ao critério de idosos.
- O ranking indica **onde aprofundar a análise**: a decisão final depende de visita de campo e estudo de ponto comercial.