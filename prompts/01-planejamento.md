# 01 — Planejamento (cliente e prd.md)

## Escolha da vertical

**Prompt:** com base nos dados disponíveis nas APIs do IBGE e do Banco Central, qual vertical teria mais riqueza de detalhes para a análise?

**O que a IA entregou:** uma comparação entre as verticais sugeridas. A conclusão foi que, com apenas os dados obrigatórios (população, PIB, Selic, câmbio, IPCA), o ranking de qualquer vertical seria praticamente igual. A IA recomendou **farmácias**, porque dados extras das mesmas APIs têm relação direta com a demanda: estrutura etária do Censo 2022 (idosos consomem mais medicamentos), IPCA de produtos farmacêuticos e câmbio (insumos importados).

**O que eu ajustei ou contestei:**
- Aceitei a vertical e defini o cliente: **FarmaBem Popular**, rede regional do Sudeste, farmácia popular de bairro, classes B/C/D, 5 lojas por ano.
- Defini o **filtro de 50 mil a 500 mil habitantes** como eliminatório e o **peso baixo do PIB per capita** (15%), coerente com uma farmácia popular.
- Escrevi a dor do cliente (decisões baseadas na experiência dos gestores e na concorrência).
- Inicialmente propus deixar a população 60+ e o IPCA de medicamentos como melhorias futuras. A IA argumentou que, sem eles, o ranking seria genérico (igual ao de qualquer varejo) e que o custo de incluí-los era baixo. Aceitei, com um plano B documentado caso a tabela do Censo não estivesse acessível.

## Revisão do prd.md

**Prompt:** gerar o prd.md com as decisões tomadas.

**O que a IA entregou:** prd.md com cliente, problema, 5 perguntas de negócio ligadas a tabelas gold, critérios e pesos, escopo, premissas e critérios de sucesso verificáveis.

**O que eu ajustei ou contestei** (revisão linha a linha):
- **Crescimento ≠ saturação.** A IA escreveu que municípios em crescimento indicam "baixa saturação". Corrigi: os dados não medem concorrência, então essa afirmação não pode ser feita. Novo texto: crescimento indica *potencial de ampliação da demanda*.
- **Câmbio.** A IA afirmou que "a maior parte dos insumos farmacêuticos é importada". Pedi uma redação mais cuidadosa, porque nenhuma fonte do projeto comprova isso.
- **Mistura de anos.** Apontei que os indicadores têm anos diferentes (população recente, PIB com defasagem, Censo 2022). A partir disso, a IA identificou um problema maior: o PIB per capita não pode dividir o PIB de um ano pela população de outro. Virou a "regra do ano comum".
- **Normalização.** Propus min-max. A IA contestou, porque um único outlier (municípios com royalties de petróleo) achataria as notas dos demais, e recomendou percentil. Aceitei, e o caso **Maricá** confirmou isso depois, com os dados reais.
