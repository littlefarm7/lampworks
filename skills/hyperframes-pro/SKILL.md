---
name: hyperframes-pro
description: Motion design de nível profissional no HyperFrames LOCAL do LampWorks. Regras medidas de câmera, curvas, transições com motivo, tipografia cinética, legendas, som e revisão de filme. Use em TODO vídeo: o HyperFrames é o motor padrão da produção.
version: 5.0.0
metadata:
  hermes:
    tags: [lampworks, hyperframes, motion, gsap, edicao, tipografia, som]
    category: lampworks
---

# HyperFrames profissional (local, sem conta)

Base: as referências oficiais do HyperFrames (HeyGen, Apache-2.0), em `referencias/`, com os ajustes do
LampWorks abaixo. Os números (tempos, curvas, tamanhos) foram medidos em filmes de motion design profissionais.

## Ajustes do LampWorks (valem sobre o texto das referências)
- Só local. Nunca `auth`, `cloud`, `share`, `publish`, `usage`, `events`, `billing` nem nada que peça conta,
  crédito ou envie dados. Onde a referência diz "HeyGen" ou "media-use" para voz, música ou efeito, use o
  LampWorks: narração Piper/Edge, trilha original e efeitos (`hyperframes_narracao`, `hyperframes_trilha`,
  `hyperframes_efeito`) ou deixe a produção do LampWorks mixar.
- A produção normal (`produzir_com_roteiro`) já monta o projeto HyperFrames sozinha a partir do roteiro de
  edição. Use as ferramentas `hyperframes_*` para peças feitas à mão (promo, abertura, vinheta, gráfico).
- Cor final, grão e vinheta vão no acabamento do LampWorks (look do Molde ou cor medida), não em filtro CSS.

## O que ler
| Pedido | Leia |
|---|---|
| Câmera, curvas, títulos, cortes, punch-in, segurar | `referencias/motion.md` |
| Legendas | `referencias/captions.md` |
| Som (trilha, efeitos, níveis) | `referencias/sound.md` |
| Revisar o filme antes de entregar | `referencias/review.md` |
| Transformar adjetivos em números; proibidos | `referencias/spec.md` |
| História e cara de vídeo gerado | `referencias/story.md` |
| Explicativo / Short vertical / dados / personagem | `referencias/tipos/*.md` |
| Estilo de outro filme num tema novo | `referencias/look.md` |
| Contrato do HTML | `referencias/format.md`, `referencias/runtimes.md` |

## As 12 regras que mais mudam a qualidade
1. Chegada com cauda longa (`expo.out`, `power4.out`); câmera `power2.inOut`; saída e zoom através `power3.in`.
   A mesma curva em tudo é a cara de vídeo gerado.
2. Saída 40–50% mais curta que a entrada. O próximo elemento começa quando o anterior está 30–50% feito.
3. Título pousou = parado. O movimento passa para o próximo elemento, a câmera ou o fundo.
4. Texto a ler: 0,5 s + 0,3 s por palavra; o último do filme, 2 s ou mais.
5. Título: 4–9% da altura do quadro; uma palavra de destaque na cor de acento, com sentido.
6. 3–5 tipos de transição no filme, cada uma causada por algo na tela; no máximo 1/3 de cortes secos entre ideias.
7. Corte no quadro mais rápido de um movimento, com a mesma direção dos dois lados.
8. Short: planos de 1–2 s, uma batida nova a cada 2–4 s, quadro 0 já é o gancho.
9. Área segura do Shorts: y 288–1248, x 48–888 (1080×1920). Legenda com a base em y ≤ 1248.
10. Efeitos poucos e exatos; alterne 2–3 versões do mesmo som; o transiente cai 1 quadro depois da imagem.
11. Mixagem: trilha sob a voz bem baixa, nada estoura (pico ≤ −1 dBTP), −14 LUFS para redes.
12. Proibido por padrão: fundo escuro vazio com coisinhas no meio, brilho/partículas de enfeite, gradiente roxo,
    três cartões lado a lado, tudo centralizado e entrando igual, texto que continua se mexendo depois de pousar.

## Revisão (sempre)
`qa_do_video` → abra as 3 folhas (momentos, cortes, celular 360 px). Descreva cada quadro como um estranho;
o que precisar de explicação é P0. Notas no formato `t=4.2s · onde · problema → mudança · o que fica`.
Corrija P0 e os P1 que valem; olhe de novo só o que mudou. Nunca dê nota de 0 a 10 ao filme.
