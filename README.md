<p align="center"><img src="lampworks/web/static/marca/logo-clara.svg" alt="LampWorks" width="420"></p>

# LampWorks 6.0

**Um estúdio de vídeo automatizado, comandado pelo Hermes.**

O LampWorks roda no seu computador e transforma uma ideia num vídeo completo: roteiro, direção visual por
cena, motores reais (arquivo com licença, Blender, EffectCraft, AniCraft, FilmCraft, HyperFrames e FFmpeg),
narração, trilha, efeitos sonoros, legendas, QA visual e agendamento no YouTube. É de código aberto. Seus
vídeos e logins ficam só no seu PC.

## Como funciona: o Hermes pensa, o LampWorks faz

| Quem | O que faz |
|---|---|
| **Hermes** (o agente, com o Claude) | Escolhe nichos, cria ideias, escreve roteiros, títulos e descrições, decide quando postar |
| **Claude** como diretor criativo | Planeja cada cena, revisa o storyboard, olha quadros do vídeo pronto e aprova ou pede correção |
| **Hermes** como orquestrador | Usa as ferramentas do LampWorks (MCP), em 14 papéis: roteirista, animador 2D, artista 3D, diretor de áudio, controle de qualidade... |
| **LampWorks** (o estúdio) | Anima personagens, gráficos e camadas, renderiza o 3D no Blender, faz voz, trilha, ambiência e efeitos, edita, confere e publica |

**Novo na 6.0 — motores reais, direção visual por cena e QA visual:** o LampWorks para de desenhar o vídeo em
SVG e passa a **coordenar motores reais**. Cada cena ganha uma **ficha de direção visual** (o que o espectador
precisa ver, linguagem, câmera, luz, movimento, motor escolhido e plano B); assunto real → filmagem/foto com
licença ou reconstrução 3D no Blender; dado → gráfico/motion graphics no EffectCraft. Cada cena tem versões, uma
folha de quadros e nota do QA visual: reprovada, reconstrói com outra técnica/motor. A montagem final é no
FilmCraft (ou na reserva em FFmpeg). Novas telas **Produção** (por projeto) e **Motores**; **Números** junta
Início, Resultados e Painel; **Publicação** junta Upload, Vídeos e Estúdio; de volta ao monocromático.
Veja [docs/versao-6.0.md](docs/versao-6.0.md).

**Novo na 4.0 — o estúdio aprende:** estuda um vídeo de referência quadro a quadro e pelo áudio, reconstrói como
ele foi feito, pesquisa ferramentas e assets com licença, cria capacidades novas (que só rodam depois que você
aprova o código), gera skills testadas para o Hermes, acompanha tendências e guarda tudo. Veja a tela **Lab** e
[docs/inteligencia-universal.md](docs/inteligencia-universal.md).

**Novo na 4.1 — HyperFrames 100% local:** vídeos em HTML animado (motion graphics, tipografia, infográficos, verticais)
renderizados no seu computador, sem conta da HeyGen, sem nuvem e sem telemetria. Veja
[docs/hyperframes-local.md](docs/hyperframes-local.md).

**Novo na 4.2 — tudo já vem dentro e o estúdio cria estilo próprio:** os instaladores trazem Node.js, HyperFrames,
GSAP, Chrome sem tela, o modelo de transcrição (Whisper base), a voz Piper em português e o modelo de recorte.
Funciona sem internet e sem instalar nada. E mais: recorte de fundo, rotoscopia, curvas de câmera e cor medidas na
referência, receitas passo a passo, estilo próprio (diferente das referências) e roteiro sorteado que o próprio
agente avalia antes de produzir. Veja [docs/estilo-proprio.md](docs/estilo-proprio.md).

**Novo na 5.0 — edição profissional:** todo vídeo tem roteiro de edição (linha do tempo do editor, palavra a
palavra), é montado no HyperFrames desde a primeira instalação, segue a estrutura medida da referência
(reverse-engineer-video) e passa por um QA que olha o vídeo pronto e reprova o que não está no nível.
Veja [docs/edicao-profissional.md](docs/edicao-profissional.md).

