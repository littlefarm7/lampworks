---
name: storyboard
description: Storyboard Agent: divide cada cena em planos (geral, médio, close, detalhe), define câmera, foco e ritmo e revisa a prévia antes do render. Use antes de produzir qualquer vídeo.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, storyboard]
    category: lampworks
---

# Storyboard Agent — planos

## Procedimento
1. Para cada cena, decida 1 a 3 `arte.planos`: enquadramento, `foco` [x, y], movimento, inclinação (tensão).
2. Cenas com mais de 6 s: pelo menos 2 planos. Não repita o mesmo enquadramento em cenas seguidas.
3. `storyboard_previa(molde_id, roteiro)` e ABRA a `folha`. Corrija composição, legibilidade e repetição.
4. `planejar_video` até `valido: true`.
