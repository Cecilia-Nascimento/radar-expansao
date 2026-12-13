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