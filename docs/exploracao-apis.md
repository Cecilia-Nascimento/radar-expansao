# Exploração das APIs — Radar de Expansão

Data: 2026-12-13

## A1 — Períodos da população (6579)
- Anos disponíveis: 2001–2026, com lacunas em 2007, 2010, 2022 e 2023
- Existe 2022? NÃO (ano de Censo — dado em outra tabela)
- Existe 2023? NÃO (estimativa não publicada)
- Mais recente: 2026 (modificado em 28/08/2026)
- Observação 1: o crescimento 2022→2026 precisa combinar a 6579 (2026) com o Censo 2022 (validar tabela 9514 no passo B1)
- Observação 2: o IBGE REVISA períodos antigos (2021 revisado em 2024; 2025 revisado em 28/08/2026). A carga incremental deve comparar o campo `modificacao`, não só a existência do período.

## A2 — Períodos do PIB (5938)
- Anos disponíveis: 2002–2023 (sem lacunas)
- Mais recente: 2023 (publicado em 19/12/2025)
- Padrão de publicação: meados de dezembro. PIB 2024 esperado para dez/2026.
- A publicação de 2025 revisou 2021 e 2022 → confirma a carga incremental por `modificacao`.
- Problema: não há estimativa de população para 2023 (ver A1). Calcular o PIB per capita 2023 exigiria misturar anos ou interpolar. Verificar no A3 se o IBGE publica o per capita pronto.

## A3 — Variáveis do PIB (5938)
- Tem nível municipal (N6)? SIM
- Existe PIB per capita pronto? NÃO
- Variável usada: 37 — PIB a preços correntes — unidade "Mil Reais" (multiplicar por 1.000 na silver)
- Sem classificações (não precisa de filtro extra)
- DECISÃO: PIB per capita = PIB ÷ população do MESMO ano, usando o ano mais recente
  em que existem os dois dados (estimativa 6579 ou Censo 2022).
  Hoje: PIB 2022 ÷ Censo 2022. Após a publicação do PIB 2024: PIB 2024 ÷ estimativa 2024.

## A4 — Estrutura do JSON (população MG 2024)
- Caminho: [variável] → resultados[] → series[] → localidade.id + serie{ano: valor}
- Código do município: localidade.id (7 dígitos; os 2 primeiros = UF. Ex.: 31 = MG)
- Ano: é a CHAVE do objeto "serie" (não existe campo "ano")
- Valor: vem como TEXTO ("6365") → converter para número na silver; ~~"-" e "..." → NULL~~ → revisado no spec (4.2): seguir a legenda oficial do IBGE ("-" = zero absoluto → 0; "..", "..." e "X" → NULL)
- Nome: vem com sufixo " - MG" → não usar. O nome oficial vem da API de Localidades.
- Volume: só MG/2024 já gera resposta grande → lotes por UF e por ano são obrigatórios

## B1 — Censo 2022 por idade (9514)
- Tem nível municipal (N6)? SIM
- Variáveis: 93 (População residente, pessoas) e 1000093 (% do total). Usaremos a 93.
- Classificações: 2 = Sexo (Total = 6794) · 287 = Idade · 286 = Forma de declaração (Total = 113635)
- NÃO existe "60 anos ou mais" pronto → somar as faixas de nível 1:
  93095, 93096, 93097, 93098, 49108, 49109, 60040, 60041, 6653
