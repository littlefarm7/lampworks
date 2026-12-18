# Como operar o LampWorks (guia para agentes de IA)

O LampWorks expõe as mesmas funções em três portas: interface web, CLI (`lampworks ...`) e
servidor MCP (`lampworks mcp`, stdio). Com o servidor MCP, prefira as ferramentas dele; elas
devolvem `precisa_confirmar` nas ações públicas (mostre à pessoa e só confirme com o "sim" dela).
Na CLI, use sempre `--json`.

## Você pensa, o LampWorks executa

O LampWorks **não tem IA paga**. Você (o agente, ex.: Hermes com o Claude) escolhe nichos, escreve
ângulos, roteiros e metadados. O LampWorks busca no YouTube, faz voz (grátis), imagens, edição,
render, thumbnail, agenda e mostra os resultados.

- 6.0 (motores reais, direção visual, QA visual): `motores_disponiveis` → `instrucoes_roteiro` (campo
  `direcao_visual`) → escreva `cenas[].direcao` (ficha: o_que_ver, linguagem, camera, luz, movimento, paleta,
  duracao_s, som, motor, plano_b, busca em inglês, texto, dados) → `projeto_de_roteiro(roteiro, titulo, formato, fps)`
  ou `criar_projeto_audiovisual` + `dirigir_cena(projeto_id, cena, ficha)` → `produzir_cena(projeto_id, cena)`
  (ou `produzir_projeto`) → `previa_cena(projeto_id, cena)` e **ABRA a folha de quadros** → `avaliar_cena` com os
  6 critérios (`assunto_visivel`, `variedade`, `profundidade`, `luz`, `movimento_real`, `sem_repeticao_generica`)
  → reprovada: `reconstruir_cena(projeto_id, cena, linguagem=..., motor=..., motivo=...)` (versão nova, compara
  com a anterior) → `montar_no_filmcraft(projeto_id)` (FilmCraft ou reserva FFmpeg) → `ver_projeto`.
  Ativos: `buscar_ativos3d` / `adquirir_ativo3d`. Motores externos (filmcraft, effectcraft, anicraft):
  `instalar_motor` só com o "sim" da pessoa (`confirmado=true`). Nunca entregue o MCP cru de motor externo ao
  agente; use as ferramentas do LampWorks. O fluxo 5.x (`produzir_com_roteiro`, `arte.camadas` SVG) continua
  valendo para vídeos antigos.
- Ideias: `cacar_ideias` → `instrucoes_angulos` → (você escreve) `salvar_angulos` → `guardar_ideia(angulo_id, molde_id)`
- 5.0 (obrigatório): `preparar_skills` → leia hyperframes-pro, editor-de-video e controle-de-qualidade →
  roteiro + **roteiro de edição** (`roteiro.edicao`, guia em `instrucoes_roteiro.roteiro_de_edicao`) →
  `produzir_com_roteiro` (motor HyperFrames) → `ver_roteiro_edicao` → `qa_do_video` (ABRA as 3 folhas) →
  com referência: `estrutura_de_edicao` antes e `critica_cega` + `registrar_critica` depois. P0 = reprovado.
- 5.2 (abas Ideias/Moldes/Upload/Painel): `cacar_em_frase` → `ver_cacada` → `adicionar_a_fila`; quando a pessoa
  clicar em "Produzir tudo": `fila_de_producao` → para cada item `instrucoes_roteiro(molde_id, ideia_id)` (traz
  `molde_em_texto` e `produto`) → `produzir_item`. Molde por conversa: `salvar_molde_livre`. Anúncio: 
  `capturar_pagina_produto`. Painel: `painel_canais`, `importar_vendas`. Upload só com o "sim" da pessoa.
- 5.1 (copiar tudo): estudo pronto → `molde_que_copia(estudo_id)` → `instrucoes_roteiro` traz `estrutura_de_edicao`
  → roteiro com texto NOVO na mesma estrutura. Mídia: `buscar_midia` → `baixar_midia` (licença e crédito vêm
  juntos). Referências: `navegador_ver(url)`. Nunca reaproveite falas, imagens ou música de outro criador.
- Vídeo: `instrucoes_roteiro` → (você escreve roteiro, metadados e a **arte de cada cena**) `planejar_video` →
  `produzir_com_roteiro` → `relatorio_producao` → (se uma cena reprovar) `corrigir_cena` → `agendar_video`
- Arte: cada cena leva `arte.camadas` (SVGs no viewBox do formato, ou primitivas animadas com `tipo` + `dados`:
  personagem, grafico_barras, grafico_linha, contador, texto_cinetico, mapa_rota, linha_do_tempo, hud,
  particulas), `arte.planos` (geral, medio, close, detalhe, com foco e inclinação), `arte.ambiente`,
  `arte.intensidade` e/ou `arte.cena_3d` (ambiente, objetos, boneco, modelos, luzes, névoa, partículas,
  câmera e foco, no Blender). Cena sem arte e sem imagem reprova. O guia completo vem em `instrucoes_roteiro`.
