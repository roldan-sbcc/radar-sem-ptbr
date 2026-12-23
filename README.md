# Radar sem PT-BR

App instalável que lista jogos da Steam sem português do Brasil. Uma tarefa diária do GitHub Actions coleta os dados, cifra tudo com a senha e publica no GitHub Pages.

- `exclusoes.txt`: empresas que não devem aparecer, uma por linha. Vale para todos os aparelhos a partir da próxima atualização.
- Segredo `SENHA` (Settings > Secrets and variables > Actions): abre os dados no app. Mínimo de 16 caracteres.
- Atualizar na hora: aba Actions > Atualizar o Radar > Run workflow.
- Os dados publicados são cifrados (AES-256-GCM). Estimativas do Gamalytic; idiomas da Steam.
