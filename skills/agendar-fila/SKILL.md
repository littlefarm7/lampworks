---
name: agendar-fila
description: Agenda vídeos prontos do LampWorks no YouTube (sobem privados e publicam no horário do canal) e cuida da fila de publicações. Use quando pedirem para postar, agendar, reagendar ou ver a fila de publicação.
version: 2.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, upload]
    category: lampworks
---

# Agendar a fila de publicações

## Quando usar
- "Agenda os vídeos prontos", "posta o vídeo 12 amanhã às 18h", "o que está agendado?".

## Procedimento
1. `listar_fila_producao`: vídeos com `status: pronto`. Confira em `listar_publicacoes` quais já estão na fila.
2. `listar_canais`: o canal ligado ao Molde do vídeo. Sem canal, peça à pessoa para vincular em
   Canais > Vincular canal no app (o login do Google é só no navegador, nunca no chat).
3. `agendar_video(video_id)`: sem `quando`, vai para o próximo horário livre do Molde.
   - A primeira resposta traz `precisa_confirmar` com título, canal e data.
   - Em conversa: mostre e confirme (`confirmado=true`) só com o "sim" da pessoa.
   - Em tarefa agendada: confirme só se o texto da tarefa autorizar postar.
4. Mudar data: `reagendar_publicacao`. Desistir: `cancelar_publicacao` (o vídeo fica privado).

## Avisos
- Projeto do Google Cloud sem a auditoria do YouTube só publica vídeos privados. Se um vídeo continuar privado
  depois do horário, explique isso à pessoa (pedir a auditoria ou publicar pelo YouTube Studio).
- Limite padrão: 100 uploads por dia por projeto; o resto fica para o dia seguinte.

## Verificação
- A publicação aparece com `status: agendado` e `youtube_id` depois do envio.
