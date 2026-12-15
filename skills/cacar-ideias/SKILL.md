---
name: cacar-ideias
description: Caça vídeos virais (outliers) num nicho do YouTube com o LampWorks e transforma os melhores em ideias novas para um canal. Use quando pedirem ideias, temas ou "o que está viralizando" num nicho ou canal.
version: 1.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, ideias]
    category: lampworks
---

# Caçar ideias com o LampWorks

Usa as ferramentas do servidor MCP `lampworks`.

## Quando usar
- "Me dá ideias para o canal X", "o que está viralizando em curiosidades?", tarefas agendadas de caça diária.

## Procedimento
1. Se a pessoa citou um canal, chame `listar_moldes` e pegue o `id`, o `nicho` e o `idioma` do Molde.
2. Chame `cacar_ideias` com o nicho e o idioma (formato `shorts` se o Molde for `short`, senão `longos`).
   - Isso gasta cota do YouTube (grátis). O mesmo nicho em 24 h vem do cache.
3. Mostre os 5 melhores: título, canal, multiplicador (ex.: 12x), views e idade.
4. Para os vídeos escolhidos, chame `gerar_angulos(video_id)`.
   - Custa centavos. A primeira chamada devolve `precisa_confirmar`: diga o custo e peça um "sim".
   - Só então chame de novo com `confirmado=true`.
5. Guarde as ideias escolhidas com `guardar_ideia(angulo_id, molde_id)`. Elas ficam "prontas" para produzir.

## Regras
- Os vídeos virais servem só de inspiração de tema e ângulo. Nunca copie título, roteiro ou imagens.
- Em tarefa agendada, a aprovação vale só se o texto da tarefa disser o limite de gasto (ex.: "até R$ 1 por dia").

## Verificação
- `listar_ideias` mostra as novas ideias com `status: pronta` e o `molde_id` certo.
