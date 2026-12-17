# PRD — Radar de Expansão · FarmaBem Popular

> **Product Requirements Document**: o que o cliente precisa e por quê.
> O *como* (arquitetura, tabelas, regras técnicas) está no [`spec.md`](spec.md).

| Campo | Valor |
|---|---|
| Produto | Radar de Expansão (Bússola Pública) |
| Cliente | FarmaBem Popular |
| Versão | 1.0 |
| Status | Aprovado para especificação técnica |
| Última atualização | 2026-12-13 |

---

## 1. Cliente

A **FarmaBem Popular** é uma rede regional de farmácias populares de bairro, consolidada na região Sudeste, com forte presença em cidades de médio porte.

O mix de produtos é focado em medicamentos (especialmente genéricos), higiene e perfumaria, com preços competitivos e atendimento próximo. O público principal são consumidores das classes B, C e D.

A rede planeja abrir **cinco novas unidades por ano**, em uma expansão gradual e sustentável, inclusive para outras regiões do Brasil.

O Radar de Expansão será usado para identificar os municípios com maior potencial de mercado. Inicialmente, considera apenas cidades com população entre **50 mil e 500 mil habitantes**.

## 2. Problema

Hoje a FarmaBem decide onde expandir com base na experiência dos gestores regionais, em indicações comerciais e na observação da concorrência. Essa abordagem já levou a investimentos em municípios que não deram o retorno esperado.

Os dados que poderiam embasar essa decisão já existem, são públicos e gratuitos: população, PIB e estrutura etária (IBGE), além de juros, câmbio e inflação (Banco Central e IBGE). Falta organizá-los, cruzá-los e transformá-los em uma recomendação clara.

O Radar de Expansão responde a **duas decisões da diretoria**:

| Decisão | Pergunta | Fonte principal |
|---|---|---|
| **Onde** abrir | Quais municípios priorizar? | IBGE (dados municipais) |
| **Quando** abrir | O momento econômico favorece investir agora? | Banco Central + IPCA (IBGE) |

> Os indicadores macroeconômicos (Selic, câmbio, IPCA) têm o **mesmo valor para todos os municípios**. Por isso eles **não entram na nota do ranking**: somariam a mesma quantidade para todos e não mudariam a ordem. Eles alimentam uma análise separada, sobre o momento de investir.

## 3. Perguntas de negócio

Cada pergunta é respondida por uma tabela da camada gold. Uma tabela gold que não responde a nenhuma pergunta não deve existir.

| # | Pergunta | Decisão | Tabela gold |
|---|---|---|---|
| P1 | Quais **cinco municípios** de médio porte têm maior potencial para receber novas unidades da FarmaBem? | Onde | `gold.ranking_expansao` |
| P2 | Quais municípios de médio porte tiveram o maior **crescimento populacional** desde o Censo 2022? | Onde | `gold.indicadores_municipio` |
| P3 | Quais municípios combinam **maior proporção de idosos** (principal público consumidor de medicamentos) com **mercado local em crescimento**? | Onde | `gold.indicadores_municipio` |
| P4 | O cenário macroeconômico atual (Selic, IPCA e câmbio) **favorece a abertura** de novas unidades ou recomenda cautela? | Quando | `gold.contexto_macro` |
| P5 | O preço dos **medicamentos** está subindo acima ou abaixo da inflação geral? | Quando | `gold.contexto_macro` |

## 4. Critérios do ranking

### 4.1 Filtro eliminatório

Só entram no ranking os municípios com população estimada entre **50.000 e 500.000 habitantes** (estimativa mais recente do IBGE).

| Faixa | Tratamento | Motivo |
|---|---|---|
| Abaixo de 50 mil | Excluído | Volume de clientes insuficiente para o modelo de loja |
| **50 mil a 500 mil** | **Avaliado** | Perfil em que a rede já opera com sucesso |
| Acima de 500 mil | Excluído (nesta versão) | Aluguel elevado e concorrência intensa de grandes redes, fora da estratégia atual |

### 4.2 Critérios pontuados

| Critério | Peso | Justificativa |
|---|---|---|
| **População** | 30% | Tamanho do mercado: quanto maior a população dentro da faixa, maior o volume potencial de clientes. |
| **% da população com 60 anos ou mais** | 30% | Idosos são os maiores consumidores de medicamentos de uso contínuo, o núcleo do faturamento de uma farmácia. É o critério que diferencia este ranking do de outros varejos. |
| **Crescimento populacional** (Censo 2022 → estimativa mais recente) | 25% | Municípios em crescimento populacional apresentam potencial de ampliação da demanda por medicamentos e produtos farmacêuticos, favorecendo oportunidades de expansão. |
| **PIB per capita** | 15% | Peso reduzido, porque o PIB per capita mede a produção econômica dividida pela população, e não a renda das famílias. Ele pode apresentar distorções em municípios com atividades econômicas concentradas, como mineração, petróleo e geração de energia. Para uma farmácia popular voltada às classes B, C e D, renda alta não é o fator principal. |
| **Total** | **100%** | |