**Novo na 5.2 — as 4 abas do dia a dia:** Ideias (caçada pedida numa frase, barrinha com 5 etapas, caçadas
salvas, selo de outlier e anotações com divisões coloridas), Moldes (campos em texto livre, produto com anúncio no
minuto escolhido), Upload (Produção → Fila de Upload → Agendados, "Produzir tudo", contador do dia) e Painel
(28 e 7 dias com AdSense + vendas, cartão por canal, vendas da Kiwify ou CSV). Tema escuro por padrão.
Veja [docs/abas-principais.md](docs/abas-principais.md).

**Novo na 5.1 — copiar tudo, menos as palavras:** a aba Ideias mostra os vídeos com player e copia estrutura,
ritmo, transições, som nos cortes, paleta e cor da referência (o texto é sempre novo). Mídia buscada em vários
bancos abertos com licença (Openverse, Commons, NASA, The Met, Pexels, Pixabay) com crédito automático, navegador
para o agente olhar referências, efeitos sonoros reais CC0 e skills de GSAP e motion design.
Veja [docs/copiar-tudo.md](docs/copiar-tudo.md).

O LampWorks **não usa IA paga**: não pede chave de IA e não gasta crédito de API.
A voz é grátis (Edge TTS ou Piper), as cenas usam fotos grátis ou são desenhadas pelo próprio app,
e o YouTube é usado pela API oficial e gratuita. Detalhes em [docs/hermes.md](docs/hermes.md).

## Como uma cena é feita (6.0)

1. **Direção visual:** antes de produzir, cada cena recebe uma ficha (objetivo, o que o espectador precisa ver,
   linguagem, câmera, movimento, luz, paleta, duração, som, **motor** e **plano B**). O Motor escolhido faz a
   cena; sem ele, o plano B entra sozinho e fica registrado.
2. **Motores:** **Arquivo** (filmagem/foto real com licença e crédito — imagem e vídeo), **Ativos 3D** (Poly
   Haven CC0 e NASA), **Blender** (cena 3D declarativa, headless), **EffectCraft** (composição, VFX, motion
   graphics), **AniCraft** (animação 2D vetorial), **FilmCraft** (montagem e export final), **HyperFrames** e
   **FFmpeg** (conversões e reserva). Os externos são instalados em versão fixa + SHA-256 na tela **Motores**,
   só com a sua confirmação. Detalhes em [docs/versao-6.0.md](docs/versao-6.0.md).
3. **QA visual por cena:** cada cena produz uma folha de 6 quadros; o agente abre a folha e avalia assunto
   visível, variedade, profundidade, luz, movimento real e repetição genérica. Reprovada → nova técnica/motor,
   versão nova, comparação com a anterior (a anterior nunca é apagada).
4. **Montagem:** o **FilmCraft** importa os renders das cenas, posiciona na linha do tempo e exporta o
   `final.mp4`; se não estiver instalado ou falhar, a reserva em FFmpeg monta sozinha e registra o motivo.

### Fluxo 5.x (legado, continua funcionando)

1. **Direção:** antes de renderizar, o LampWorks monta um plano audiovisual (técnica, câmera,
   transição e sons de cada cena) e recusa o que não daria certo: SVG quebrado, 3D sem Blender ou
   cena sem visual ligado à narração.
2. **Storyboard:** um quadro por plano de cada cena, em segundos, para revisar antes de gastar tempo de render.
3. **Motor 2D:** camadas SVG com paralaxe, câmera, entradas e movimentos, mais **primitivas animadas**:
   personagens (andar, correr, acenar, apontar, falar, pensar, 6 expressões, boca sincronizada),
   gráficos de barras e de linha, contadores, texto cinético, mapas com rota, linha do tempo, HUD e
   partículas (fumaça, chuva, neve, faíscas, brasas, vapor). Cada cena pode ter **planos** (geral, médio,
   close, detalhe) com cortes secos, como numa edição de verdade.
