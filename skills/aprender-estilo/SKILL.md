---
name: aprender-estilo
description: Style Learner: aprende estilo visual e estrutura narrativa de vídeos de referência e transforma em Moldes e estruturas executáveis. Use quando mandarem um vídeo de referência ou pedirem 'faz no estilo deste canal'.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, estilo, molde]
    category: lampworks
---

# Style Learner — estilo e estrutura

## Estilo visual (Molde)
1. `analisar_video_referencia(caminho)` → medidas reais: cortes, ritmo, câmera, transições, luz, cor, volume.
2. Olhe os `quadros` e escreva `producao.linguagem_visual` (traço, cores, câmera, tipografia, ritmo).
3. `criar_molde_da_analise(analise_id, campos)` ou `atualizar_molde`. Cada mudança vira versão (`versoes_molde`).
4. Para misturar: `combinar_moldes(base_id, estilo_de_id)` (conteúdo de um, estilo do outro).

## Estrutura narrativa
1. `estrutura_de_referencia(analise_id)` → trechos com tempos e batidas sugeridas.
2. Confira e ajuste as batidas (nome, início e fim em %, objetivo, técnica). Analise 2 ou mais vídeos se puder.
3. `salvar_estrutura(nome, batidas, fontes)` e ligue no Molde: `atualizar_molde(id, {"producao": {"estrutura_id": N}})`.

## Regras
- Aprenda forma e técnica. Nunca copie filmagens, personagens, músicas ou textos da referência.
