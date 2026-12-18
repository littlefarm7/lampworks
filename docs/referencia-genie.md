# Referência: "YouTube's Genie of the Lamp" (ferramenta mostrada em 2 vídeos)

Fonte: 2 vídeos enviados pela pessoa (9 min e 11 min, 640×360). Tudo abaixo foi lido nos quadros e na fala
(transcrição local, Whisper). Nomes de canais, preços e links aparecem só como exemplo do que a tela mostra.

## Visão geral
- Roda como **página HTML local** (`file:///…/software.html#painel`) aberta **dentro do Hermes Agent**
  (painel "Preview" do Hermes). O agente faz o trabalho pesado; a página é o painel de controle.
- Tema escuro, acento vermelho do YouTube, logo do YouTube + "YouTube's Genie of the Lamp".
- Barra lateral fina com 4 abas (ícone + nome): **Ideias** (lâmpada), **Moldes** (peça de quebra-cabeça),
  **Upload** (caixa), **Painel** (gráfico).
- Fluxo inteiro: caçar ideia → adicionar à fila → escolher molde → "Produzir tudo" → fila de upload
  (thumb, título, descrição, tags prontos) → escolher canal e data → Upload → Agendados → Painel.
- Promessa: "canais 100% automáticos com qualidade, sem cara de AI slop".

## 1. Ideias
### Barra do topo
- Dropdown **"Ideias Salvas e Gravados (28)"**: ideias guardadas.
- Dropdown de **caçadas salvas** em formato de chip: "Cachorros 19/10 (10)" (nome, data, quantidade).
- Campo de pedido em **linguagem natural**: "Caçar ideias: ex. 15 vídeos com outlier alto sobre automat…"
  + botão vermelho **Caçar**.
  - Exemplos falados: "caça 15 ideias do nicho saúde e cuidado de gatos em inglês com outlier alto";
    "10 ideias do nicho de gatos em português do Brasil de canais de até 5 mil inscritos".
  - Entende: quantidade, nicho, idioma (inglês, espanhol, japonês…), outlier mínimo, máximo de inscritos.
- Botão **"Excluir esta caçada"**.
- Ordenação: **"Maior outlier"** (dropdown).

### Barra de progresso da caçada (leva 3–5 min)
- Título: "Caçando: <pedido>" + cronômetro (0:02 … 4:43).
- Barra vermelha + 5 etapas com marcação verde ao concluir:
  1. Pedido recebido · 2. Buscando vídeos · 3. Verificando outliers · 4. Escolhendo os melhores · 5. Carregando na página
- Texto de estado embaixo ("Esperando o agente começar…", "Carregando na página").
- Aviso flutuante no canto: "Caçada pedida ✓ Acompanhe na barrinha" + "Desfazer".

### Cartão de vídeo (grade de 4 colunas)
- Selo vermelho com o **outlier** ("1229,7x"), inscritos do canal ("2,2 mil inscritos"), views ("459 mil views").
- Thumbnail com duração, título, nome do canal, "há 2 meses".
- Seta (chevron) no cartão → menu com **"Adicionar à fila"** (manda para Upload › Produção).
- Outlier = views do vídeo ÷ média do canal. Exemplo dado: canal de 2 mil inscritos com 459 mil views = 1200x.

### Painel "Anotações" (direita)
- Campo "Escreva uma ideia e aperte Enter".
- **"+ Divisão"**: cria seção com nome e cor (seletor de cor), por exemplo "YOUTUBE" (vermelho), "GAMEDEV" (roxo).
- Ideias numeradas dentro das divisões, arrastáveis entre elas. Serve também para canais gravados de verdade.

## 2. Moldes
- Título "Moldes · N canais"; grade de cartões (ícone colorido + nome), um molde por canal.
- Ao abrir: painel lateral com setas ◀ ▶ (molde anterior / próximo), menu e fechar. Campos em texto livre:
  - **Nicho do canal** — "Cuidados com gatos (saúde, comportamento, erros de dono)."
  - **Objetivo do canal** — "Vídeos longos (~9-10 min) modelados em vídeos gringos que explodiram, para vender o ebook."
  - **Estilo da edição** — voz (nome da voz e da ferramenta), legenda, música alegre, cenas de ~3–5 s com vídeos
    do tema, "tela nunca parada", anúncio do produto começando em ~3:00 + encerramento.
  - **Estilo da thumbnail** — "recriada da referência gringa (skill recriar-thumbnail), em PT-BR; marcas
    comerciais sem logo."
  - **Produto que é vendido** — nome, preço, parcelas, link. Com o link, o agente faz **cenas mostrando a página
    de vendas**. Pode ser qualquer produto (até loja de roupa: "cole o link, a IA analisa").
  - **Observações** — ex.: "Última cena = gato fofo (sem repetir filhote)"; "todas as thumbs no mesmo estilo,
    sem humanos, seguindo o padrão do vídeo X".
- Criar molde: à mão, ou **conversando com o agente**: "crie um molde pra mim no genie, do nicho saúde para
  cachorros, inspirado no seguinte canal > link; edição parecida com este vídeo, mais dinâmica, música alegre".
  O agente procura músicas e preenche tudo.

## 3. Upload (3 abas com contador)
- Abas: **Produção (3)**, **Fila de Upload (1)**, **Agendados (7)**.
- Contador à direita: bolinhas + **"0/6 hoje · zera às 0h"** (limite diário de uploads).
### Produção
- Linhas: thumbnail, título do vídeo de origem, canal de origem · outlier ("Bob From Dallas · 182,7x").
- Dropdown de **molde** por linha (ícone + nome), estado ("Escolha um molde" → "Pronto pra começar"),
  botão ▶ para produzir só aquele, ✕ para tirar.
