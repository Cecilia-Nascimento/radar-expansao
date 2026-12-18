# 02 — Exploração das APIs

**Prompt:** me guiar passo a passo na exploração das APIs, um link por vez, explicando o que observar.

**O que a IA entregou:** um roteiro de chamadas (metadados antes dos dados), a explicação da estrutura de cada resposta e as consequências de cada descoberta para o modelo. Tudo registrado em [`docs/exploracao-apis.md`](../docs/exploracao-apis.md).

**Descobertas feitas na exploração** (que mudaram o projeto antes de qualquer código):

| Descoberta | Consequência |
|---|---|
| Não há estimativa de população para 2022 e 2023 | Crescimento calculado a partir do Censo 2022 (outra tabela) |
| O IBGE revisa períodos antigos (campo `modificacao`) | Carga incremental por data de modificação, não só por período novo |
| Não existe PIB per capita pronto | Regra do ano comum (PIB e população do mesmo ano) |
| Não existe faixa "60+" pronta; as categorias são hierárquicas | Soma só das faixas de nível 1, sem dupla contagem |
| IPCA "N6" cobre só capitais | Uso apenas de N1 (Brasil) |
| Valores negativos (`"-0.07"`) | Limpeza por igualdade exata, nunca "contém" |
| Código do município é texto numa API e número na outra | INTEGER padronizado na silver |
| Boa Esperança do Norte (MT) com `microrregiao: null` | UF derivada do código, sem navegar pelo aninhamento |

**O que eu ajustei ou contestei:**
- **API do BCB "funciona uma vez por navegador".** A IA concluiu primeiro que a API estava instável, depois que a pegadinha das datas estava confirmada. Eu observei que a API funcionava uma única vez ao trocar de navegador. Com isso, a hipótese mudou para **limite de requisições / bloqueio por cliente**, e a ingestão ganhou User-Agent próprio e pausas. Depois validei que as chamadas pelo Python funcionaram sem bloqueio.
- Organizei o registro separando **observações** de **conclusões**, mantendo as conclusões revisadas riscadas em vez de apagadas.
- A IA trouxe a legenda oficial do IBGE, em que `"-"` significa **zero absoluto**, e não valor ausente como diz o enunciado. Decidimos seguir a legenda oficial e documentar a divergência (spec.md, 4.2).
