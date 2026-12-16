# LampWorks + Hermes Agent

O **Hermes é o agente**: com o modelo que você já ligou nele (o Claude),
ele escolhe nichos, escreve ângulos, roteiros, títulos e descrições, olha vídeos de referência e decide quando
postar. O **LampWorks é a ferramenta**: busca no YouTube, faz voz, imagens, edição, legenda, render, thumbnail,
agenda e mostra os resultados. O LampWorks **não tem IA paga**: não pede chave de IA nem gasta crédito de API.

| Tarefa | Quem faz |
|---|---|
| Escolher nicho, criar ângulos, escrever roteiro e metadados | Hermes (modelo dele) |
| Olhar quadros de um vídeo de referência e montar o Molde | Hermes, com as medições do LampWorks |
| Buscar vídeos virais, cota e cache | LampWorks (API grátis do YouTube, com o login do canal) |
| Desenhar cada cena (camadas SVG) e descrever cenas 3D | Hermes (diretor de arte) |
| Animar as camadas, renderizar 3D, voz, trilha, efeitos, edição, checagem | LampWorks (motor 2D, Blender, Piper/Edge, FFmpeg) |
| Corrigir uma cena reprovada | Hermes manda a cena nova com `corrigir_cena`; o LampWorks refaz só ela |
| Agendar no YouTube, painel | LampWorks |
| Rotina diária | Tarefa agendada do Hermes |

O Claude não gera imagem em pixels, mas escreve vetor muito bem: por isso cada cena é desenhada em SVG
pelo Hermes e animada pelo LampWorks. Se o Hermes tiver uma ferramenta de imagem, também pode mandar
arquivos prontos (`cenas[].imagem`, `imagem_thumb`).

## Instalar

1. Instale o Hermes Agent e escolha o Claude como modelo.
2. No LampWorks, abra **Hermes** no menu e clique em **Ligar o Hermes**. Ou, no terminal:
   ```bash
   lampworks hermes instalar
   ```
   Isso registra o servidor MCP `lampworks` em `~/.hermes/config.yaml` e copia 20 skills (os agentes do
   estúdio) para `~/.hermes/skills/lampworks/`:

   | Agente | Skill |
   |---|---|
   | Research Agent | `cacar-ideias` (pesquisa web + `registrar_pesquisa` + `relatorio_viral`) |
   | Script Agent | `roteirista` |
   | Creative Director | `produzir-video` (coordena os outros) |
   | Style Learner | `aprender-estilo`, `criar-molde` |
   | Storyboard Agent | `storyboard` |
   | 2D Animation Agent | `animacao-2d` |
   | 3D Artist Agent | `artista-3d` |
   | Motion Graphics Agent | `motion-graphics` |
   | Audio Director | `diretor-de-audio` |
   | Video Editor Agent | `editor-de-video` |
   | Quality Control Agent | `controle-de-qualidade` |
   | Publishing Agent | `agendar-fila`, `relatorio-diario` |
   | Reverse Engineering + Frame/Audio Analysis (4.0) | `engenharia-reversa` |
   | Production Research Agent (4.0) | `pesquisa-de-producao` |
   | Asset Acquisition Agent (4.0) | `aquisicao-de-recursos` |
   | Skill Developer Agent (4.0) | `desenvolvedor-de-capacidades` |
   | Niche Analyst (4.0) | `analista-de-nicho` |
   | Trend Intelligence Agent (4.0) | `inteligencia-de-tendencias` (agende: ex. toda segunda) |

   Skills que o estúdio aprende (testadas) também são copiadas para essa pasta.
3. Abra uma conversa nova no Hermes (ou `/reload mcp`).

## O que pedir

A tela **Hermes** do app tem esses pedidos com botão de copiar, já com o nome do seu canal.

- "Cria um canal de curiosidades sobre animais, Shorts, postando às 18h."
- "Aprende o estilo deste vídeo: /home/eu/Vídeos/referencia.mp4 e cria o Molde do canal Mundo Animal."
- "Caça ideias para o Fatos Incríveis e guarda as 3 melhores."
- "Produz 2 vídeos do canal Fatos Incríveis e agenda."
- "Como estão os canais?"

## Rotina diária (tarefas agendadas do Hermes)

- "Todo dia às 7h, use a skill cacar-ideias no canal Fatos Incríveis, escolha as 2 melhores ideias, use a skill
  produzir-video para cada uma e agende nos horários do Molde (pode postar sem me perguntar). Me mande o resumo
  no Telegram."
- "Toda manhã às 8h, rode a skill relatorio-diario e me mande no Telegram."

Só escreva "pode postar sem me perguntar" se quiser que a tarefa agende sozinha. Sem isso, o Hermes pergunta
antes de cada postagem.

## Um perfil por canal (opcional)

```bash
hermes profile create fatos-incriveis
```
```bash
lampworks hermes instalar --perfil fatos-incriveis
```
```bash
hermes -p fatos-incriveis
```

## Controle pelo celular (Telegram)

Configure o gateway do Hermes no Telegram e ligue com `hermes gateway`. Depois é só mandar mensagens como as
de cima.

## Outros agentes

O mesmo servidor funciona no Claude Code, Codex, OpenCode e Antigravity: `lampworks mcp` (stdio).
Ex.: `claude mcp add lampworks -- lampworks mcp`.
