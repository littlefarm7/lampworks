# Copiar tudo de um vídeo e buscar mídia em vários lugares (5.1)

## Copiar tudo, menos as palavras
Na aba **Ideias**, cada vídeo encontrado aparece com o player (youtube-nocookie). Em cada um há
**"Copiar tudo deste vídeo"**:

1. Envie o arquivo do vídeo (o mesmo que você assistiu). O LampWorks estuda: cortes, ritmo, gancho, mapa de batidas,
   transições, câmera, texto na tela, som em cada corte, paleta e cor.
2. No estudo pronto (Lab), clique em **Copiar tudo** → nasce um Molde que copia: duração, formato, paleta, cor medida,
   curva de câmera, ritmo, caixa alta, estrutura de edição e trava de referência (`referencia_lock`).
3. Na produção, o Editor segue a linha do tempo da referência **plano por plano**: mesma duração de cada plano
   (em segundos reais), mesmas transições, som nos mesmos cortes (pop, clique, swoosh, whoosh), título de cada cena
   no primeiro quadro da cena, texto nunca atravessando um corte.
4. A aba Ideias escreve ângulos que copiam tema, história e estrutura de edição, e mostram o que muda.

**O que nunca é copiado:** as palavras da narração, imagens, música e a voz do criador. O texto é sempre novo.
Copiar falas ou mídia de outro canal leva a desmonetização por conteúdo reutilizado e a strikes de direitos autorais.

## Mídia de vários lugares (APIs oficiais)
Quando Pexels e Pixabay não têm resultado (ou não têm chave), o LampWorks busca em bancos abertos:

| Fonte | Tipo | Licenças aceitas |
|---|---|---|
| Openverse | imagem, áudio | CC0, domínio público, CC BY, CC BY-SA |
| Wikimedia Commons | imagem, vídeo | CC0, domínio público, CC BY, CC BY-SA |
| NASA Images | imagem, vídeo | domínio público (NASA) |
| The Met | imagem | CC0 (a API às vezes responde 410) |
| Pexels / Pixabay | imagem, vídeo | licença própria (com chave) |

- NC (não comercial) e ND (sem derivações) ficam de fora.
- Cada arquivo baixado leva um `.json` ao lado com autor, licença e link. O crédito entra sozinho na descrição
  ("Imagens e vídeos: ...").
- O resultado é ordenado por resolução, orientação certa (vertical no Shorts) e licença sem crédito obrigatório.
- Ferramentas MCP: `buscar_midia`, `baixar_midia`.

## Navegador (referências e inserts)
`navegador_ver(url)` abre uma página no Chrome embutido, sem tela, com perfil temporário: devolve captura, título,
texto e links. Só abre http(s) públicos (bloqueia endereços locais e da rede interna). Serve para o agente olhar
referências e achar a página da mídia; o download continua pelas APIs com licença.

## Efeitos sonoros reais
Whoosh, swoosh, impacto, pop, riser e clique vêm de gravações **CC0** (Freesound, via Openverse): 3 takes por efeito,
cortados, normalizados e alternados (o mesmo take não repete em seguida). Sem internet, usa o som sintetizado.

## Skills novas
- 8 skills oficiais do GSAP (`gsap-*`, MIT) e 15 de motion design (`mg-*`, MIT), embutidas.
- Catálogo com 39 skills baixáveis por projeto (commit fixo, cada arquivo conferido por SHA-256): vidmoat,
  video-use, earshot, ffmpeg, zaddy, product-video, claude-motion-design, Anthropic e outras.
- Remotion e real-sfx não têm licença de redistribuição no repositório: são baixadas do original, na sua máquina.
  A Remotion pede licença paga para empresas com 4 pessoas ou mais.

## Ajustes (.env)
- `LAMPWORKS_BUSCA_ABERTA=0`: não busca nos bancos abertos.
- `LAMPWORKS_SFX_REAIS=0`: usa só efeitos sintetizados.
- `LAMPWORKS_CONTATO=seu@email`: contato no cabeçalho das buscas (opcional; sem ele, o cabeçalho é genérico).

## Legibilidade
- Fundo de papel liso (creme, branco): texto em tinta escura sem caixa, com a cor de acento escurecida até 4,5:1.
- Fundo que muda (arte animada, foto, número na tela): caixa escura opaca. O LampWorks olha 4 quadros de cada clipe
  e todos os planos atrás da legenda antes de escolher.

## Limites
- O navegador não foi testado no ambiente de nuvem onde o app foi feito (o certificado do proxy não é aceito
  pelo Chrome); no seu computador ele funciona direto.
- A API do The Met responde 410 com frequência; o Commons limita pedidos (429). O LampWorks pula a fonte e segue.
- O som é medido (volume, pico, LUFS), não ouvido.
