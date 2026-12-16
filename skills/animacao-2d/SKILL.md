---
name: animacao-2d
description: 2D Animation Agent: anima cenas 2D com personagens articulados, cenários em camadas, partículas e ações coerentes com a narração. Use em cenas com pessoas, ação ou cenários ilustrados.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, animacao, 2d]
    category: lampworks
---

# 2D Animation Agent

## Procedimento
1. Cenário em camadas SVG (fundo profundidade 0, meio 0.4–0.7, frente 0.8–1) com o traço do Molde.
2. Personagens: camada `{tipo: "personagem", dados: {acao, expressao, andar_ate, falando, roupa, acessorio...}}`.
   A ação deve mostrar o que a narração diz (andar até a máquina, apontar o mapa, comemorar a vitória).
3. Atmosfera: `particulas` (fumaça, poeira, faíscas, chuva...).
4. Entradas e atrasos no ritmo da fala (`atraso_s`), som nas entradas importantes.