- Botão vermelho **"▶ Produzir tudo"**: roteiro, voz, edição, busca de imagens/vídeos e música, thumbnail,
  título, descrição e tags.
### Fila de Upload (cartão por vídeo pronto)
- Thumbnail gerada (ex.: "ELE ESTÁ TE PROTEGENDO" com gato e seta) + duração.
- Título (ex.: "Por que o seu gato te segue até o banheiro (o motivo vai te emocionar)"), avatar e nome do
  canal de destino ("Código Miau") com contador de caracteres do título (70/100).
- **Seletor de canal** (avatar + nome), **data e hora** ("Programado · sai qua 21/10 · às 17h").
- "Trocar thumb".
- Recolhível "Original, descrição e tags": link do vídeo original; **Descrição (SEO)** com contador 763/5000
  (link do produto, CTA "se inscreva", créditos de música "Easy Lemon – Kevin MacLeod, CC BY 4.0", "Vídeos: Pexels");
  **Tags** com contador 396/500.
- Botões **"Tirar da fila"** e **"Upload"** (vermelho).
### Agendados
- Grade de 3 colunas: thumbnail, título, canal, "Programado · <data>", botão para apagar.

## 4. Painel
- Topo: **Últimos 28 dias R$ 2.292,64** (AdSense R$ … · Vendas R$ …) e **Últimos 7 dias R$ 200,96**.
- Período (todos): chips **7 dias / 28 dias / 30 dias / 90 dias / 365 dias**, dropdown de mês, e intervalo de datas.
- Um cartão por canal (grade de 3):
  - Avatar, nome, inscritos; botão abrir no Studio; período próprio ("igual ao topo").
  - 4 números: **Visualizações, Tempo de exibição (h), Inscritos (+), Receita estimada** com bolinha verde/cinza.
  - Gráfico de área diário; legenda "últimos 28 dias · 149% a mais do que no período anterior".
  - **Vendas do produto do canal**: total, 30 dias, 7 dias, período — quantidade e R$ (ex.: 162 · R$ 14.429,13).
- Objetivo dito: acompanhar 30+ canais sem abrir um por um, somando AdSense + vendas.

## 5. O que o vídeo 1 mostra além da ferramenta
- YouTube Studio de um canal novo: de ~5 views/dia para 2.600 e 12 mil em 2 dias; 620 h em ~1 semana.
- Painel de vendas da Kiwify: produto principal + 2 order bumps; R$ 176 em 2 dias.
- Estratégia: não depender só do AdSense; vender produto do nicho; anúncio do produto no meio do vídeo.

## 6. Vídeos produzidos (amostras mostradas)
- Gatos (~9 min): narração feminina natural, legenda branca simples embaixo, cortes de 3–5 s com vídeo de banco
  (Pexels), gancho: "Você compra a ração mais cara… seu gato não te avalia por nada disso… ele já está te dando
  nota… o último sinal da lista quase nenhum gato faz".
- Aquarismo: narrador mais velho, mesma estrutura (lista de 7 itens, promessa no gancho).
- Thumbnails: texto grande em PT-BR, faixa vermelha, seta vermelha, animal recortado, fundo claro.

## Regras do LampWorks que continuam valendo
- Thumbnail e roteiro **inspirados**, não copiados: mesmo tipo de layout e de gancho, arte e texto novos.
  Recriar a arte de outro criador pode dar strike.
- "Modelado em vídeo gringo" = mesma estrutura e tema, texto novo e traduzido com palavras próprias
  (nunca tradução literal do roteiro de outra pessoa).
- Upload sempre pede confirmação; o limite diário de uploads é respeitado.
- Vendas (Kiwify etc.): chave só no `.env`, nunca no chat.

## O que o LampWorks já tem e o que falta

| Parte | LampWorks 5.1 | Falta para ficar igual |
|---|---|---|
| Caçar outliers | Sim (nicho + idioma, multiplicador ≥ 3x) | Pedido em frase ("15 ideias… em inglês… até 5 mil inscritos"), barra com 5 etapas, caçadas salvas com nome e data, excluir caçada, ordenar por maior outlier |
| Cartão do vídeo | Player, multiplicador, "copiar tudo" | Selo vermelho de outlier + inscritos + views, "Adicionar à fila" num clique |
| Anotações | Não | Painel lateral com ideias soltas, divisões com nome e cor, arrastar |
| Moldes | Formulário técnico (voz, estilo, produto, link) | Campos em texto livre (nicho, objetivo, estilo da edição, estilo da thumb, produto, observações), navegar ◀ ▶, criar molde conversando com o Hermes a partir de links |
| Produto no vídeo | Link na descrição | Anúncio do produto num minuto escolhido + encerramento, cenas com a página de vendas (captura pelo navegador) |
| Upload › Produção | Fila de produção separada | Lista com molde por linha, "Produzir tudo", ▶ por linha |
| Fila de upload | Agendar pelo Hermes | Cartão com thumb, canal, data/hora, trocar thumb, original, descrição e tags com contador, "Tirar da fila", "Upload" |
| Agendados | Lista | Grade com thumbs e apagar |
| Limite diário | Cota no .env | Contador "0/6 hoje · zera às 0h" visível |
| Painel | Resultados por canal e receitas manuais | Totais 28 e 7 dias (AdSense + vendas), chips de período, cartão por canal com 4 números, gráfico e comparação, vendas por canal |
| Vendas | Lançamento manual | Importar da Kiwify (API com chave no .env) |
| Visual | Semi-neobrutalista claro | Tema escuro com acento vermelho, barra lateral com 4 abas |
