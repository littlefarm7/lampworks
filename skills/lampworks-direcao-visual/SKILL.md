---
name: lampworks-direcao-visual
description: Diretor visual do LampWorks 6.0. Antes de produzir, escreve a ficha de direção visual de cada cena (linguagem, o que o espectador precisa ver, câmera, luz, movimento real, motor escolhido e plano B). O padrão deixa de ser SVG.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, direcao-visual, motores, roteiro]
    category: lampworks
---

# Direção visual por cena (6.0)

Você decide **como** cada cena é feita; os motores fazem. O LampWorks deixou de desenhar SVG por padrão.

## Regras
- **Assunto real** (pessoa, lugar, objeto, animal, evento) → `arquivo` (filmagem/foto com licença) ou
  `reconstrucao_3d` (Blender). Nunca formas genéricas no lugar do objeto.
- **Dado, número, comparação** → `motion_graphics` (EffectCraft; plano B HyperFrames).
- **Conceito abstrato** → `motion_graphics` ou `reconstrucao_3d`. Arquivo só quando mostra o assunto de verdade.
- **Desenho/ilustração** de verdade → `animacao_2d` (AniCraft).
- Toda ficha diz o **motor** escolhido e um **plano B** diferente. Sem o motor principal instalado, o plano B
  entra sozinho e fica registrado no relatório da cena.
- `busca` é sempre EM INGLÊS (banco de mídia/ativos 3D acha mais).

## Procedimento
1. `motores_disponiveis()` → veja o que está instalado (arquivo, ativos3d, blender, effectcraft, anicraft,
   filmcraft, ffmpeg, hyperframes).
2. `instrucoes_roteiro(molde_id, tema)` → leia `direcao_visual` e `formato_roteiro`.
3. Para cada cena, escreva a ficha (`objetivo`, `o_que_ver`, `linguagem`, `camera`, `movimento`, `luz`,
   `paleta`, `duracao_s`, `som`, `motor`, `plano_b`, `busca`, `texto`, `dados`) em `cenas[].direcao`.
4. `projeto_de_roteiro(roteiro, titulo, formato, fps)` ou `criar_projeto_audiovisual` + `dirigir_cena(...)`.
   O `dirigir_cena` já avisa se o motor falta e qual plano B será usado.
5. Só então produza: `produzir_cena` / `produzir_projeto`, abra `previa_cena` (folha de quadros) e avalie com
   `avaliar_cena` (veja a skill `lampworks-qa-visual`).
6. Reprovou? `reconstruir_cena(projeto_id, cena, linguagem=..., motor=..., motivo=...)`: outra técnica/motor,
   versão nova, a anterior nunca é apagada.

## Dados por motor (`dados`)
- `blender`: `{"cena_3d": {...objetos/ambiente/luzes/camera...}}`
- `effectcraft`: `{"operacoes": [{"comando": "layer.newSolid", "params": {...}}, ...]}`
- `anicraft`: `{"operacoes": [{"comando": "draw.rect", "params": {...}}, ...]}`
- `arquivo`: `{"preferir_video": true, "tipo_midia": "video"}` (opcional)
- `hyperframes`: `{"html": "<html>...</html>"}` ou `operacoes` (escrever_arquivo/copiar_midia)
- `ffmpeg` (reserva): `{"midia": "assets/..."}`; sem mídia gera um cartão com o texto (último caso).

## Exemplo de ficha
```json
{
  "objetivo": "mostrar o tamanho real de uma baleia-azul",
  "o_que_ver": "mergulhador ao lado de uma baleia-azul de verdade, no oceano",
  "linguagem": "arquivo", "camera": "plano aberto, descendo devagar",
  "movimento": "a baleia nadando e o mergulhador se movendo na água",
  "luz": "luz do sol entrando pela superfície",
  "paleta": ["#0b3d5c", "#9fd3e8", "#ffffff"],
  "duracao_s": 4.5, "som": "ambiente de oceano",
  "motor": "arquivo", "plano_b": "ffmpeg",
  "busca": "blue whale diver underwater", "texto": "", "dados": {}
}
```
