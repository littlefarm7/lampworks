---
name: agendar-fila
description: Agenda vídeos prontos do LampWorks no YouTube (sobem privados e publicam no horário do canal) e cuida da fila de publicações. Use quando pedirem para postar, agendar, reagendar ou ver a fila de publicação.
version: 1.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, upload]
    category: lampworks
---

# Agendar a fila de publicações

## Quando usar
- "Agenda os vídeos prontos", "posta o vídeo 12 amanhã às 18h", "o que está agendado?".

## Procedimento
1. `listar_fila_producao` para achar vídeos com `status: pronto` que ainda não foram agendados.
   Confira com `listar_publicacoes`.
2. `listar_canais` para ver o canal ligado ao Molde do vídeo. Se não houver canal, peça à pessoa
   para conectar em Upload no app. O login do Google é só no navegador, nunca no chat.
3. Chame `agendar_video(video_id)`. Sem `quando`, vai para o próximo horário livre do Molde.
   - A primeira resposta traz `precisa_confirmar`, com título, canal e data.
   - Mostre isso e só confirme depois do "sim" da pessoa. É uma ação pública.
4. Para mudar a data: `reagendar_publicacao`. Para desistir: `cancelar_publicacao` (o vídeo fica privado).
5. Mostre a fila com `listar_publicacoes`: título, canal, data e status.

## Avisos importantes
- Projetos do Google Cloud sem a auditoria do YouTube só conseguem enviar vídeos privados.
  - Se um vídeo continuar privado depois do horário, explique isso à pessoa.
  - O caminho é pedir a auditoria ou publicar pelo YouTube Studio.
- O Google libera 100 uploads por dia por projeto. O que passar fica para o dia seguinte.

## Verificação
- A publicação aparece com `status: agendado` e `youtube_id` depois que o app enviar.