Cada indicador é convertido para uma **nota de 0 a 100**, para que grandezas diferentes (habitantes, percentuais, reais) possam ser somadas. A **nota final** é a média ponderada das notas. O método de normalização está descrito no `spec.md`.

### 4.3 Leitura do momento econômico (análise separada)

| Indicador | Leitura para a FarmaBem |
|---|---|
| **Selic** (meta Copom) | Juros em alta encarecem o financiamento da abertura de lojas. Juros em queda favorecem a expansão. |
| **IPCA geral** | Inflação acelerando reduz o poder de compra das classes B, C e D. |
| **IPCA de produtos farmacêuticos** | Compara o custo dos medicamentos com a inflação geral. Isso impacta a margem e o preço de prateleira. |
| **Câmbio (dólar)** | O câmbio pode influenciar os custos de medicamentos e insumos farmacêuticos, especialmente aqueles com componentes ou matérias-primas vinculados ao mercado internacional.|

O dashboard apresenta a evolução desses indicadores e uma leitura resumida (favorável / neutro / cautela). As regras dessa leitura estão no `spec.md`.

## 5. Escopo

### Dentro do escopo
- Ingestão das APIs públicas do **IBGE** (localidades, população, PIB municipal, estrutura etária, IPCA) e do **Banco Central** (Selic, câmbio).
- Ingestão de **todos os municípios do Brasil**, com o filtro de porte aplicado na gold.
- Lakehouse em três camadas (bronze, silver e gold) em PostgreSQL (Supabase).
- Ranking de municípios com nota por critério e nota final.
- Análise do momento macroeconômico.
- Atualização automática semanal via **n8n**, carregando apenas dados novos.
- Dashboard público em **Streamlit** com filtros por região e UF.

### Fora do escopo (próximos passos)
- **Concorrência**: número de farmácias por município (CNES/DATASUS ou Receita Federal). É a principal melhoria futura.
- **Renda domiciliar** e distribuição por classe social.
- Análise intramunicipal (bairros, pontos comerciais, fluxo de pessoas).
- Municípios acima de 500 mil habitantes (capitais e grandes centros).
- Login e controle de acesso ao dashboard.
- Previsão de faturamento por loja.
- **Histórico de rankings**: guardar uma cópia de cada ranking calculado (*snapshot*), para comparar a evolução das posições ao longo do tempo. Nesta versão, o histórico dos parâmetros é mantido pelo Git.

## 6. Premissas e limitações dos dados

| Limitação | Como tratamos |
|---|---|
| O **PIB municipal** é publicado com cerca de **2 anos de atraso** em relação à população. | Usamos o PIB mais recente disponível e informamos o ano de referência de cada indicador no dashboard. |
| As **estimativas de população anteriores a 2022** eram projeções do Censo 2010 e foram recalibradas após o Censo 2022. | O crescimento é calculado **somente a partir de 2022**, para não confundir correção estatística com perda real de população. |
| A estimativa de população **não existe para todos os anos**. | Os períodos disponíveis são consultados na API antes da carga. |
| A **estrutura etária** municipal vem do Censo 2022 (um único ano). | O indicador é estático até o próximo Censo. **Plano B:** se a tabela não estiver acessível pela API, o critério é removido, os pesos são redistribuídos e a decisão é documentada. |
| O ranking usa **dados agregados** do município. | O Radar indica **onde aprofundar a análise**. A decisão final depende de visita de campo e de estudo de ponto comercial. |

| Os indicadores têm **anos de referência diferentes** (população recente, PIB com defasagem, estrutura etária do Censo 2022). | O dashboard exibe o ano de referência de cada indicador, para que não sejam interpretados como simultâneos. |
| O **PIB per capita** depende de numerador e denominador do mesmo período. | Calculado como PIB do ano X ÷ população do ano X. Nunca combina PIB e população de anos diferentes. |

## 7. Critérios de sucesso

O projeto é considerado bem-sucedido quando:

1. **Responde às perguntas**: P1 a P5 são respondidas no dashboard, cada uma por uma tabela gold identificável.
2. **Recomendação clara**: um diretor de expansão identifica as **5 cidades prioritárias e o motivo** em até **30 segundos** ao abrir o dashboard.
3. **Transparência**: cada município mostra a nota de cada critério, além da nota final, e o dashboard explica o cálculo em linguagem simples.
4. **Rastreabilidade**: qualquer valor da gold pode ser rastreado até a resposta original da API armazenada na bronze.
5. **Cobertura**: todos os municípios elegíveis (50 mil a 500 mil habitantes) das 27 UFs aparecem no ranking.
6. **Automação**: o workflow do n8n roda no agendamento, identifica períodos novos e atualiza as três camadas sem intervenção manual.
7. **Atualidade**: o dashboard mostra a data da última atualização e o ano de referência de cada indicador.
