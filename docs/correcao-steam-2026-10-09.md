# Correcao operacional Steam — 9 de outubro de 2026

As tarefas `steam` e `steam_precos_alterados` coletavam milhares de apps antes
de tentar um unico INSERT de jogos. O PostgreSQL recusava mais de 65.535
parametros, e a fila de precos permanecia pendente. Cada tentativa segurava
as demais fontes durante quatro a cinco horas.

- Jogos e snapshots agora usam `em_lotes`, na mesma transacao.
- A coleta principal acompanha fichas e ranking; a fila de precos pertence
  somente a `steam_precos_alterados`.
- Cada rodada seleciona ate 30 fichas ou 20 pendencias, em rodizio por app_id.
  Os cursores sao separados, em memoria; reiniciar volta ao inicio da lista.
  Apps indisponiveis permanecem pendentes sem bloquear os seguintes.
- O coletor verifica o orcamento de 120 segundos entre apps e persiste os
  resultados concluídos. Nao e um timeout rigido: o app em andamento,
  incluindo suas tentativas HTTP, e a gravacao podem ultrapassar esse prazo.
- O resumo usa resultados concluidos nas ultimas 24 horas, incluindo
  excecoes. A janela fica limitada ao tempo de vida do processo apos restart,
  explicitamente informado no texto. Falhas consecutivas continuam separadas.

Configuracao: `AGENDADOR_STEAM_APPS_POR_RODADA`,
`AGENDADOR_STEAM_PRECOS_APPS_POR_RODADA` e
`AGENDADOR_STEAM_ORCAMENTO_SEGUNDOS`. O orcamento tambem e limitado a metade
da cadencia configurada para precos. Repassar essas variaveis ao container
para alterar os padroes. A fila acumulada sera drenada gradualmente; o limite
por rodada reduz a frequencia de atualizacao de cada jogo em catalogos grandes.

Validacao: testes de compilacao SQL com 6.000 jogos e snapshots, rodizio,
orcamento, separacao da fila e janela de 24h; suites de agendamento,
notificacoes, transformacao Steam e avaliacoes.

Na VPS, a fonte de build fica em `/home/deploy/playdb/src`. A imagem validada
e `playdb-app:steam-fix-20261009`, tambem marcada como `playdb-app:latest`.
Backups dos arquivos anteriores ficam em
`/home/deploy/playdb/backups/steam-fix-20261009` e a imagem anterior disponivel
foi preservada como `playdb-app:before-steam-fix-latest-20261009`.

## Resultado da validacao em producao

- 103 testes passaram na imagem de deploy, sem acesso a rede.
- Em 09/10 as 16h21 (Bahia), `steam` concluiu em 109,18s: 30 jogos,
  30 snapshots e 3.201 registros carregados no total. `steam_online`
  concluiu logo depois, em 2,09s.
- Uma verificacao controlada da tarefa de precos, limitada a um app,
  concluiu em 3,238s, carregou 103 registros e retirou uma pendencia da fila.
  Restavam 4.592 pendencias, a serem processadas pelas rodadas seguintes.
- `/health` respondeu HTTP 200 com banco acessivel.
- O aviso de reinicializacao do sistema operacional continua separado desta
  correcao. A VPS compartilhada nao foi reiniciada.
