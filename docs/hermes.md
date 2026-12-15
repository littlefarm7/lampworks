# LampWorks + Hermes Agent (modo agente)

No modo agente (o padrão), o **Hermes é o agente**: com o modelo que você já ligou nele (ex.: Claude Opus),
ele escolhe nichos, escreve ângulos, roteiros, títulos e descrições, olha vídeos de referência e decide quando
postar. O **LampWorks é a ferramenta**: busca no YouTube, faz voz, imagens, edição, legenda, render, thumbnail,
agenda e mostra o painel. O LampWorks **não chama nenhuma API de IA paga** nesse modo.

| Tarefa | Quem faz |
|---|---|
| Escolher nicho, criar ângulos, escrever roteiro e metadados | Hermes (modelo dele) |
| Olhar quadros de um vídeo de referência e montar o Molde | Hermes, com as medições do LampWorks |
| Buscar vídeos virais, cota e cache | LampWorks (API grátis do YouTube) |
| Voz, imagens, edição, legendas, render, thumbnail, checagem | LampWorks (Edge TTS, Pexels, FFmpeg) |
| Agendar no YouTube, painel | LampWorks |
| Rotina diária | Tarefa agendada do Hermes |

O modelo da Anthropic escreve e enxerga imagens, mas não gera imagem, vídeo ou voz. Se o Hermes tiver uma
ferramenta de imagem, ele pode mandar o arquivo de cada cena e da thumbnail (`cenas[].imagem`, `imagem_thumb`)
e o LampWorks usa no lugar das fotos.

## Instalar

1. Instale o Hermes Agent e ligue o modelo dele.
2. Registre o LampWorks no Hermes:
   ```bash
   lampworks hermes instalar
   ```
   Isso registra o servidor MCP `lampworks` em `~/.hermes/config.yaml` e copia 5 skills para
   `~/.hermes/skills/lampworks/`: `cacar-ideias`, `produzir-video`, `agendar-fila`, `relatorio-diario`, `criar-molde`.
   No app instalado (.exe, .dmg, AppImage), use o botão **Instalar no Hermes** em **Skills & MCP**.
3. Abra uma conversa nova no Hermes (ou `/reload mcp`).

## O que pedir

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
