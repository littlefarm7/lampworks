---
name: engenharia-reversa
description: Reverse Engineering Agent (com Frame Analysis e Audio Analysis): estuda um vídeo de referência quadro a quadro e pelo áudio, reconstrói a timeline e a metodologia de produção. Use quando mandarem um vídeo e pedirem "aprenda como isso foi feito" ou "faça igual a este estilo".
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, engenharia-reversa, analise, referencia]
    category: lampworks
---

# Reverse Engineering Agent

## Procedimento
1. `buscar_conhecimento(<tema/estilo>)` e `listar_estudos` — não repita um estudo que já existe.
2. `estudar_referencia(caminho, titulo, origem, nicho)` → decomposição (planos, transições, câmera, movimento,
   cor, luz, texto por OCR), áudio (BPM, batidas, pausas, efeitos prováveis, tensão, sincronia dos cortes),
   fala com tempos e `timeline_medida`.
3. Olhe a `folha_quadros`, os `quadros` (com o tempo de cada um) e o `espectrograma`. Os números são medidos;
   as `hipotese_tecnica` são palpites. Confirme ou corrija pelo que você VÊ.
4. `registrar_timeline(estudo_id, segmentos)` → [{inicio_s, fim_s, elemento, tecnica, evidencia, confianca}].
   Evidência = nome do quadro + tempo ou medida. Não invente acontecimentos.
5. Para cada técnica: `listar_capacidades` — existe capacidade validada? Se não, pesquise (skill
   `pesquisa-de-producao`) e marque como lacuna.
6. `registrar_metodologia(estudo_id, {resumo, tecnicas[...], narrativa, audio, lacunas})`.
7. `registrar_conhecimento(tipo="referencia", ...)` com o resumo e as fontes (URL de origem do vídeo).

## Regras
- Não afirme qual programa o criador usou: sem evidência, descreva uma implementação equivalente.
- Não mande centenas de quadros ao modelo: use os quadros escolhidos (amostragem adaptativa).
- Aprenda a forma. Nunca copie roteiro, personagens protegidos, música ou assets da referência.
