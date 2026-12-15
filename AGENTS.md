# Como operar o LampWorks (guia para agentes de IA)

O LampWorks expõe as mesmas funções em três portas: interface web, CLI (`lampworks ...`) e
servidor MCP (Fase 6). Use a CLI com `--json` para ler a saída com segurança.

## Regras

1. **Nunca peça chaves ou senhas no chat.** O usuário cola as chaves na tela Configurações
   ou roda `lampworks chaves definir NOME` no próprio terminal. Login do Google é sempre OAuth
   numa janela do navegador.
2. **Nunca mostre o valor de uma chave.** Use só `lampworks chaves listar --json`, que devolve
   `configurada` e uma máscara.
3. **Pergunte antes** de qualquer ação que gaste dinheiro (gerar vídeo com IA paga) ou publique
   algo (postar no YouTube).
4. **Sem cópia:** vídeos virais servem só de inspiração de tema e ângulo.

## Passo a passo

1. Ver se o app está instalado e onde ficam os dados:
   `lampworks versao --json`
2. Ver quais chaves existem:
   `lampworks chaves listar --json`
3. Testar as chaves (chamadas grátis; a do YouTube gasta 1 unidade da cota):
   `lampworks chaves testar --json` (código de saída 1 se alguma falhar)
4. Abrir o app para o usuário:
   `lampworks iniciar` (ou `--navegador`, ou `--sem-abrir` para só ligar o servidor)
5. Estado do app por HTTP, com o servidor ligado: `GET http://127.0.0.1:8787/api/status`

Os comandos `cacar`, `molde`, `produzir`, `fila`, `postar`, `painel`, `custo` e `mcp`
chegam nas Fases 2 a 6.

## Para quem edita o código

- Python 3.12, FastAPI, SQLModel (SQLite), Jinja2 + HTMX (sem build de front-end).
- Código em `lampworks/`: `config.py` (pastas e .env), `db.py` (tabelas),
  `provedores/` (IAs e serviços), `web/` (telas), `cli.py` (terminal).
- Testes: `.venv/bin/pytest`. Rode antes de dizer que terminou.
- Textos para o usuário em português simples.
- Commits pequenos, um por etapa.
