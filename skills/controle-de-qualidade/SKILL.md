---
name: controle-de-qualidade
description: Quality Control Agent: confere o vídeo pronto com quadros reais, registra a avaliação e pede correções de cenas. Use depois de toda produção, antes de agendar.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, qualidade]
    category: lampworks
---

# Quality Control Agent

## Procedimento
1. `relatorio_producao(id)`: leia a checagem técnica, de áudio e visual.
2. `amostrar_quadros(id)` e ABRA a folha de contato. Veja: cena que não mostra a narração, texto ilegível,
   repetição, composição ruim, personagem cortado.
3. `avaliar_video(id, nota, aprovado, problemas, evidencias)` com os segundos que você olhou.
4. Reprovou: `corrigir_cena(id, cena, {...})` para cada problema e repita até aprovar.
5. Veja também `pedidos_de_alteracao` (cenas rejeitadas pela pessoa no Estúdio).
## Regras
- Nunca diga que ficou bom sem ter olhado os quadros. MP4 pronto não é vídeo aprovado.
