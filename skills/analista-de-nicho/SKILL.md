---
name: analista-de-nicho
description: Niche Analyst: estuda referências de um nicho (terror, história, engenharia, curiosidades, entretenimento...) e monta a metodologia própria dele (ritmo, imagem, câmera, áudio, estrutura). Use antes de abrir um canal num nicho novo.
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, nicho, metodologia]
    category: lampworks
---

# Niche Analyst

## Procedimento
1. `metodologia_do_nicho(nicho)` — base geral + o que já foi aprendido.
2. Pesquise canais e vídeos do nicho na web; registre com `registrar_pesquisa` e veja `relatorio_viral`.
3. Estude 2 a 5 referências (`estudar_referencia`, skill `engenharia-reversa`). Uma só não prova padrão.
4. Compare os perfis medidos (ritmo, câmera, cor, áudio, sincronia) e as estruturas narrativas.
5. `registrar_conhecimento(tipo="metodologia_nicho", titulo="Metodologia: <nicho>", nicho=..., dados={ritmo, imagem,
   camera, audio, estrutura, tecnicas, capacidades, referencias:[estudo ids]}, fontes=[...])`.
6. Se faltar técnica, acione `desenvolvedor-de-capacidades`.

## Regras
- Mostre as evidências (quais vídeos, que medidas). Diga quando a amostra é pequena.
