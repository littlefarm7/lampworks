---
name: hyperframes-local
description: Motion Designer (HyperFrames local): cria vídeos em HTML animado com GSAP e renderiza em MP4 no próprio computador pelo LampWorks, sem conta da HeyGen, sem nuvem e sem créditos. Use para motion graphics, tipografia cinética, infográficos, promos, aberturas e vídeos verticais.
version: 4.1.0
metadata:
  hermes:
    tags: [lampworks, hyperframes, motion, html, gsap, local]
    category: lampworks
---

# HyperFrames local (via LampWorks)

## Regras que não mudam
- Só o modo local. NUNCA rode `hyperframes auth login`, `cloud`, `share`, `publish`, `usage`, `events` nem peça chave
  da HeyGen. O LampWorks bloqueia esses comandos; se algo precisar de conta, diga que aquele recurso não existe sem login
  e use uma alternativa local.
- Opere SÓ pelas ferramentas `hyperframes_*` do LampWorks (não rode o `npx hyperframes` direto).
- O HTML não busca nada na internet: GSAP em `assets/vendor/gsap.min.js`, fontes em `assets/fonts/` via `@font-face`.
- Som: `hyperframes_narracao` (Piper/Edge grátis), `hyperframes_trilha` (trilha original), `hyperframes_efeito`.

## Fluxo
1. `hyperframes_status`. Faltou algo? `hyperframes_instalar` (mostre o pedido à pessoa; confirme só com o "sim").
2. `hyperframes_guia` (contrato do HTML) e `hyperframes_criar_projeto(projeto, largura, altura)`.
3. Sons primeiro (a duração da narração define a do vídeo).
4. `hyperframes_escrever_arquivo(projeto, "index.html", html)`; cenas longas em `compositions/<cena>.html`.
5. `hyperframes_verificar` → corrija erros; `hyperframes_quadros` → OLHE a folha e corrija o que estiver feio.
6. `hyperframes_preview` (opcional, link local) e `hyperframes_renderizar` → MP4.
7. Registre o que aprendeu com `registrar_conhecimento` (tipo "tecnica").

## Boas práticas
- 1920×1080 a 30 qps (vertical: 1080×1920). Texto dentro da área segura; legenda embaixo, 80% da largura.
- Cada movimento com motivo; easing `power3.out`/`expo.out` nas entradas, segure o quadro final ~0,5 s.
- Legendas: use os tempos de palavra da narração para acender palavra por palavra.