- Estúdio (3.1): `storyboard_previa` antes de produzir; depois `amostrar_quadros` → (você olha) `avaliar_video`;
  `revisar_cena` (aprovar/pedir mudança) → `pedidos_de_alteracao` → `corrigir_cena`.
- Estilos: `versoes_molde`, `restaurar_versao_molde`, `combinar_moldes`.
- Estruturas virais: `estrutura_de_referencia` → `salvar_estrutura` → `instrucoes_roteiro(estrutura_id=...)`.
- Pesquisa sem API: pesquise na web e grave com `registrar_pesquisa`; leia `relatorio_viral` (com limitações).
- 4.0 (aprender): `estudar_referencia` → (olhe os quadros) `registrar_timeline` → `registrar_metodologia`;
  técnica nova: `propor_capacidade` → a PESSOA aprova (`aprovar_capacidade` mostra o código; nunca confirme sem o
  "sim" dela) → `testar_capacidade` → `validar_capacidade` → `criar_skill` → `testar_skill`.
  Recursos: `adquirir_recurso` (licença), `instalar_ferramenta` (confirmação). Memória: `registrar_conhecimento`,
  `buscar_conhecimento` (consulte antes de pesquisar de novo). Estilo da referência: Molde com `referencia_lock` e
  `comparar_com_referencia`. Qualidade: `qa_tecnico` + `avaliar_por_dimensao`. Guia: docs/inteligencia-universal.md.
- Motores deste computador: `motores_disponiveis`
- Testar um Molde sem roteiro: `video_demonstracao(molde_id)`
- Molde por vídeo de referência: `analisar_video_referencia` → (você olha os quadros) `criar_molde_da_analise`
- Ajustes: `atualizar_molde(molde_id, campos)`
- Rotina diária: tarefa agendada do seu agente (ex.: "todo dia às 7h, use a skill produzir-video").
- Na CLI: `lampworks instrucoes`, `lampworks produzir --roteiro`, `lampworks angulos --instrucoes/--arquivo`,
  `lampworks molde atualizar`. Skills prontas em `skills/` (veja `docs/hermes.md`).

## Regras

1. **Nunca peça chaves ou senhas no chat.** Chaves (todas opcionais) ficam na tela Ajustes
   ou são salvas pela pessoa com `lampworks chaves definir NOME` no próprio terminal.
   Vincular o canal é feito pela pessoa, no assistente da tela Canais, com login do Google no navegador.
2. **Nunca mostre o valor de uma chave.** Use só `lampworks chaves listar --json`, que devolve
   `configurada` e uma máscara.
3. **Pergunte antes** de qualquer ação que publique algo (agendar no YouTube).
4. **Sem cópia:** vídeos virais servem só de inspiração de tema e ângulo.
5. **Código de plugin só roda com aprovação da pessoa.** Não aprove o seu próprio código.
6. **HyperFrames só local:** use as ferramentas `hyperframes_*`; nunca `auth login`, nuvem, share ou chaves da HeyGen
   (docs/hyperframes-local.md).

## Passo a passo

1. Ver se o app está instalado e onde ficam os dados: `lampworks versao --json`
2. Abrir o app para o usuário: `lampworks iniciar` (ou `--navegador`, ou `--sem-abrir` para só ligar o servidor)
3. Estado do app por HTTP, com o servidor ligado: `GET http://127.0.0.1:8787/api/status`

### Ideias

4. Caçar vídeos virais num nicho (gasta cota grátis do YouTube; o mesmo nicho em 24 h vem do cache).
   Funciona com um canal vinculado (usa o login dele) ou com a chave opcional da YouTube Data API:
   `lampworks cacar "curiosidades sobre animais" --idioma pt --formato shorts --json`
5. Ver a cota do dia: `lampworks cota --json`. Ela zera à meia-noite do Pacífico.
6. Ângulos: `lampworks angulos VIDEO_ID --instrucoes` (dados e formato), escreva os ângulos e salve com
   `lampworks angulos VIDEO_ID --arquivo angulos.json --json`
7. Guardar e listar: `lampworks ideias guardar ANGULO_ID --json` e `lampworks ideias listar --json`

Em erro, os comandos com `--json` devolvem `{"erro": "..."}` e código de saída 1.

### Moldes

8. Estilos de edição: `lampworks estilos --json`
9. Criar: `lampworks molde criar --nome "Fatos Incríveis" --nicho curiosidades --formato short --estilo neon --json`
10. Listar, ver e ajustar: `lampworks molde listar --json`, `lampworks molde ver ID`,
    `lampworks molde atualizar ID --campos '{"nicho": "..."}' --json`
11. Aprender com um vídeo de referência: `lampworks molde aprender /caminho/video.mp4 --salvar --json`
12. Levar uma ideia guardada para um Molde: `lampworks ideias molde IDEIA_ID MOLDE_ID --json`

### Vídeos

13. Regras, formato do roteiro e guia da arte: `lampworks instrucoes --molde ID --tema "..."`
    Valide antes: `lampworks planejar --molde ID --roteiro roteiro.json --json`
