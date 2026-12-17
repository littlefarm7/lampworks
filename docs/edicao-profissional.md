# Edição profissional (5.0)

## O que mudou
1. **Roteiro de edição obrigatório.** Todo vídeo tem uma linha do tempo do editor, separada da fala e marcada
   pela palavra em que cada momento começa: visual, enquadramento, câmera e curva, transição, texto animado,
   número, som, cor e o porquê. O agente (Hermes) pode mandar pronto em `roteiro.edicao`; o que faltar, o
   Editor do LampWorks completa. Fica salvo em `edicao.json` e `edicao.md` (tabela para ler) na pasta do vídeo.
2. **HyperFrames é o motor padrão.** Desde a instalação (vem dentro do app). A produção escreve o projeto
   HyperFrames sozinha (pasta `hf/` do vídeo, abre no Studio do HyperFrames) e renderiza no computador.
   O motor antigo (FFmpeg) só entra se o HyperFrames falhar, e o QA avisa.
3. **reverse-engineer-video.** `estrutura_de_edicao(estudo_id)` mede a estrutura de uma referência (pulso,
   gancho, mapa de batidas, transições, câmera e curva, texto, som nos cortes, cor). O Molde com
   `producao.referencia_estudo_id` faz o Editor seguir essas metas; `instrucoes_roteiro` entrega os slots para
   a história nova. Copia a estrutura, nunca o conteúdo.
4. **QA do vídeo pronto.** Depois do render: `hyperframes check` (contraste do texto, área segura, tempo de
   leitura, trecho morto, quadro 0), medidas do arquivo (trecho parado, tela preta, volume, pico), comparação
   com a referência e 3 folhas para olhar (momentos, cortes, celular 360 px). P0 reprova a produção.
   Crítico cego (`critica_cega` + `registrar_critica`) para comparar com a referência sem saber qual é qual.
5. **Skills profissionais.** Embutidas: `hyperframes-pro`, `motion-design`, `reverse-engineer-video`,
   `editor-de-video` (editor-chefe), `controle-de-qualidade` (diretor de qualidade). Do catálogo (baixadas por
   projeto, commit fixo, cada arquivo conferido por SHA-256): ver `skills_de_producao`.
6. **Aba Ideias.** Mesmo tema, mesmo estilo e mesma estrutura de edição do vídeo viral; roteiro, fatos e título
   sempre novos.

## Regras de ofício que o Editor aplica
- O plano muda na palavra (1 quadro antes), não no meio da ideia.
- Short: planos de 1 a 2,5 s; longo: 2 a 5 s; sempre com movimento dentro.
- 3 a 5 tipos de transição, cada uma com motivo; no máximo 1/3 de cortes secos entre ideias.
- Chegada `expo.out`, câmera `power2.inOut`, saída `power3.in`; nunca a mesma câmera duas vezes seguidas.
- Texto: 0,5 s + 0,3 s por palavra; o último fica 2 s ou mais (o fim ganha uma pausa se precisar).
- Legenda palavra por palavra dentro da área segura do Shorts (y 288–1248), com caixa escura só onde o fundo é claro.
- Som: whoosh e swoosh alternados nas transições de movimento, pop no número, impacto no gancho, riser antes do fecho;
  mixagem em duas passadas (-14 LUFS medido, pico ≤ -1 dB).

## Ajustes (.env)
- `LAMPWORKS_MOTOR=classico`: força o motor antigo (não recomendado).
- `LAMPWORKS_QA_SO_AVISA=1`: o QA só avisa e não reprova.
- `LAMPWORKS_SKILLS_AUTO=0`: não prepara as skills do projeto a cada produção.

## Origem das skills e licenças
| Skill | Origem | Licença |
|---|---|---|
| hyperframes-pro (referências) | github.com/heygen-com/hyperframes @ b0c82f9 | Apache-2.0 |
| motion-design | github.com/LottieFiles/motion-design-skill @ d77a9fc | MIT |
| reverse-engineer-video (método) | github.com/Bajanpunkw/reverse-engineer-video @ 0ab3741 e github.com/dotslashsimran/simcraft @ 426b190 | MIT |
| catálogo (baixadas por projeto) | simcraft, HyperFrames registry, REV completo | MIT / Apache-2.0 |

## Limites
- O Editor automático é bom em ritmo, variedade e leitura; a ideia visual de cada cena (o que desenhar ou mostrar)
  continua vindo do agente. Imagem ruim não vira vídeo bom.
- Legenda presa à fala não pode ficar mais tempo que a palavra dita: com narração muito rápida, o QA avisa (P1).
- O som é medido, não ouvido.
- O crítico cego precisa de um agente juiz (o Hermes com contexto limpo); o app prepara os pares e registra o veredito.
