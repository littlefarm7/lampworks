# Como operar o LampWorks (guia para agentes de IA)

O LampWorks expõe as mesmas funções em três portas: interface web, CLI (`lampworks ...`) e
servidor MCP (`lampworks mcp`, stdio). Com o servidor MCP, prefira as ferramentas dele; elas
devolvem `precisa_confirmar` nas ações pagas ou públicas (mostre à pessoa e só confirme com o "sim" dela).
Na CLI, use sempre `--json`.

## Modo agente (padrão): você pensa, o LampWorks executa

No modo agente, o LampWorks **não chama IA paga**. Você escolhe nichos, escreve ângulos, roteiros e metadados;
o LampWorks busca no YouTube, faz voz, imagens, edição, render, thumbnail, agenda e mostra o painel.

- Ideias: `cacar_ideias` → `instrucoes_angulos` → (você escreve) `salvar_angulos` → `guardar_ideia(angulo_id, molde_id)`
- Vídeo: `instrucoes_roteiro` → (você escreve roteiro + metadados) `produzir_com_roteiro` → `ver_video` → `agendar_video`
- Molde por vídeo de referência: `analisar_video_referencia` → (você olha os quadros) `criar_molde_da_analise`
- Ajustes: `atualizar_molde(molde_id, campos)`
- Rotina diária: tarefa agendada do seu agente (o piloto automático do app é só do modo API).
- Na CLI: `lampworks instrucoes`, `lampworks produzir --roteiro`, `lampworks angulos --instrucoes/--arquivo`,
  `lampworks molde atualizar`. Skills prontas em `skills/` (veja `docs/hermes.md`).

## Regras

1. **Nunca peça chaves ou senhas no chat.** O usuário cola as chaves na tela Configurações
   ou roda `lampworks chaves definir NOME` no próprio terminal. Login do Google é sempre OAuth
   numa janela do navegador.
2. **Nunca mostre o valor de uma chave.** Use só `lampworks chaves listar --json`, que devolve
   `configurada` e uma máscara.
3. **Pergunte antes** de qualquer ação que publique algo (postar no YouTube) ou, no modo API,
   que gaste dinheiro (IA paga).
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

### Ideias (Fase 2)

6. Caçar vídeos virais num nicho (gasta cota do YouTube, só leitura; o mesmo nicho em 24 h vem do cache):
   `lampworks cacar "curiosidades sobre animais" --idioma pt --formato shorts --json`
   Cada vídeo traz `id`, `multiplicador`, `views`, `velocidade`, `idade_dias` e `short`.
7. Ver a cota do dia: `lampworks cota --json`. Não passe do limite; ele zera à meia-noite do Pacífico.
8. Criar 5 ângulos novos para um vídeo (**gasta dinheiro**: poucos centavos; pergunte antes):
   `lampworks angulos VIDEO_ID --json`
9. Mandar um ângulo para produção: `lampworks ideias guardar ANGULO_ID --json`
10. Ver as ideias guardadas: `lampworks ideias listar --json`

Em erro, os comandos com `--json` devolvem `{"erro": "..."}` e código de saída 1.

### Moldes (Fase 3)

11. Ver os estilos de edição: `lampworks estilos --json`
12. Criar um Molde: `lampworks molde criar --nome "Fatos Incríveis" --nicho curiosidades --formato short --estilo neon --json`
    (ou `--arquivo molde.json` com o JSON completo, no formato de `lampworks molde ver ID`).
13. Listar e ver: `lampworks molde listar --json` e `lampworks molde ver ID`
14. Aprender com um vídeo de referência (com a chave do Claude **gasta centavos**; pergunte antes):
    `lampworks molde aprender /caminho/video.mp4 --salvar --json`
15. Levar uma ideia guardada para um Molde: `lampworks ideias molde IDEIA_ID MOLDE_ID --json`

### Produção (Fase 4)

16. Estimar o custo de um lote: `lampworks custo --videos 20 --molde ID --json`
17. Pôr na fila (**gasta dinheiro**; diga o custo estimado e pergunte antes):
    `lampworks produzir --ideia IDEIA_ID --json` ou `lampworks produzir --molde ID --tema "..." --json`
