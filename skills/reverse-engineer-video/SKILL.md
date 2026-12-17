---
name: reverse-engineer-video
description: Estuda um vídeo de referência quadro a quadro e entrega a ESTRUTURA DE EDIÇÃO medida (pulso, gancho, mapa de batidas, transições, câmera e curva, texto, som nos cortes, cor). O vídeo novo copia a estrutura e a linguagem, com história, falas, imagens e música novas. Use sempre que houver uma referência ou um "faz no estilo de".
version: 5.0.0
metadata:
  hermes:
    tags: [lampworks, referencia, engenharia-reversa, edicao, estilo]
    category: lampworks
---

# reverse-engineer-video (LampWorks)

O produto é a LINGUAGEM, não o vídeo. Copie ritmo, ordem dos planos, transições, câmera, curva, texto na tela,
cor e a relação imagem-som. Nunca copie o conteúdo: falas, imagens, música, personagens, logos.

Método adaptado de: reverse-engineer-video (Bajanpunkw, MIT), reverse-engineer-video do simcraft
(dotslashsimran, MIT) e referências do HyperFrames (HeyGen, Apache-2.0). Licenças nesta pasta.

## Etapas (🛑 = mostre à pessoa e espere o OK quando ela quiser acompanhar)
1. **Estudar**: `estudar_video(arquivo, origem, nicho)` e espere `pronto` (quadros, cortes, câmera, OCR, áudio, fala).
   Só vídeos que a pessoa tem direito de estudar.
2. **Medir a estrutura**: `estrutura_de_edicao(estudo_id)`. Leia a ficha inteira:
   - pulso: cortes por minuto, plano mediano (25%/75%), plano mais longo, palavras por minuto;
   - gancho: primeiro corte, cortes nos 2 s, texto e som no quadro 1, movimento do começo contra o resto;
   - mapa de batidas: cada plano com papel (gancho, desenvolvimento, virada, fecho), transição, câmera, curva, texto.
3. **Confirmar com os olhos**: abra `folha_quadros` do estudo e os quadros dos cortes. Medida que não bate com o
   que você vê, anote como "aproximado" (o corte por cor pode errar dissolve longo).
4. **Ficha de estilo** (🛑): 3–5 traços "reconhecíveis em 1 segundo"; paleta em HEX; tipografia (fonte livre mais
   parecida, tamanho em % da altura); câmera; transições; som. Grave com `receita_de_estudo`.
5. **História nova** (🛑): `instrucoes_roteiro(molde_id, tema)` traz `estrutura_de_edicao.slots`. Escreva uma
   história NOVA que preencha os mesmos papéis nos mesmos tempos (o gancho cabe no slot do gancho; a virada no slot
   da virada). Nada de frase, imagem ou música da referência.
6. **Roteiro de edição**: um momento por slot (mais punch-ins dentro dos slots longos), com a transição, a câmera,
   a curva e o texto que o slot pede. O Editor do LampWorks completa o que faltar com as metas medidas.
7. **Produzir e conferir**: `produzir_com_roteiro` → `qa_do_video(video_id, estudo_id)` (compara ritmo e cor com a
   referência) → abra as folhas.
8. **Crítico cego** (antes de mostrar): `critica_cega(video_id, estudo_id)`; um agente de contexto limpo julga
   os pares sem saber qual é qual; `registrar_critica`. PASSA (média ≥ 7, nenhum eixo < 5) / CONSERTAR / PARAR.
   CONSERTAR: defeitos primeiro, depois as 2–3 maiores diferenças de estilo; no máximo 3 rodadas.
   PARAR: troque a base (arte, paleta, motor); consertos pequenos não salvam.
9. **Lições**: o que a pessoa corrigir vira regra (`registrar_conhecimento`), com data e o que resolveu.

## Regras
- Formato e qps seguem o destino (Short 1080×1920 até 60 s), não a referência.
- A referência mostra o estilo; o ritmo de canais antigos e enormes não é meta de ritmo para um canal novo.
- Nunca diga "ficou igual" sem a folha de comparação e o veredito do crítico.
- O agente não ouve: descreva o som em palavras e diga que foi medido, não ouvido.
