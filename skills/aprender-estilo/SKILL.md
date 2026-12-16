---
name: aprender-estilo
description: Style Learner: aprende estilo visual e estrutura narrativa de vídeos de referência e transforma em Moldes e estruturas executáveis. Use quando mandarem um vídeo de referência ou pedirem 'faz no estilo deste canal'.
version: 4.0.0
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

## Estilo a partir de um estudo (4.0)
1. `estudar_referencia` (skill `engenharia-reversa`) → timeline confirmada e metodologia.
2. Molde executável: `criar_molde_da_analise` ou `criar_molde`, depois `atualizar_molde(id, {"producao": {
   "capacidades": [...], "referencia_estudo_id": N, "referencia_lock": true|false, "aprovado": false,
   "limitacoes": "...", "linguagem_visual": "..."}})`. Sem capacidade funcional, não é Molde: é descrição.
3. Produza uma demo curta, `comparar_com_referencia(video_id, estudo_id)` e mostre as notas medidas.
4. `ligar_ao_estudo(estudo_id, molde_id=..., producao_id=...)`. A pessoa aprova o Molde no Lab.
