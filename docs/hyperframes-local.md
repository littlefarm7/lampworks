# HyperFrames 100% local (sem login)

O LampWorks usa o [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0) como motor de vídeo em HTML:
o agente escreve páginas animadas com GSAP e o HyperFrames renderiza quadro a quadro num Chrome sem tela, montando o
MP4 com o FFmpeg. Tudo roda no seu computador.

## O que o LampWorks garante

| Regra | Como |
|---|---|
| Sem conta da HeyGen | `auth`, `billing`, `usage`, `cloud`, `lambda`, `cloudrun`, `share`, `publish`, `events`, `feedback`, `reverse`, `templates` (Pro)... são recusados antes de chegar no programa |
| Sem chaves | O ambiente do HyperFrames não recebe `HEYGEN_*`, `HYPERFRAMES_API_KEY`, `GEMINI_API_KEY`, `FIGMA_TOKEN`; a configuração fica numa pasta isolada (nenhum login salvo é lido) |
| Sem telemetria | `HYPERFRAMES_NO_TELEMETRY=1` e `DO_NOT_TRACK=1` (o código do HyperFrames trata isso como desligado) e `telemetryEnabled: false` no arquivo de configuração |
| Sem atualização ou instalação automática | `HYPERFRAMES_NO_UPDATE_CHECK`, `HYPERFRAMES_NO_AUTO_INSTALL`, `HYPERFRAMES_NO_OPTIONAL_INSTALL` |
| Projeto sem internet | O HTML não pode buscar nada de fora (http/https, `fetch`, WebSocket). O GSAP de CDN é trocado pelo arquivo local; as fontes do LampWorks vão para `assets/fonts/` |
| Local | Node.js, Chrome/Chromium e FFmpeg do computador. Versões fixas (hyperframes 0.10.46, gsap 3.15.1) numa pasta do LampWorks |

Recursos do HyperFrames que dependem de conta ou de serviço pago (nuvem, compartilhar, modelos da HeyGen, avatares,
TTS e música da HeyGen) **não estão disponíveis sem login**. No lugar deles, o LampWorks entrega: narração Piper/Edge
grátis com tempo de cada palavra, trilha original sintetizada, efeitos sonoros, e volume final em -14 LUFS.

Na prévia (Studio local), botões como **Share** e **Make editing easier** são da conta da HeyGen: não precisam ser usados.

## Instalar

1. Node.js 22.19 ou mais novo ([nodejs.org](https://nodejs.org)) e Google Chrome (ou Chromium).
2. `lampworks hyperframes instalar` (ou peça ao Hermes: "instale o HyperFrames local"). Baixa do npm uma vez.
3. `lampworks hyperframes status` deve dizer **Pronto**.

## Como o Hermes usa (ferramentas MCP)

`hyperframes_status` → `hyperframes_guia` → `hyperframes_criar_projeto` → `hyperframes_narracao` /
`hyperframes_trilha` / `hyperframes_efeito` → `hyperframes_escrever_arquivo` → `hyperframes_verificar` →
`hyperframes_quadros` (olhar) → `hyperframes_preview` (opcional, http://127.0.0.1) → `hyperframes_renderizar`.

## Teste de aceitação feito

Os 3 vídeos de exemplo (promo 16:9, explicativo narrado com legenda, vertical 9:16) foram criados, conferidos,
visualizados no Studio local e renderizados pelo servidor MCP do LampWorks **sem rede** (namespace de rede sem acesso
externo, só 127.0.0.1) e sem nenhuma conta ou chave da HeyGen.