4. **Motor 3D:** ambientes prontos (fábrica, laboratório, cidade, deserto, estúdio), boneco que anda,
   modelos .glb/.obj/.fbx, luzes, névoa, partículas, travelling, órbita e foco (profundidade de campo),
   tudo no **Blender** por script, na CPU.
5. **Áudio:** narração grátis (Edge ou Piper), trilha original pelo clima do canal, **ambiências**
   (vento, chuva, fábrica, noite, oceano, cidade, fogo, caverna), camada de tensão que segue a intensidade
   de cada cena, efeitos sonoros, limpeza da voz, ducking, -14 LUFS e pico abaixo de -0,2 dB.
6. **Acabamento:** perfis de exportação (Padrão 1080p30, Cinematográfico 24 fps, Alta 1440p/2160p), looks
   de cor, granulação, vinheta, barras de cinema e marca d'água. Usa a placa de vídeo quando dá
   (NVENC, AMF, VAAPI, QSV, VideoToolbox) e volta para a CPU sozinho.
7. **Checagem:** duração, volume, pico, tela preta, decodificação completa, movimento e ritmo de cada cena;
   fundo genérico, cena vazia ou repetida reprovam. O diretor recebe **quadros amostrados** do vídeo final
   para olhar e dar nota. Dá para **corrigir uma cena só**, sem refazer o vídeo.
8. **Inspetor:** cada vídeo mostra as etapas, ferramentas, tempos, erros e o que foi feito em cada cena.

