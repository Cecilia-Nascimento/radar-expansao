# Agents Regras da casa para a IA

> Este arquivo define **como a IA deve trabalhar neste repositório**.
> Vale para qualquer assistente (Claude, ChatGPT, Cursor, Copilot…) e também para pessoas.
> Em caso de conflito, a ordem de prioridade é: `prd.md` → `spec.md` → `agents.md`.

---

## 1. Contexto do projeto (leia antes de tudo)

O **Radar de Expansão** é um Lakehouse (bronze → silver → gold) que cruza dados do **IBGE** e do **Banco Central** para recomendar municípios para novas unidades da **FarmaBem Popular**, uma rede de farmácias populares.

| Documento | Responde |
|---|---|
| [`prd.md`](prd.md) | **O quê** e **por quê**: cliente, perguntas de negócio, critérios e pesos do ranking, escopo |
| [`spec.md`](spec.md) | **Como**: arquitetura, endpoints, modelo de dados, regras de transformação, carga incremental, segurança |
| [`docs/exploracao-apis.md`](docs/exploracao-apis.md) | **Evidências**: comportamento real das APIs que embasa as decisões do spec |
| `agents.md` (este arquivo) | **Regras de trabalho** no repositório |

---

## 2. Estrutura de pastas

```
radar-expansao/
├── README.md                 # Visão geral, como rodar, prints, link do app, uso de IA
├── prd.md                    # Requisitos de produto
├── spec.md                   # Especificação técnica
├── agents.md                 # Este arquivo
├── requirements.txt          # Dependências Python (versões fixadas)
├── .env.example              # Nomes das variáveis de ambiente (sem valores)
├── .gitignore / .gitattributes
│
├── docs/                     # Documentação de apoio, diagramas e prints
│   └── exploracao-apis.md
│
├── prompts/                  # Registro do uso de IA (um arquivo por etapa)
│
├── sql/                      # Todo o SQL do projeto, versionado
│   ├── 01_schemas.sql ... 08_roles.sql   # DDL, seeds, views e permissões (ordem numérica)
│   └── gold/                 # SQL de cálculo da gold (executado pelo pipeline)
│
├── src/
│   ├── config.py             # Constantes: URLs, períodos iniciais, User-Agent, pausas
│   ├── db.py                 # Conexão com o banco (lê o .env)
│   ├── pipeline.py           # Ponto de entrada: python -m src.pipeline
│   ├── ingestao/             # Chamadas às APIs e gravação na bronze
│   ├── transformacao/        # Bronze → silver (Python), execução da gold, testes de qualidade
│   └── app/                  # Dashboard Streamlit (app.py)
│
├── n8n/
│   └── workflow.json         # Workflow exportado do n8n
│
└── .github/workflows/        # Agendamento que mantém o Supabase ativo
```

**Regra:** cada arquivo novo vai para a pasta da sua responsabilidade. Na dúvida, siga a tabela da Seção 1.2 do `spec.md` (qual camada faz o quê).

---

## 3. Convenções de nomes

### 3.1 Banco de dados

| Elemento | Convenção | Exemplo |
|---|---|---|
| Schemas | `bronze`, `silver`, `gold`, `controle` | — |
| Tabelas | `snake_case`, português, singular | `resposta_api`, `execucao` |
| Dimensões / fatos | Prefixo `dim_` / `fato_` | `dim_municipio`, `fato_macro_diario` |
| Views | Prefixo `vw_` | `vw_ultimo_periodo` |
| Códigos | Prefixo `cod_` | `cod_municipio`, `cod_indicador` |
| Identificadores gerados | Prefixo `id_` | `id_resposta`, `id_execucao` |
| Nomes | Prefixo `nome_` (em tabelas com mais de um nome) | `nome_municipio` |
| Data e hora | Prefixo `dt_` | `dt_ingestao`, `dt_calculo` |
| Booleanos | Prefixo `fl_` | `fl_elegivel`, `fl_fim_de_semana` |
| Contagens | Prefixo `qtd_` | `qtd_falhas` |
| Percentuais | Prefixo `pct_` ou sufixo `_pct` / `_pp` | `pct_60_mais`, `crescimento_pct`, `selic_var_12m_pp` |
| Notas e posições | Prefixo `nota_` / `posicao_` | `nota_final`, `posicao_uf` |
| Indicadores (`cod_indicador`) | `snake_case`, descritivo | `populacao_estimada`, `ipca_farma_12m` |

### 3.2 Python

| Elemento | Convenção | Exemplo |
|---|---|---|
| Arquivos e módulos | `snake_case` | `achatamento.py` |
| Funções | `snake_case`, começando por verbo | `buscar_periodos()`, `gravar_bronze()` |
| Constantes | `MAIUSCULAS_COM_UNDERLINE` | `PERIODO_INICIAL`, `USER_AGENT` |
| Variáveis | `snake_case`, nomes descritivos | `municipios_elegiveis` (não `df2`) |
| Docstrings e comentários | Português, explicando o **porquê**, não só o quê | — |
| Tipagem | *Type hints* nas assinaturas das funções | `def buscar_periodos(tabela: int) -> list[dict]:` |

### 3.3 Arquivos SQL