14. Produzir o seu roteiro: `lampworks produzir --molde ID --roteiro roteiro.json [--metadados meta.json] --json`
15. Testar sem roteiro: `lampworks produzir --molde ID --demo --agora --json`
16. Produzir a fila: com o app aberto (`lampworks iniciar`) ou `lampworks fila rodar --json`
17. Ver o resultado: `lampworks video ID --json` e o inspetor `lampworks relatorio ID --json`.
    Vídeo com `status: erro` não vai para o upload. Corrija só a cena com problema:
    `lampworks corrigir-cena ID N --arquivo cena.json`

### Publicação

18. Canais: `lampworks canais listar --json`. Ligar canal ao Molde: `lampworks canais molde CANAL MOLDE --idioma pt`
19. Agendar (**ação pública**: confirme título, canal e data com a pessoa antes):
    `lampworks postar VIDEO_ID --quando "2026-12-20 18:00" --json` (sem `--quando`: próximo horário do Molde)
20. Acompanhar: `lampworks upload listar --json`. Com o app fechado: `lampworks upload rodar --json`
21. Vídeo que continua privado depois do horário: o projeto do Google Cloud não tem a auditoria do YouTube.
    Explique isso à pessoa; não tente contornar.

### Resultados e MCP

22. Números do mês: `lampworks painel --json` (`--atualizar` puxa o YouTube Analytics antes).
23. Lançar venda/parceria: `lampworks receita CANAL venda 150.00 --descricao "..."`
24. Servidor MCP: `lampworks mcp`. Para o Hermes: `lampworks hermes instalar` (ver `docs/hermes.md`).

## Para quem edita o código

- Python 3.12, FastAPI, SQLModel (SQLite), Jinja2 + HTMX (sem build de front-end).
- 6.0: `lampworks/motores/` (base, ffmpeg, arquivo, ativos3d, blender, hyperframes, cli_externo,
  effectcraft, anicraft, filmcraft, instalacao — versão fixa + SHA-256), `direcao_visual.py` (FichaCena),
  `projeto.py` (projetos/cenas/versões em `pasta_dados()/projetos/`), `producao_projeto.py` (dirigir, produzir
  com plano B, folha de quadros, QA visual, reconstruir, montar), `web/rotas60.py` (telas Produção e Motores),
  `web/numeros.py` (tela única de Números). Testes: `tests/test_motores60.py`, `test_projeto60.py`,
  `test_portas60.py`, `test_web60.py`. Toda função nova precisa existir nas 3 portas: tela, CLI e MCP.
- Código em `lampworks/`: `config.py` (pastas e .env), `db.py` (tabelas), `provedores/chaves.py`
  (chaves opcionais), `web/` (telas), `cli.py` (terminal), `youtube.py` (API do YouTube, com chave ou
  login do canal), `cota.py`, `ideias.py`, `moldes.py`, `estilos/` (14 pacotes + FFmpeg), `referencia.py`,
  `midia.py`, `producao/` (roteiro, voz, visuais, legendas, montagem, thumbnail, checagem e fila),
  `fontes/` (fontes livres OFL), `pedidos.py` (pedidos prontos para o Hermes).
- Não há IA paga no app: nada de SDK de IA nem chave de IA. Quem escreve e desenha é o agente.
- Produção visual: `producao/diretor.py` (plano validado), `motor2d.py` (SVG -> animação, resvg + numpy -> FFmpeg),
  `motor3d.py` + `blender_cena.py` (cena 3D declarativa no Blender, sem executar código do agente),
  `audio.py` (efeitos e trilha sintetizados), `checagem.py` (QC técnico, de áudio e visual por cena),
  `relatorio.py` (inspetor: só registra o que aconteceu). `arte_demo.py` é o exemplo de arte.
- Marca: `lampworks/marca` desenha o símbolo; `packaging/gerar_marca.py` gera logos, favicons e ícones.
- Interface: tokens no topo de `web/static/estilo.css` (monocromático, tema escuro e claro); não use cor solta.
- Testes de produção usam `LAMPWORKS_VOZ_FORCADA=teste` (voz sintética) e `LAMPWORKS_QUALIDADE=teste`.
- Upload: `google_oauth.py` (assistente, login e tokens cifrados) e `upload.py` (agenda, envio resumível, fila).
  Testes usam o Google falso de `tests/google_falso.py`.
- `painel.py` (Analytics e receitas), `agendador.py` (atualiza o painel 1 vez por dia), `mcp_servidor.py`,
  `hermes.py` (instalador), `trabalhos.py` (um só processo cuida das filas).
  Toda função nova precisa existir nas 3 portas: tela, CLI e MCP.
- Colunas novas: o `db._migrar` adiciona colunas que faltam em bancos antigos.
  Coluna nova precisa ser opcional ou ter valor padrão.
- Testes de rede usam o YouTube falso de `tests/youtube_falso.py`; nunca chame APIs reais nos testes.
- Testes: `.venv/bin/pytest`. Rode antes de dizer que terminou.
- Textos para o usuário em português simples.
- Commits pequenos, um por etapa.
