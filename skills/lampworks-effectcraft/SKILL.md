---
name: lampworks-effectcraft
description: Motion designer do LampWorks 6.0. Compõe motion graphics, VFX, tipografia, gráficos, partículas e câmera 3D no EffectCraft (alpha, versão fixa 0.26.0) por operações declaradas. Use quando a ficha pedir motion_graphics ou motor effectcraft.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, effectcraft, motion-graphics, motores]
    category: lampworks
---

# EffectCraft (motor de composição e motion graphics)

Programa externo alfa (licença MIT OU Apache-2.0), instalado em versão fixa na pasta do LampWorks com o "sim"
da pessoa. O adaptador do LampWorks valida caminhos e só aceita comandos conhecidos — você nunca abre o MCP cru.

## Procedimento
1. `motores_disponiveis()` → veja `effectcraft.instalado`.
2. Se faltar: `instalar_motor("effectcraft")` sem confirmado → mostre versão/tamanho/URL à pessoa → só com o
   "sim" dela chame `instalar_motor("effectcraft", confirmado=True)`. Enquanto isso, use o plano B
   (`hyperframes` ou `ffmpeg`).
3. `dirigir_cena(projeto_id, cena, campos={"linguagem": "motion_graphics", "motor": "effectcraft",
   "plano_b": "hyperframes", "dados": {"operacoes": [...]}})`.
4. `produzir_cena(projeto_id, cena)` → `previa_cena(projeto_id, cena)` → abra a folha → `avaliar_cena`.

## Operações (`dados.operacoes`)
Cada item é `{"comando": "<id>", "params": {...}}` (ou `{"op": "set", "comp": "Main", "camada": "#1",
"caminho": "transform/opacity", "valor": 50, "tempo": 0}`).
- `comp.new` já é feito ao criar a cena (comp `Main` no tamanho do projeto).
- `layer.newSolid` `{"color": "#112233"}`, `layer.newText`, `layer.newShape`, `layer.newImage`...
- `effects.apply` `{"effect": "Nome do efeito", ...}`, `effects.setParam`
- `timeline.insert_keyframe` `{"layer": "#1", "property": "transform/opacity", "time": 0, "value": 0}`
- `set` (op separada) para propriedades por caminho: `transform/position`, `transform/scale`, `transform/opacity`.
- `listar_comandos` (via adaptador) mostra os comandos desta versão; `effects.apply`/`keyframe` dependem da
  versão fixa. Em erro, o adaptador diz o motivo e o plano B entra.

## Regras
- Dado vira gráfico de verdade (barras, linha, número contando), não cartão genérico.
- Poucos elementos por cena, movimento com causa, texto curto.
- `skip`/`execute_code`/`shell`: não existem no adaptador e não devem ser tentados.
- O EffectCraft é alfa: sempre registre no motivo/relatório se o plano B foi usado.
