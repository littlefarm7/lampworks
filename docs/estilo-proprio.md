# Estilo próprio, receitas, recorte e rotoscopia (4.2)

## O que já vem dentro do app

Os instaladores (.exe, .dmg, .AppImage) trazem tudo o que antes era baixado na primeira vez:

| Item | Para quê | Licença |
|---|---|---|
| Node.js 22 | roda o HyperFrames | MIT |
| HyperFrames 0.10.46 + GSAP 3.15.1 | vídeos em HTML animado | Apache-2.0 / licença padrão GSAP |
| Chrome sem tela (headless shell) | renderiza o HTML | BSD (Chromium) e terceiros |
| Whisper base | tempo de cada palavra (legendas) | MIT |
| Voz Piper pt_BR faber | narração grátis e offline | dados CC0 |
| U²-Net pequeno (u2netp) | recorte e rotoscopia | Apache-2.0 |

Nada disso precisa de conta, chave ou internet. Para trocar o modelo do Whisper, use
`LAMPWORKS_WHISPER_MODELO` no `.env` (outros modelos são baixados uma vez).

## Recorte, rotoscopia e chroma key

1. `recortar_imagem` (ou `lampworks recorte imagem foto.jpg`): PNG com fundo transparente.
2. `rotoscopia_video` (ou `lampworks recorte video clipe.mp4`): o assunto recortado quadro a quadro, em WebM com
   transparência, e a máscara em MP4. A suavidade tira o tremido da borda sem deixar rastro quando o assunto anda.
3. `chroma_key`: tira o fundo verde.
4. Use no motor 2D como camada:
   - `{"tipo": "imagem", "dados": {"arquivo": "...png", "x": 0.5, "y": 0.5, "largura": 0.4}}`
   - `{"tipo": "video", "dados": {"arquivo": "...webm", "x": 0.5, "y": 0.5, "largura": 0.6}}`

Só use imagens e vídeos com licença (domínio público, CC ou seus).

## Movimento e cor medidos

- A análise de cada plano agora diz a **curva** da câmera: `suave` (começa e termina devagar), `linear`,
  `entrada` (acelera) ou `saida` (freia), e a **suavidade** (0 = cheio de trancos, 1 = sem trancos).
- Também mede **contraste** e **temperatura** (vermelho menos azul), além de luz e saturação.
- No Molde: `producao.curva_movimento` vale para todas as cenas; `arte.curva` muda uma cena só.
- Look `medido`: o app mede as cenas prontas e corrige a cor até `producao.cor_medida`. O filtro usado fica no
  relatório da produção.

## Receitas

`receita_de_estudo(estudo_id)` grava cada passo que levou ao estilo:

1. o que foi medido (número),
2. a decisão,
3. o campo do Molde que muda.

Fica em `receitas/<nome>.json` e `.md` na pasta de dados. Use em qualquer ideia com `aplicar_receita`
(vira proposta no Molde) ou `molde_de_receita` (Molde novo, nasce não aprovado).

## Estilo próprio

`criar_estilo_proprio(receitas_base=[...], ousadia=0.4)`:

1. faz a média das receitas;
2. desloca ritmo, aceleração, cor e paleta (a paleta gira no círculo de cores);
3. sorteia uma parte das técnicas;
4. mede a distância até cada referência e recusa se ficar perto demais (padrão: 0,18).

A semente fica registrada: mesmas receitas + mesma semente = mesmo estilo.

## Pauta sorteada e autoaprovação

No terminal: `lampworks estilo pauta`, `lampworks estilo avaliar roteiro.json`, `lampworks estilo proprio a b`.

1. `sortear_pauta()`: tema, ângulo e estrutura de um banco local.
2. O agente escreve o roteiro.
3. `avaliar_roteiro`: rubrica de 100 pontos (gancho 15, frases curtas 10, duração 15, variedade visual 15,
   fiel ao estilo 10, segurança 15, fecho 10, originalidade 10).
4. Nota 70 ou mais, sem bloqueio: aprovado, pode produzir. Abaixo disso, o resultado diz o que consertar.
   Bloqueios: palavras proibidas do Molde ou texto parecido demais com a referência.

A avaliação não confere fatos: frases com número aparecem em `motivos` para conferir a fonte antes de publicar.
Nada aqui publica vídeo nem gasta dinheiro.

## Limites

- O recorte é por IA pequena: cabelo fino e fundos parecidos com o assunto podem ficar imperfeitos.
- A rotoscopia roda na CPU (cerca de 4 quadros por segundo em 960 px, num processador comum).
- No Linux, o Chrome sem tela usa bibliotecas comuns do sistema (já presentes em Ubuntu, Fedora e Mint com desktop).
- O Blender (3D) não vem dentro: é grande demais. Instale à parte se quiser cenas 3D.
