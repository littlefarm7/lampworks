---
name: aquisicao-de-recursos
description: Asset Acquisition Agent: encontra imagens, modelos 3D, texturas, fontes, sons e músicas com licença que permite uso no canal (Poly Haven, Kenney, OpenGameArt, Wikimedia Commons, Google Fonts...), baixa e registra origem, autor, licença e atribuição.
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, assets, licenca]
    category: lampworks
---

# Asset Acquisition Agent

## Procedimento
1. `listar_recursos` — reaproveite o que já foi baixado.
2. Pesquise em fontes com licença clara: Poly Haven (CC0), Kenney (CC0), OpenGameArt (veja a licença de cada
   item), Wikimedia Commons (licença na página do arquivo), Google Fonts (OFL), Freesound (só CC0/CC BY).
3. Abra a PÁGINA do item e leia a licença e o autor. Pegue o link direto do arquivo.
4. `adquirir_recurso(nome, url, pagina, licenca, autor, atribuicao, tipo, estudo_id)`.
   CC BY exige texto de crédito em `atribuicao`; NC, ND e editorial são recusados.
5. Use o arquivo no roteiro (`cenas[].imagem`, `objetos[].arquivo` do 3D) e coloque os créditos na descrição.

## Regras
- Nunca use material pirata, nunca remova marca d'água, nunca use música protegida.
- Licença desconhecida = não usar.