- Total (denominador e população 2022): 100362
- CUIDADO: as categorias são hierárquicas (nivel 0/1/2). Nunca somar níveis diferentes.
- Esta tabela fornece: % 60+, população 2022 (crescimento) e denominador do PIB per capita 2022.
- DECISÃO: critério 60+ CONFIRMADO (plano B descartado).:
- TESTE (Abadia dos Dourados, 3100104): 60+ = 1.433 / Total = 6.272 → 22,8% ✅ (plausível)
- Estrutura: `resultados` tem 1 bloco POR CATEGORIA de idade (10 blocos) → o achatamento deve percorrer todos.
- A categoria vem como chave: "categoria": {"93095": "60 a 64 anos"} → extrair o id para uma coluna.
- Nome do município muda entre tabelas ("- MG" na 6579 × "(MG)" na 9514) → cruzar SEMPRE pelo código.
- URL validada:
  /agregados/9514/periodos/2022/variaveis/93?localidades=N6[...]&classificacao=2[6794]|286[113635]|287[100362,93095,93096,93097,93098,49108,49109,60040,60041,6653]

## B2 — IPCA (7060)
- Período: jan/2020 a nov/2026 · formato AAAAMM (ex.: 202611)
- Variáveis: 63 (mensal, obrigatória) e 2265 (acumulada 12 meses). A 2265 é oficial → evita erro de composição; a 63 serve para validar.
- Classificação 315: Índice geral = 7169 · Produtos farmacêuticos (item 6101, nivel 3) = 7662
- NÃO usar 7661 (inclui óculos). Bônus futuro: subitens Antidiabético (7677) e Hipotensor (7674).
- Nível territorial: usar só N1 (Brasil). O N6 existe, mas cobre apenas as capitais pesquisadas, não todos os municípios.
- Formato de período diferente do BCB (dd/mm/aaaa) → padronizar na dimensão calendário.
- TESTE (out–nov/2026, Brasil): IPCA geral 12m 4,63% → 4,82% (acelerando) · Farmacêuticos 12m 3,75% → 3,34% (desacelerando)
- P5 respondida: medicamentos subindo ABAIXO da inflação geral.
- Estrutura: variáveis[] → resultados[] (1 por categoria) → series[] (1 por localidade) → serie{período: valor}
  → mesma estrutura das tabelas 6579, 5938 e 9514 → UMA função genérica de achatamento.
- ⚠️ Valores negativos ("-0.07"): a comparação com os símbolos é por IGUALDADE EXATA, nunca por "contém" (tratamento dos símbolos: ver spec 4.2).
- Decimal com ponto ("0.14").

## C1 — Selic (432)
- 13/12/2026 13:44: API do BCB FORA DO AR (página HTML do OpenShift: "Application is not available")
  → reinterpretado no C2: provável limite de requisições / bloqueio por cliente, não queda do servidor
- Lição 1: a ingestão precisa de retry com backoff + registro da falha sem derrubar o pipeline
- Lição 2: validar que a resposta é JSON antes de gravar na bronze (erro pode vir como HTML, às vezes com status 200)
- Falhas vão para log de execução, não para a bronze
- 13:45: API voltou → falha transitória, retry resolve.
- Estrutura: lista plana [{"data": "dd/mm/aaaa", "valor": "13.75"}] — sem aninhamento
- Data e valor vêm como TEXTO → converter para DATE (dd/mm/aaaa) e NUMERIC na silver
- Selic META: 1 registro por dia CORRIDO (inclui fim de semana), valor só muda nas decisões do Copom
  (2023: 13,75 → 13,25 em 03/08 → 12,75 em 21/09 → 12,25 em 02/11 → 11,75 em 14/12)
- Granularidade: silver DIÁRIA; gold MENSAL com Selic = último valor do mês (taxa de política)
- Janela: carregar desde 01/01/2020 (alinhado ao início da tabela 7060 do IPCA), em blocos de até 10 anos

## C2 — Câmbio (10813)

### Registro cronológico (observações)
- 13:46: chamada SEM datas → página HTML "Application is not available"
- 13:48: chamada COM datas → MESMA página
  ~~Conclusão inicial: API instável~~ → revisada às 13:53 (ver Conclusões)
- 13:52: chamada COM datas → OK (1ª chamada no navegador)
- 13:52: chamada SEM datas → página HTML (2ª chamada no mesmo navegador)
- 13:53: a API funciona UMA vez ao trocar de navegador e depois volta a falhar

