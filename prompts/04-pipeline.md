# 04 — Pipeline (banco, bronze, silver e gold)

**Prompt:** com o prazo apertado, a IA escreve o código seguindo o spec e testa antes de entregar; eu executo com os dados reais, valido os resultados e aprovo cada etapa.

**O que a IA entregou:**
- Scripts SQL numerados (`sql/01` a `08`), testados num PostgreSQL local, incluindo os testes de permissão (a bronze recusa UPDATE).
- Ingestão com cliente HTTP central (User-Agent, retry, validação de JSON), gravação na bronze com hash e carga incremental.
- Silver com função genérica de achatamento, legenda do IBGE, mapeamento pela `dim_indicador`, upsert em blocos e testes de qualidade.
- Gold em SQL (`sql/gold/`), executada em transação única.

**Resultados validados por mim:**
- 1ª carga: 178 chamadas, 178 gravadas, 0 falhas. 2ª: 9 chamadas, 0 gravadas (incremental funcionando).
- Silver: 5.571 municípios (e não 5.570 como diz o enunciado), confirmando a regra de não fixar totais no código.
- Censo e PIB com 5.570 municípios: exatamente Boa Esperança do Norte a menos, como previsto na exploração.
- O IPCA 12m oficial confere com o composto das variações mensais.

**O que eu ajustei ou contestei / problemas encontrados:**
- **A regra incremental tinha uma falha** (encontrada ao escrever o código): lotes que falhassem numa execução nunca seriam rebuscados. A regra foi trocada por "nunca ingerido ou modificado depois da última ingestão", e o spec foi atualizado.
- **Rede com inspeção de HTTPS** bloqueou o pip e o npm. A solução foi usar os certificados do Windows (`truststore`, `--use-system-ca`), em vez de desligar a verificação (`--trusted-host`).
- **A gold rodou "com sucesso" mas vazia.** Ao conferir, o ranking não tinha nenhuma linha: os scripts tinham ido para uma pasta errada ao extrair o zip. **O pipeline não deveria ter relatado sucesso.** A IA acrescentou testes críticos (pasta de SQL vazia ou gold vazia interrompem o pipeline).
- **Caso Maricá.** O 1º colocado tem PIB per capita de R$ 802 mil (royalties de petróleo). Decidi **manter e documentar**: o percentil e o peso baixo limitaram o efeito, e o caso ilustra a limitação do indicador.
