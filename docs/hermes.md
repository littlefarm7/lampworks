# LampWorks + Hermes Agent

O Hermes Agent (Nous Research) consegue operar o LampWorks sozinho pelo servidor MCP,
inclusive por mensagens no Telegram e em tarefas agendadas.

## Instalar

1. Instale o Hermes Agent (veja o README do Hermes).
2. Rode:
   ```bash
   lampworks hermes instalar
   ```
   Isso faz duas coisas:
   - registra o servidor `lampworks` em `~/.hermes/config.yaml` (chave `mcp_servers`);
   - copia as skills `cacar-ideias`, `produzir-video`, `agendar-fila` e `relatorio-diario`
     para `~/.hermes/skills/lampworks/`.

   O `config.yaml` antigo fica salvo como `config.yaml.bak-lampworks`.
3. Abra uma conversa nova no Hermes (ou use `/reload mcp`). As ferramentas do LampWorks aparecem.

Para que o Hermes produza e envie vídeos mesmo com o app fechado, o próprio servidor MCP
cuida da fila. Se o app estiver aberto, é ele que cuida, e os dois nunca pegam o mesmo vídeo.

## Um perfil por canal (opcional)

Separa memória e chaves de cada canal:

1. Crie o perfil:
```bash
hermes profile create fatos-incriveis
```
2. Instale o LampWorks nesse perfil:
```bash
lampworks hermes instalar --perfil fatos-incriveis
```
3. Use o perfil:
```bash
hermes -p fatos-incriveis
```

## Exemplos de tarefas agendadas (em linguagem natural)

Peça ao Hermes, no terminal ou no Telegram:

- "Todo dia às 7h, use a skill cacar-ideias no Molde Fatos Incríveis. Escolha os 3 melhores ângulos,
  produza 3 vídeos e agende nos horários do Molde. Pode gastar até R$ 3 por dia. Me mande o resumo aqui."
- "Toda manhã às 8h, rode a skill relatorio-diario e me mande no Telegram."
- "Toda segunda às 9h, me mostre a fila de publicações da semana."

O limite de gasto escrito na tarefa ("até R$ 3 por dia") é o que autoriza o Hermes a confirmar
ações pagas sozinho. Sem limite escrito, ele deve perguntar antes.

## Controle pelo celular (Telegram)

1. Configure o gateway do Hermes no Telegram (veja a documentação de mensagens do Hermes).
2. Ligue o gateway:
   ```bash
   hermes gateway
   ```
3. Mande mensagens como:
   - "produz 2 vídeos do canal Fatos Incríveis"
     (ele mostra o custo, você responde "sim", e ele avisa quando ficarem prontos)
   - "agenda os vídeos prontos"
   - "como estão os canais?"

## Sem o Hermes

O mesmo servidor funciona no Claude Code, Codex, OpenCode e Antigravity. O comando é
`lampworks mcp`, por stdio. Exemplo para o Claude Code:

```bash
claude mcp add lampworks -- lampworks mcp
```