- DDL e seeds: `NN_descricao.sql`, numerados na ordem de execução (`01_schemas.sql`).
- Gold: `sql/gold/NN_nome_da_tabela.sql`, numerados na ordem de execução.

---

## 4. A IA SEMPRE deve

1. **Ler `prd.md`, `spec.md` e este arquivo antes de qualquer tarefa.** Ao mexer em ingestão ou transformação, ler também `docs/exploracao-apis.md`.
2. **Seguir o `spec.md`.** Se a tarefa exigir mudar o modelo de dados, uma regra de transformação ou a arquitetura, **propor a mudança primeiro** e, se aprovada, **atualizar o `spec.md` no mesmo commit** do código.
3. **Fazer toda chamada HTTP pelo cliente central** de `src/ingestao/`, que aplica `User-Agent`, timeout, retry com espera crescente, pausa entre chamadas e validação de JSON.
4. **Descobrir anos, períodos e totais nos metadados das APIs** ou em `src/config.py` / `gold.parametro`. Nunca escrever valores fixos como `2024`, `5570` ou `0.30` no meio do código.
5. **Gravar na bronze exatamente o que a API devolveu**, com `fonte`, `recurso`, `parametros`, `url`, `hash_resposta` e `dt_ingestao`.
6. **Escrever na silver com upsert** pela chave primária, e na gold com `TRUNCATE` + `INSERT` **dentro de uma transação**.
7. **Cruzar dados sempre pelo código** (município, UF, região), nunca pelo nome.
8. **Usar `NUMERIC`/`Decimal`** para valores financeiros e percentuais.
9. **Registrar execuções e falhas** em `controle.execucao` e `controle.falha_chamada`.
10. **Explicar o que foi feito e por quê** ao entregar código, apontando o trecho do `spec.md` que está sendo implementado.
11. **Testar antes de sugerir o commit** e informar como a pessoa pode verificar o resultado.
12. **Manter `requirements.txt` atualizado** ao introduzir uma biblioteca, com a versão fixada.

## 5. A IA NUNCA deve

1. **Executar `UPDATE`, `DELETE`, `TRUNCATE` ou `DROP` na bronze.** A bronze é append-only.
2. **Transformar dados na ingestão.** Achatar, converter tipos ou limpar é responsabilidade da silver.
3. **Colocar credenciais no código**, em scripts SQL versionados, em logs ou em mensagens de commit (senhas, chaves, connection strings completas).
4. **Commitar `.env`, `.streamlit/secrets.toml`** ou qualquer arquivo com segredos.
5. **Alterar o modelo de dados sem atualizar o `spec.md`.**
6. **Criar ou recriar tabelas pelo pandas** (`to_sql` com `if_exists="replace"`). A estrutura só muda pelos scripts de `sql/`.
7. **Usar `FLOAT` para valores financeiros.**
8. **Tratar símbolos do IBGE por "contém"** (ex.: `replace("-", "")`). A comparação é por igualdade exata, porque `"-0.07"` é um número negativo válido.
9. **Obter a UF navegando pelo aninhamento** (`microrregiao`…). A UF vem dos 2 primeiros dígitos do código do município.
10. **Preencher dias sem cotação** (*forward fill*) na silver.
11. **Chamar a API do BCB sem `dataInicial` e `dataFinal`**, ou com janela maior que 10 anos.
12. **Descartar dados em silêncio.** Combinação não mapeada, município sem dados ou falha de chamada precisam ser registrados ou interromper o pipeline.
13. **Criar funcionalidades fora do escopo do `prd.md`.**
14. **Commitar código que não foi executado.**

---

## 6. Padrão de mensagens de commit

O projeto segue o **Conventional Commits**, com descrição em português.

```
<tipo>(<escopo opcional>): <descrição curta no presente>
```

| Tipo | Quando usar | Exemplo |
|---|---|---|
| `feat` | Nova funcionalidade | `feat(ingestao): adiciona cliente HTTP com retry e validação de JSON` |
| `fix` | Correção de erro | `fix(silver): trata "-" do IBGE como zero absoluto` |
| `docs` | Documentação | `docs: adiciona carga incremental ao spec.md` |
| `refactor` | Mudança de código sem alterar comportamento | `refactor(transformacao): extrai função genérica de achatamento` |
| `test` | Testes | `test(qualidade): valida soma das faixas 60+` |
| `chore` | Estrutura, configuração, dependências | `chore: adiciona requirements.txt` |

**Escopos:** `ingestao`, `silver`, `gold`, `sql`, `app`, `n8n`, `config`.

**Regras:**
- **Um commit = uma mudança lógica.** Não misturar documentação, código e correção não relacionados.
- Descrição curta (até ~72 caracteres), dizendo **o que** mudou.
- Conferir `git status` e `git diff` antes de cada commit.

---

## 7. Registro do uso de IA (`prompts/`)

Cada etapa relevante gera um arquivo `prompts/NN-tema.md` com este formato:

```markdown
## <Título da tarefa>

**Prompt:** o que foi pedido à IA (resumo ou texto literal)

**O que a IA entregou:** resumo do resultado

**O que eu ajustei ou contestei:** correções, decisões tomadas por mim, sugestões recusadas e por quê
```

O registro deve mostrar o processo real, inclusive os erros da IA que foram identificados e corrigidos.
