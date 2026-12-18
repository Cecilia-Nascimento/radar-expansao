# 05 — Dashboard e automação

## Streamlit

**Prompt:** construir o dashboard para que o diretor de expansão entenda em 30 segundos quais cidades priorizar e por quê. Depois, pedi uma revisão de design.

**O que a IA entregou:** app com as 5 cidades e o semáforo do momento econômico no topo, filtros por região e UF, gráfico de contribuição de cada critério, busca por município, histórico macro e explicação do cálculo lida de `gold.parametro`. Na revisão de design: paleta validada para daltonismo, separação entre segmentos, rótulos completos e tema.

**O que eu ajustei ou contestei / problemas encontrados:**
- A IA conferiu o app num navegador e encontrou um bug: sem arquivo de secrets, a tela ficava cheia de avisos. Corrigido.
- **Pasta `.streamlit` no lugar errado** revelou uma brecha no `.gitignore` (só protegia a raiz). A regra virou `**/.streamlit/secrets.toml`. Conferi o `git status` antes do commit, e nenhum segredo foi enviado.
- **Deploy quebrou no Streamlit Cloud:** o app foi criado com um Python mais novo, e o pandas 2.2.3 tentou compilar do código-fonte. Recriei o app com **Python 3.11**, a mesma versão do ambiente local.

## n8n

**O que a IA entregou:** workflow com agendamento semanal, consulta do último período salvo (Postgres), metadados do IBGE (HTTP), comparação (Code), decisão (IF), execução do pipeline (Execute Command) e verificação do código de saída.

**O que eu ajustei ou contestei / problemas encontrados:**
- O nó Execute Command vem bloqueado nesta versão do n8n. Liberado com `NODES_EXCLUDE=[]`.
- **SSL do Postgres:** o n8n recusou o certificado do Supabase. Em vez de marcar "Ignore SSL Issues", configurei o **certificado da autoridade do Supabase**: a conexão ficou criptografada e verificada.
- Executei o workflow de ponta a ponta com sucesso (print em `docs/`).

## GitHub Actions

Agendamento que consulta o banco duas vezes por semana com o usuário somente leitura, para o Supabase gratuito não pausar e o dashboard continuar no ar durante a correção.
