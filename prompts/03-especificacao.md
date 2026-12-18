# 03 — Especificação (spec.md e agents.md)

**Prompt:** escrever o spec.md seção por seção, explicando cada decisão antes de registrá-la.

**O que a IA entregou:** arquitetura medalhão com diagrama em Mermaid; endpoints e estratégia de lotes (1 UF × 1 período); modelo de dados com schemas bronze, silver, gold e controle; regras de transformação; carga incremental; segurança (roles de menor privilégio) e instruções de execução. Depois, o agents.md com regras derivadas das descobertas da exploração.

**O que eu ajustei ou contestei:**
- **Gold.** Aprovei os pesos em tabela (`gold.parametro`) e o percentil nacional, e propus melhorias que entraram: colunas `categoria`/`unidade`, validação da soma dos pesos, posições por Brasil/região/UF e campos de **justificativa** no contexto macro.
- Propus o histórico de vigência dos parâmetros. A IA apontou que, como o ranking é recalculado por inteiro, o histórico dos pesos sem o histórico dos rankings não responderia à pergunta. Ficou: histórico pelo Git, e "snapshots de ranking" como próximo passo.
- Propus o IPCA de medicamentos como 4º sinal do momento econômico. A IA argumentou que a direção "boa" é ambígua para uma farmácia (receita × acesso, preço regulado pela CMED). Ficou como leitura descritiva (P5).
- Defini a **regra assimétrica** da classificação: "favorável" só sem nenhum sinal de cautela.
- Um exemplo usado na revisão (Fortaleza) contradizia o próprio filtro de 500 mil habitantes. Foi substituído.
