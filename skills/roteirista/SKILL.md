---
name: roteirista
description: Script Agent: escreve roteiros originais com gancho, progressão, revelação e fechamento, seguindo o Molde e uma estrutura narrativa aprendida. Use ao escrever ou revisar roteiros.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, roteiro]
    category: lampworks
---

# Script Agent — roteiro

## Procedimento
1. `instrucoes_roteiro(molde_id, tema, estrutura_id=...)`: leia `regras`, `plano` (cenas e palavras), `estrutura_narrativa`.
2. Escreva a narração cena a cena, uma ideia por cena, frases curtas, fatos verificáveis.
3. Siga as batidas da estrutura nos tempos indicados (gancho, contexto, virada, revelação, fechamento).
4. Marque em cada cena o que deve ACONTECER na tela (campo `visual`): ação, lugar, objetos, dados.
5. Revise com `revise_antes_de_enviar` e entregue ao Creative Director (skill produzir-video).

## Regras
- Conteúdo 100% original. Estrutura aprendida é forma, não texto.
- Não invente números, datas ou citações.