### Formato dos dados
- Lista plana [{"data": "dd/mm/aaaa", "valor": "5.3430"}] — data e valor como TEXTO
- SÓ DIAS ÚTEIS (sem fins de semana e feriados) × Selic: TODOS os dias corridos
- 4 casas decimais → NUMERIC(12,4) na silver (nunca FLOAT para valor financeiro)

### Conclusões
- Hipótese mais provável: LIMITE DE REQUISIÇÕES / bloqueio por cliente (cookies, User-Agent ou IP).
  O bloqueio retorna a mesma página genérica do OpenShift → parece queda do servidor, mas não é.
- Teste "sem datas": INCONCLUSIVO (a chamada sem datas foi a 2ª do navegador).
-  ~~dim_calendario: TODOS os dias, com flag de dia útil~~ → revisado no spec (3.2, decisão 5): dia útil depende de feriados, que nenhuma fonte publica. A dim_calendario terá só fl_fim_de_semana; os dias úteis do câmbio são definidos pela própria fonte.
- NÃO preencher buracos (sem forward fill) na silver → média mensal do câmbio sobre os dias úteis com cotação

### Consequências para a ingestão
1. User-Agent próprio (não usar o padrão python-requests)
2. Pausa entre chamadas
3. Retry com backoff
4. Mínimo de chamadas (carga incremental)
5. Sempre enviar dataInicial/dataFinal (exigência documentada no enunciado), janela ≤ 10 anos
6. Validar que a resposta é JSON antes de gravar na bronze; falhas vão para o log, não para a bronze
7. Uma fonte falhar não derruba o pipeline

### A validar na Etapa 3
- Comportamento da API quando chamada pelo Python (pode diferir do navegador)
- ✅ Validado em 17/12/2026: chamadas pelo Python (User-Agent próprio + pausa de 3 s) funcionaram sem bloqueio. Primeira carga: 178 chamadas, 0 falhas.

## D1 — Localidades
- Duas hierarquias no mesmo JSON: antiga (microrregião → mesorregião → UF → região) e nova (região imediata → intermediária → UF → região). 4 níveis até a região.
- UF e região aparecem DUPLICADAS (uma em cada caminho).
- ⚠️ Tipo do código: NÚMERO aqui (3100104) × TEXTO nos Agregados ("3100104") → padronizar como INTEGER na silver.
- DECISÃO: UF = 2 primeiros dígitos do código do município; região via JOIN com dim_uf. Não navegar pelo aninhamento (risco de null).
- Endpoints: /regioes (dim_regiao) · /estados (dim_uf) · /municipios (dim_municipio)
- Regiões imediatas/intermediárias: fora do escopo (próximo passo).
- Busca por "null" (13/12/2026): Boa Esperança do Norte (MT, 5101837) → "microrregiao": null
  (município recente; hierarquia antiga congelada). Hierarquia nova (região imediata) preenchida.
- Valida a decisão: UF pelos 2 primeiros dígitos do código (51 = MT ✅).
- Caso de borda: município sem dado em 2022 (Censo/PIB) → crescimento, % 60+ e PIB per capita impossíveis.
  REGRA: entra no ranking só quem tem TODOS os critérios; os excluídos são listados.
- Total de municípios: não fixar 5.570 no código → contar na silver (provavelmente 5.571).

## E1 — Legenda dos símbolos do IBGE (SIDRA)
- Encontrada durante a pesquisa da tabela 9514 (legenda das tabelas do SIDRA):
  - "-"   = zero absoluto, não resultante de cálculo ou arredondamento
  - ".."  = valor não se aplica
  - "..." = valor não disponível
  - "X"   = valor inibido para não identificar o informante
- Consequência: "-" NÃO é dado ausente. Tratar como 0 (divergência documentada em relação ao enunciado, ver spec 4.2).