18. Testar sem gastar nada: `lampworks produzir --molde ID --demo --agora --json`
19. Produzir a fila: com o app aberto (`lampworks iniciar`) ou `lampworks fila rodar --json`
20. Ver o resultado: `lampworks video ID --json` (caminho do vídeo, thumbnails, metadados e checagem).
    Vídeo com `status: erro` não vai para o upload; o campo `erro` diz o motivo.

### Upload (Fase 5)

21. Conectar canal: **quem faz é a pessoa**, no navegador. Rode `lampworks canais conectar` só se ela pedir,
    e nunca peça senha ou código do Google no chat.
22. Ver canais: `lampworks canais listar --json`. Ligar canal ao Molde: `lampworks canais molde CANAL MOLDE --idioma pt`
23. Agendar (**ação pública**: confirme título, canal e data com a pessoa antes):
    `lampworks postar VIDEO_ID --quando "2026-12-20 18:00" --json` (sem `--quando`: próximo horário do Molde)
24. Acompanhar: `lampworks upload listar --json`. Com o app fechado: `lampworks upload rodar --json`
25. Vídeo que continua privado depois do horário: o projeto do Google Cloud não tem a auditoria do YouTube.
    Explique isso à pessoa; não tente contornar.

### Painel, piloto e MCP (Fase 6)

26. Números do mês: `lampworks painel --json` (`--atualizar` puxa o YouTube Analytics antes).
27. Lançar venda/parceria: `lampworks receita CANAL venda 150.00 --descricao "..."`
28. Gastos de IA: `lampworks custo --json`
29. Piloto automático (**gasta dinheiro todo dia**; só ligue com o "sim" da pessoa e diga o custo/dia):
    `lampworks piloto configurar MOLDE --ligar --hora 07:00 --videos 2`
30. Servidor MCP: `lampworks mcp`. Para o Hermes: `lampworks hermes instalar` (ver `docs/hermes.md`).
31. Skills para agentes ficam em `skills/` (padrão agentskills.io).

## Para quem edita o código

- Python 3.12, FastAPI, SQLModel (SQLite), Jinja2 + HTMX (sem build de front-end).
- Código em `lampworks/`: `config.py` (pastas e .env), `db.py` (tabelas),
  `provedores/` (IAs e serviços), `web/` (telas), `cli.py` (terminal),
  `youtube.py` (API do YouTube), `cota.py` (contador de cota), `ideias.py` (Módulo 1),
  `moldes.py` (Módulo 2), `estilos/` (14 pacotes JSON + funções FFmpeg), `referencia.py`
  (aprender com vídeo), `midia.py` (FFmpeg/ffprobe), `producao/` (Módulo 3: roteiro, voz,
  visuais, legendas, montagem, thumbnail, checagem e fila), `fontes/` (fontes livres OFL).
- Testes de produção usam `LAMPWORKS_VOZ_FORCADA=teste` (voz sintética) e `LAMPWORKS_QUALIDADE=teste`.
- Upload: `google_oauth.py` (login e tokens cifrados) e `upload.py` (agenda, envio resumível, fila).
  Testes usam o Google falso de `tests/google_falso.py`.
- Fase 6: `painel.py` (Analytics, receitas, custos), `piloto.py` (piloto + APScheduler), `mcp_servidor.py`
  (ferramentas MCP), `hermes.py` (instalador), `trabalhos.py` (um só processo cuida das filas).
  Toda função nova precisa existir nas 3 portas: tela, CLI e MCP.
- Modo agente: `provedores/texto.modo_ia()`; testes que usam a API marcam `@pytest.mark.usefixtures("modo_api")`.
- Tabelas novas e colunas novas: o `db._migrar` adiciona colunas que faltam em bancos antigos.
  Coluna nova precisa ser opcional ou ter valor padrão.
- IA de texto: `provedores/texto.py`, com o SDK oficial da Anthropic. Toda chamada grava o custo em `CustoIA`.
- Testes de rede usam o YouTube falso de `tests/youtube_falso.py`; nunca chame APIs reais nos testes.
- Testes: `.venv/bin/pytest`. Rode antes de dizer que terminou.
- Textos para o usuário em português simples.
- Commits pequenos, um por etapa.
