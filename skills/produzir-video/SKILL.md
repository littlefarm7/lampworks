---
name: produzir-video
description: Produz vídeos completos (roteiro, voz, edição, legendas, thumbnail e metadados) com o LampWorks a partir de ideias prontas ou temas. Use quando pedirem para produzir, fazer ou gerar vídeos de um canal.
version: 1.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, video]
    category: lampworks
---

# Produzir vídeos com o LampWorks

## Quando usar
- "Produz 2 vídeos do canal X", "faz um vídeo sobre polvos para o Fatos Incríveis".

## Procedimento
1. Ache o Molde com `listar_moldes`. Para ideias prontas, use `listar_ideias` (status `pronta`).
2. Chame `produzir_videos` com `ideia_ids` ou com `temas` + `molde_id`.
   - A primeira resposta traz `precisa_confirmar` e o custo estimado.
   - Diga o custo à pessoa e só confirme (`confirmado=true`) depois do "sim".
   - Para testar sem gastar nada: `demo=true`.
3. A produção leva alguns minutos por vídeo. Acompanhe com `ver_video(id)` a cada 1 ou 2 minutos.
   - O campo `etapa` mostra em que parte está (Roteiro, Voz, Montagem…).
4. Quando o `status` for `pronto`, informe:
   - os 3 títulos sugeridos;
   - a duração;
   - o custo real (`custo_brl`);
   - o caminho do arquivo (`arquivo_video`).
5. Se o `status` for `erro`, mostre o campo `erro`. Não tente contornar a checagem final.

## Regras
- Nunca peça chaves de API no chat. Se faltar uma chave, peça para colar em Configurações no app.
- Em tarefa agendada, a aprovação vale só até o limite de gasto escrito no texto da tarefa.

## Verificação
- `ver_video` com `status: pronto` e `checagem.ok: true`.