O Blender é opcional e grátis ([blender.org](https://www.blender.org/download/)). Sem ele, as cenas
são 2D. Ajustes: `LAMPWORKS_3D_AMOSTRAS` (qualidade), `LAMPWORKS_3D_ESCALA` (resolução do 3D),
`LAMPWORKS_3D_FPS` e `LAMPWORKS_BLENDER` (caminho do executável).

## Baixar (o jeito mais fácil)

Na página de [Releases](https://github.com/littlefarm7/lampworks/releases/latest), baixe o arquivo do seu sistema.
Já vêm dentro: Python, FFmpeg, Node.js, HyperFrames + GSAP, Chrome sem tela, Whisper (base), voz Piper em
português e o modelo de recorte. Não precisa instalar nada nem estar na internet para produzir.

| Sistema | Arquivo | Como abrir |
|---|---|---|
| Windows 10/11 | `LampWorks-…-Windows-Setup.exe` | Abra e siga o instalador. Se aparecer "O Windows protegeu o computador": **Mais informações → Executar assim mesmo**. |
| macOS (M1 ou mais novo) | `LampWorks-…-macOS-arm64.dmg` | Arraste para Aplicativos. Na 1ª vez: botão direito no app → **Abrir**. |
| Linux | `LampWorks-…-Linux-x86_64.AppImage` | Permita executar (Propriedades → Permitir executar) e abra com dois cliques. Se não abrir, rode pelo terminal para ver a mensagem (sem FUSE: acrescente `--appimage-extract-and-run`). |

O app abre no navegador. Para fechar, use **Fechar o app** no menu lateral.

## Instalar pelo terminal

### Linux (Fedora, Mint/LMDE, Ubuntu)

1. Abra o Terminal.
2. Baixe o código e entre na pasta:
   ```bash
   git clone https://github.com/littlefarm7/lampworks.git
   ```
   ```bash
   cd lampworks
   ```
3. Rode o instalador. Ele instala FFmpeg, Python 3.12 e o resto sozinho (pode pedir sua senha):
   ```bash
   bash install.sh
   ```
4. Abra um terminal novo e rode:
   ```bash
   lampworks iniciar
   ```

### Windows 10/11

1. Abra o **PowerShell**.
2. Baixe o código (ou use "Code → Download ZIP" no GitHub e extraia):
   ```powershell
   git clone https://github.com/littlefarm7/lampworks.git
   ```
3. Entre na pasta e rode o instalador:
   ```powershell
   cd lampworks
   ```
   ```powershell
   powershell -ExecutionPolicy Bypass -File install.ps1
   ```
4. Abra um PowerShell novo e rode:
   ```powershell
   lampworks iniciar
   ```

O app abre numa janela própria. Se a janela não abrir, ele usa o navegador em
<http://localhost:8787>. Para forçar o navegador: `lampworks iniciar --navegador`.

## Primeiro uso (3 passos)

Abra o app e clique em **Começar** no menu. A tela guia você:

1. **Ligar o Hermes.** Instale o Hermes Agent com o Claude como modelo. No LampWorks, abra **Hermes**
   e clique em **Ligar o Hermes**. Pronto: o Hermes passa a usar o LampWorks.
2. **Vincular o canal do YouTube.** Clique em **Canais**. Um assistente de 5 passos abre cada página certa do
   Google Cloud (projeto, APIs, tela de login e chave do app). No passo 4 você envia o arquivo baixado com um
   clique; no passo 5, clica em **Conectar canal** e entra no Google pelo navegador. Leva uns 10 minutos, uma vez só.
3. **Criar o Molde.** O Molde é o jeito do canal: nicho, voz, estilo de edição, legendas e horários.
   Preencha o formulário, aprenda com um vídeo de referência ou peça ao Hermes.

Depois, é só conversar com o Hermes. As telas têm **pedidos prontos com botão de copiar**, por exemplo:

- "Use o LampWorks para caçar vídeos virais do nicho "curiosidades sobre animais" e me mostre as 5 melhores ideias novas."
- "Produza um vídeo para o canal "Fatos Incríveis" com a melhor ideia guardada."
- "Agende no YouTube os vídeos prontos nos horários do Molde. Antes, me mostre o título e o horário de cada um."

O Hermes sempre pergunta antes de publicar algo no YouTube.

> **Login que vence em 7 dias:** enquanto o app do Google Cloud estiver em "Teste", o Google derruba o login
> a cada 7 dias. No passo 3 do assistente, clique em **Publicar app** para evitar isso. O aviso de
> "app não verificado" no login é normal: o app é seu.

## O que tem em cada tela

| Menu | Para que serve |
|---|---|
| **Começar** | Os 3 passos e os pedidos para o Hermes |
| **Início** | Canais, views, receita e vídeos sendo feitos |
| **Hermes** | Ligar o Hermes com um clique e copiar pedidos prontos |
| **Canais** | Vincular canais (assistente) e escolher o Molde de cada um |
| **Lab** | Estudos de referência, capacidades (aprovar código), skills, Moldes novos, tendências, conhecimento e recursos |
| **Estúdio** | Storyboard, linha do tempo com as faixas, prévia de cada cena, aprovar ou pedir mudança |
| **Moldes** | O jeito de cada canal; 14 estilos; aprender com um vídeo de referência; versões e combinar moldes |
| **Ideias** | Vídeos que tiveram 3x ou mais as views normais do canal, pesquisas do Hermes na web e ideias |
| **Vídeos** | A fila de vídeos, o vídeo de demonstração e cada vídeo pronto (título, thumbnail, checagem) |
| **Publicação** | Os vídeos agendados no YouTube: editar, reagendar ou cancelar |
| **Resultados** | Receita (AdSense, vendas e parcerias) e views de cada canal |
| **Ajustes** | Chaves opcionais e grátis (fotos do Pexels/Pixabay) |

**Pesquisa sem API:** o Hermes pesquisa na web e registra os vídeos com `registrar_pesquisa`; o LampWorks
calcula os destaques (outliers) e mostra as limitações dos dados. A API do YouTube fica para envio e resultados.

**Busca de ideias pelo YouTube:** usa o login do canal vinculado (sem chave). Cada busca nova gasta cerca de 100 a 130
unidades da cota grátis do YouTube; o mesmo nicho em 24 h vem do cache e não gasta nada.

**Cada vídeo passa por 11 etapas**, salvas na pasta do vídeo (se parar no meio, continua de onde parou, e
cenas já aprovadas são reaproveitadas): roteiro (do Hermes), revisão, direção, voz, tempo de cada palavra,
visuais, montagem com o estilo do Molde, render pelo perfil do Molde, thumbnails, metadados e checagem final. Vídeo que não passa na checagem não vai para o YouTube.

**Música:** coloque faixas **livres de direitos** na pasta `musicas/` (dentro da pasta de dados).
Sem músicas, o vídeo sai só com a narração.

**Agendar:** o vídeo sobe como **privado** com data de publicação. O LampWorks preenche sozinho o aviso de
**conteúdo sintético** (quando há imagem realista de IA), "feito para crianças", idioma e categoria.

> **Regra do Google:** projetos sem a [auditoria da API do YouTube](https://support.google.com/youtube/contact/yt_api_form)
> só enviam vídeos **privados**. O agendamento é aceito, mas o vídeo só fica público depois da auditoria
> (grátis) ou se você publicar pelo YouTube Studio.

## Rotina diária

A rotina fica no Hermes, como tarefa agendada. Exemplo: "Todo dia às 7h, cace ideias do nicho X, produza 1 vídeo
para o canal Y e me mande o resultado para eu aprovar o agendamento." Com o app aberto, o LampWorks também
atualiza os Resultados uma vez por dia.

## Outros agentes (MCP)

O LampWorks tem um servidor MCP com as mesmas funções do app.

- **Claude Code:**
  ```bash
  claude mcp add lampworks -- lampworks mcp
  ```
- **Codex, OpenCode, Antigravity:** registre o comando `lampworks mcp` (stdio).
- **Hermes:** botão **Ligar o Hermes** na tela Hermes, ou:
  ```bash
  lampworks hermes instalar
  ```

O servidor MCP também produz e envia vídeos em segundo plano quando o app está fechado.

## Onde ficam seus dados

| Sistema | Pasta |
|---|---|
| Linux | `~/.local/share/lampworks` |
| Windows | `%APPDATA%\LampWorks` |
| macOS | `~/.local/share/lampworks` |

Lá ficam o banco (`lampworks.db`), os ajustes (`.env`), os vídeos, as músicas, os logins do Google (cifrados),
o arquivo do Google enviado pelo assistente, os vídeos de referência, os estilos aprendidos e o modelo de transcrição.
Essa pasta fica fora do código, então nada disso vai para o Git.

## Comandos de terminal

Todos aceitam `--json` para uso por agentes de IA.

| Comando | O que faz |
|---|---|
| `lampworks iniciar` | Abre o app |
| `lampworks versao` | Mostra a versão e a pasta de dados |
| `lampworks chaves listar` / `definir NOME` / `testar` | Chaves opcionais (sem mostrar o valor) |
| `lampworks cacar "NICHO"` | Busca vídeos virais (`--idioma`, `--formato`, `--forcar`) |
| `lampworks angulos VIDEO --instrucoes` / `--arquivo angulos.json` | Dados para o agente escrever ideias / salvar as ideias dele |
| `lampworks ideias listar` / `guardar ANGULO_ID` / `molde IDEIA MOLDE` | Ideias guardadas |
| `lampworks cota` | Cota do YouTube usada hoje |
| `lampworks molde listar` / `criar` / `ver ID` / `atualizar ID --campos '{...}'` | Moldes |
| `lampworks molde aprender VIDEO` | Analisa um vídeo de referência (`--salvar` guarda o Molde) |
| `lampworks estilos` | Lista os estilos de edição |
| `lampworks instrucoes --molde ID --tema "..."` | Regras e formato para o agente escrever o roteiro |
| `lampworks produzir --molde ID --roteiro roteiro.json` | Faz o vídeo com o roteiro do agente (`--metadados`, `--agora`) |
| `lampworks produzir --molde ID --demo` | Vídeo de demonstração (grátis) |
| `lampworks fila listar` / `rodar` / `cancelar ID` | Fila de vídeos |
| `lampworks video ID` | Arquivo, thumbnails, metadados e checagem de um vídeo |
| `lampworks canais conectar` / `listar` / `molde CANAL MOLDE` | Canais do YouTube |
| `lampworks postar VIDEO_ID` | Agenda no YouTube (`--quando "2026-12-20 18:00"`) |
| `lampworks upload listar` / `rodar` / `reagendar` / `cancelar` | Publicações |
| `lampworks painel` | Receita e números por canal (`--mes AAAA-MM`, `--atualizar`) |
| `lampworks receita CANAL venda 150.00` | Lança uma venda (ou `parceria`) |
| `lampworks planejar --molde ID --roteiro roteiro.json` | Valida o roteiro com arte e mostra o plano de cada cena |
| `lampworks relatorio ID` | Inspetor: etapas, ferramentas, tempos, erros e cenas |
| `lampworks corrigir-cena ID N --arquivo cena.json` | Troca a cena N e refaz só o que depende dela |
| `lampworks motores` | Mostra os motores disponíveis (SVG, Blender, áudio) |
| `lampworks mcp` | Liga o servidor MCP (para agentes de IA) |
| `lampworks hermes instalar` | Liga o Hermes ao LampWorks e copia as skills (`--perfil NOME`) |

## Limites reais do YouTube

- A YouTube Data API dá, por padrão, **100 uploads e 100 buscas por dia** por projeto do Google Cloud,
  mais **10.000 unidades** para o resto (cada thumbnail gasta 50).
  Para mais, o Google pede uma auditoria.
- O YouTube pode **desmonetizar** conteúdo repetitivo ou feito em massa sem variação.
- O YouTube exige **marcar conteúdo realista feito com IA**. O LampWorks preenche esse campo no upload.

## Ajustes opcionais (arquivo .env)

| Nome | Para que serve | Padrão |
|---|---|---|
| `LAMPWORKS_COTA_UNIDADES` | Limite diário de unidades do YouTube | `10000` |
| `LAMPWORKS_COTA_BUSCAS` | Limite diário de buscas do YouTube | `100` |
| `LAMPWORKS_WHISPER_MODELO` | Modelo de transcrição (`tiny`, `base`, `small`, `medium`) | `base` |
| `LAMPWORKS_QUALIDADE` | `final` (1080p) ou `rapida` (540p, para testar) | `final` |
| `LAMPWORKS_PARALELO` | Vídeos produzidos ao mesmo tempo (1 ou 2) | `1` |
| `LAMPWORKS_PIPER_VOZ` | Voz do Piper (ex.: `pt_BR-faber-medium`) | por idioma |
| `LAMPWORKS_COTA_UPLOADS` | Limite diário de uploads do seu projeto | `100` |
| `LAMPWORKS_BUSCA_ABERTA` | `0` desliga a busca nos bancos abertos (Openverse, Commons, NASA, The Met) | `1` |
| `LAMPWORKS_SFX_REAIS` | `0` usa só efeitos sonoros sintetizados | `1` |
| `LAMPWORKS_CONTATO` | Contato opcional no cabeçalho das buscas | vazio |
| `LAMPWORKS_UPLOADS_DIA` | Uploads por dia no contador da aba Upload | `6` |
| `KIWIFY_CLIENT_ID`, `KIWIFY_CLIENT_SECRET`, `KIWIFY_ACCOUNT_ID` | Vendas da Kiwify no Painel (opcional) | vazio |

## Vários canais com segurança

1. Use **um canal por Conta de Marca** do Google.
2. Vincule cada canal com seu **próprio login do Google**. O LampWorks guarda um token por canal,
   cifrado (a chave fica no chaveiro do sistema ou num arquivo que só você lê).
3. Em canal novo, **comece devagar**: poucos vídeos por semana e aumente aos poucos.
4. Faça cada vídeo **diferente de verdade**: roteiro original, visuais variados, narração com valor.
5. Use só **música, imagem e vídeo com licença livre**.
6. Leia as [regras de monetização do YouTube](https://support.google.com/youtube/answer/1311392)
   antes de ativar a monetização.
7. **Nunca** crie contas falsas nem tente burlar limites da API.

## Versões

- **5.2.0:** 4 abas principais (Ideias, Moldes, Upload, Painel): caçada em frase com etapas e caçadas salvas,
  anotações com divisões, molde em texto livre com anúncio do produto, Produção → Fila de Upload → Agendados com
  "Produzir tudo" e contador do dia, Painel com AdSense + vendas (Kiwify ou CSV) por canal, tema escuro.
- **5.1.0:** copiar tudo de uma referência (menos as palavras) com player na aba Ideias, mídia de vários bancos
  abertos com crédito, navegador para referências, efeitos sonoros reais CC0, skills GSAP e motion design, catálogo
  com 39 skills, legenda em tinta no papel e caixa opaca no resto.
- **5.0.0:** roteiro de edição obrigatório com Editor automático, HyperFrames como motor padrão, reverse-engineer-video,
  QA do vídeo pronto (contraste, área segura, leitura, trecho morto, som, referência) com crítico cego, skills
  profissionais (HyperFrames, LottieFiles, REV, simcraft) com download por projeto, aba Ideias que copia a estrutura
  e escreve roteiro novo, mixagem em duas passadas.
- **4.2.0:** dependências embutidas nos instaladores (funciona offline), recorte, rotoscopia, chroma key, camadas de
  imagem e vídeo, curvas de câmera e cor medidas, receitas de estilo, estilo próprio, pauta sorteada e roteiro
  com autoaprovação.
- **4.1.0:** HyperFrames local (HTML → MP4) sem login, controlado pelo Hermes, com narração, trilha e volume do LampWorks.
- **4.0.0:** inteligência audiovisual universal: decomposição quadro a quadro e de áudio, engenharia reversa,
  capacidades aprendidas com aprovação, skills testadas, assets e ferramentas com licença, conhecimento com fontes,
  tendências, reference-lock com comparação medida, QA por dimensão e o Viral Learning Lab.
- **3.1.0:** estúdio autônomo: personagens e gráficos animados, planos e cortes, 3D com ambientes e
  boneco, ambiências e tensão no áudio, perfis de exportação e GPU, storyboard, tela Estúdio com
  aprovação por cena, versões e combinação de Moldes, estruturas narrativas, pesquisa sem API e QC por
  amostragem de quadros. Auditoria dos motores em [docs/motores.md](docs/motores.md).
- **2.0.0:** estúdio de produção visual (motor 2D de camadas SVG, 3D no Blender, plano de direção,
  trilha e efeitos originais, checagem visual, inspetor e correção de cena) e nova identidade monocromática.
- **0.8.0:** app sem IA paga (o Hermes escreve tudo), assistente para vincular o canal, tela Começar,
  menu com nomes simples, pedidos prontos para o Hermes e visual novo.
- **0.7.0:** modo agente com o Hermes.
- **0.1 a 0.6:** Ideias, Moldes, Produção, Upload, Painel e porta para agentes.

## Para desenvolvedores

```bash
uv venv --python 3.12 .venv
```
```bash
uv pip install --python .venv -e ".[dev]"
```
```bash
.venv/bin/pytest
```

Veja também [AGENTS.md](AGENTS.md) (como agentes de IA operam o LampWorks).
