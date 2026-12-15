# LampWorks

**Descubra. Produza. Publique. Automaticamente.**

O LampWorks é um app que roda no seu computador e ajuda a cuidar de canais faceless do YouTube:
acha ideias que estão dando certo, produz o vídeo com IA, agenda a postagem e mostra os resultados.
É de código aberto. Suas chaves e seus vídeos ficam só no seu PC.

> **Status:** as 6 fases estão prontas: Ideias, Moldes, Produção, Upload, Painel e porta para agentes
> (CLI, servidor MCP, piloto automático e Hermes).

## Como funciona: o seu agente pensa, o LampWorks executa

No **modo agente** (o padrão), quem escolhe nichos, escreve ângulos, roteiros e títulos é o seu agente de IA
(por exemplo, o **Hermes** com o modelo da Anthropic que você já usa). O LampWorks é a ferramenta dele: busca
no YouTube, faz voz, imagens, edição, legendas, render, thumbnail, agenda e mostra o painel, **sem gastar crédito
de API**. Passo a passo em [docs/hermes.md](docs/hermes.md).

Quem preferir que o próprio app escreva pode trocar para o **modo API** em Configurações (aí ele usa a chave
do Claude e gasta crédito).

## Baixar (o jeito mais fácil)

Na página de [Releases](https://github.com/littlefarm7/lampworks/releases/latest), baixe o arquivo do seu sistema. Python e FFmpeg já vêm dentro.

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

## Primeiro uso

1. Clique em **Configurações**.
2. Cole a chave do **Claude** ([onde pegar](https://console.anthropic.com/settings/keys)).
   Só ela já faz o app inteiro funcionar ("modo só Claude").
3. Cole a chave da **YouTube Data API** (passo a passo abaixo).
4. Clique em **Salvar chaves** e depois em **Testar** ao lado de cada uma.

### Criar a chave da YouTube Data API

1. Entre em <https://console.cloud.google.com/> e crie um projeto (ex.: "LampWorks").
2. Vá em **APIs e serviços → Biblioteca**, procure **YouTube Data API v3** e clique em **Ativar**.
3. Vá em **APIs e serviços → Credenciais → Criar credenciais → Chave de API**.
4. Copie a chave e cole no LampWorks.

## Caçar ideias

1. Clique em **Ideias**.
2. Digite um nicho (ex.: "curiosidades sobre animais"), escolha o idioma e o formato.
3. Clique em **Caçar**. Aparecem os vídeos com **3x ou mais** views que a mediana
   dos últimos 30 vídeos do próprio canal, do maior para o menor.
4. Clique em **Gerar ângulos** num vídeo. O Claude cria 5 ideias novas inspiradas nele,
   sem copiar. Custa poucos centavos, e o custo fica registrado.
5. Clique em **Mandar para produção** na ideia que gostar. Ela fica guardada para os Moldes (Fase 3).

**Como a cota é usada:** cada caçada nova gasta cerca de 100 a 130 unidades
(1 busca de 100 unidades + leituras de 1 unidade). O mesmo nicho dentro de 24 h vem do cache
e não gasta nada. Canais já lidos nas últimas 24 h também são reaproveitados em outros nichos.
O contador no canto da tela mostra o uso do dia.

## Moldes (o perfil de cada canal)

Cada canal tem um Molde: nicho, idioma, tom de voz, formato (Short 9:16 ou longo 16:9),
duração, estrutura do roteiro, voz, estilo de edição, cores, legendas, regras de thumbnail,
produto, palavras proibidas, horários de postagem e canais irmãos em outros idiomas.

**Criar do zero:** clique em **Moldes → + Novo Molde**, preencha e salve.

**Aprender com um vídeo de referência:**

1. Clique em **Moldes → Aprender com vídeo**.
2. Escolha um vídeo do seu computador (MP4, MOV, MKV, WEBM, AVI ou M4V).
3. O LampWorks mede os cortes, o volume e as cores, tira 1 quadro por cena e transcreve a narração.
   Com a chave do Claude, a IA também descreve as imagens, a câmera e as legendas.
4. Clique em **Revisar e salvar o Molde**. Por padrão, ele também cria um **estilo novo**
   aprendido do vídeo (ritmo de cortes, cores, movimento e transições).

Na primeira análise, o modelo de transcrição é baixado (cerca de 150 MB).
O vídeo serve só para aprender o estilo: nada do roteiro, das imagens ou do áudio é copiado.

**14 estilos de edição prontos:** Dinâmico, Colagem, 3D, Pixel RPG, Cartoon 1930, Keynote,
Screencast vivo, Terminal ASCII, Backrooms, Documentário, Quadro branco, Mapa animado,
Jornal antigo e Neon. Veja todos em **Moldes → 14 estilos**; clique numa prévia para ver
o movimento e a transição.

**Ligar ideias ao Molde:** em **Ideias**, na lista "Ideias guardadas", escolha o Molde e
clique em **Levar ao Molde**. A ideia fica pronta para produzir (Fase 4).

## Produzir vídeos

1. Em **Ideias**, leve uma ideia guardada para um Molde (ela fica "pronta para produzir").
2. Clique em **Produção**. Marque as ideias prontas ou escreva temas (um por linha).
3. Confira a estimativa de custo ("este lote de N vídeos deve custar cerca de R$ X").
4. Clique em **Produzir**. Os vídeos entram na fila e são feitos um por vez, com o app aberto.
5. Abra cada vídeo pronto para assistir, escolher o título e a thumbnail.

Sem nenhuma chave, o botão **Vídeo de demonstração** faz um vídeo de exemplo completo.

**As 10 etapas de cada vídeo** (cada uma fica salva na pasta do vídeo; se parar no meio, continua de onde parou):

1. **Roteiro** com o Claude, seguindo o Molde (gancho, blocos, final em loop ou chamada para ação).
2. **Revisão automática**: outra chamada confere gancho, enrolação, frases curtas e final.
3. **Voz** de cada cena: Edge TTS (grátis, padrão), Piper (grátis, no seu PC), ElevenLabs ou OpenAI.
4. **Tempos** de cada palavra para a legenda (do Edge, do faster-whisper ou estimados).
5. **Visuais**: fotos do Pexels/Pixabay (grátis), cenas desenhadas por código ou IA de imagem (opcional).
6. **Montagem** com o estilo do Molde: movimento, transições, legenda palavra por palavra,
   música da pasta `musicas/` com abaixamento automático quando há voz e efeitos sonoros.
7. **Render** em 1080p, H.264, áudio em -14 LUFS.
8. **Thumbnail**: 2 opções em 1280×720.
9. **Metadados**: 3 títulos, descrição (com capítulos em vídeo longo), tags e hashtags.
10. **Checagem final**: duração, tela preta, silêncio longo, legenda dentro da tela e volume.
    Se falhar, o vídeo não vai para o upload e o erro aparece na tela.

**Música:** coloque faixas **livres de direitos** na pasta `musicas/` (dentro da pasta de dados).
Sem músicas, o vídeo sai só com a narração.

**Custo:** o modo completo usa o Claude Opus 5.5 no roteiro e o Claude Haiku 5.5 no resto.
O modo econômico (`LAMPWORKS_MODO=economico`) usa o Claude Sonnet 5.5 no roteiro.
O custo real de cada vídeo aparece na fila.

**Tempo de render:** num PC de 4 núcleos, cerca de 1 minuto para cada minuto de vídeo.

## Conectar o YouTube

O login é sempre numa janela do navegador. O LampWorks nunca vê sua senha.

**1. Criar o arquivo OAuth (uma vez só)**

1. Entre em <https://console.cloud.google.com/> e abra o mesmo projeto da chave da YouTube Data API.
2. Vá em **APIs e serviços → Biblioteca** e ative também a **YouTube Analytics API** (usada na Fase 6).
3. Vá em **APIs e serviços → Tela de consentimento OAuth** (ou "Google Auth Platform"):
   - Tipo de usuário: **Externo**.
   - Preencha o nome do app (ex.: "LampWorks") e o seu e-mail.
   - Em **Público-alvo / Usuários de teste**, adicione o e-mail de cada conta Google dos seus canais.
4. Vá em **Credenciais → Criar credenciais → ID do cliente OAuth**:
   - Tipo: **App para computador** (Desktop).
   - Baixe o arquivo JSON e guarde fora da pasta do código (ex.: `~/Documentos/lampworks/client_secret.json`).
5. No LampWorks, em **Configurações → Arquivo OAuth do Google**, cole o caminho do arquivo e clique em **Testar**.

> **Login que vence em 7 dias:** enquanto o app do Google Cloud estiver no modo "Teste",
> o Google derruba o login a cada 7 dias. Para não precisar reconectar, mude o status de
> publicação para **"Em produção"**. Para uso pessoal, o Google só mostra o aviso
> "app não verificado" no login; clique em **Avançado → Continuar**.

**2. Conectar cada canal**

1. Clique em **Upload → + Conectar canal do YouTube**. Marque "monetizado" se o canal já ganha dinheiro.
2. Na janela do navegador, entre na conta e **escolha o canal** (Conta de Marca, se for o caso).
3. De volta ao LampWorks, ligue o canal ao **Molde** dele e escolha o idioma.
   Canais irmãos (outros idiomas) ficam ligados ao mesmo Molde, cada um com seu idioma.

**3. Agendar**

1. Abra um vídeo pronto em **Produção** e clique em **Agendar no YouTube**.
   Sem data, ele vai para o próximo horário livre do Molde (respeitando os vídeos por semana).
2. O vídeo sobe como **privado** com data de publicação. A fila mostra: na fila, enviando,
   agendado, publicado ou erro. Dá para editar título e descrição, reagendar e cancelar.
3. Com o app aberto, o envio acontece sozinho. Se a internet cair, ele continua de onde parou
   (até 3 tentativas). O LampWorks também preenche sozinho:
   - aviso de **conteúdo alterado ou sintético** quando há imagem realista de IA;
   - **"feito para crianças"** conforme o Molde;
   - idioma e categoria.

> **Regra importante do Google:** vídeos enviados pela API por um projeto **sem a auditoria
> do YouTube** ficam **presos como privados**. O agendamento é aceito, mas o vídeo só fica
> público depois que o projeto passa pela [auditoria de conformidade da API](https://support.google.com/youtube/contact/yt_api_form).
> Enquanto isso, você pode publicar cada vídeo pelo YouTube Studio. O LampWorks avisa quando
> um vídeo continua privado depois do horário.

**Cotas:** por padrão, 100 uploads por dia por projeto. Ao chegar no limite, o resto fica para
o dia seguinte. Cada thumbnail gasta 50 unidades e cada edição de vídeo já enviado, 50.
A thumbnail personalizada só é aceita em canal **verificado por telefone** no YouTube.

## Painel (Analytics)

- Uma vez por dia (com o app aberto), o LampWorks puxa da **YouTube Analytics API**, para cada canal:
  views, inscritos ganhos, tempo assistido e receita estimada (só em canal monetizado).
- Em **Analytics**:
  - lance **vendas de produto** e **parcerias** (valor e data);
  - no topo: receita do mês de todos os canais, custo de IA e **lucro = receita − custo**;
  - abaixo: um bloco por canal, com gráfico de 30 dias.
- Em **Custos de IA**: quanto cada vídeo e cada canal gastou, por tarefa (texto, visão, voz, imagem).
- Botão **Atualizar agora** para não esperar o dia seguinte.

## Piloto automático

1. Em **Skills & MCP**, escolha para cada Molde o horário, o nicho e quantos vídeos por dia.
2. Marque **Ligar o piloto**. A tela mostra o custo estimado por dia.
3. Com o app aberto, no horário, ele:
   - caça ideias;
   - cria um ângulo novo para cada vídeo viral ainda não usado;
   - produz e agenda nos horários do Molde.
4. **Rodar agora** faz uma rodada na hora.

## Agentes de IA (MCP) e Hermes

O LampWorks tem um servidor MCP com as mesmas funções do app (caçar, criar Molde, produzir,
agendar, painel, piloto). Ações que custam dinheiro ou publicam algo pedem confirmação.

- **Claude Code:**
  ```bash
  claude mcp add lampworks -- lampworks mcp
  ```
- **Codex, OpenCode, Antigravity:** registre o comando `lampworks mcp` (stdio).
- **Hermes Agent:**
  ```bash
  lampworks hermes instalar
  ```
  Registra o servidor e copia as 4 skills. Com o gateway do Telegram, dá para mandar
  "produz 2 vídeos do canal X". Exemplos de tarefas agendadas: [docs/hermes.md](docs/hermes.md).

O servidor MCP também produz e envia vídeos em segundo plano quando o app está fechado.
Se o app estiver aberto, só um dos dois cuida da fila, sem repetir vídeo.

## Onde ficam seus dados

| Sistema | Pasta |
|---|---|
| Linux | `~/.local/share/lampworks` |
| Windows | `%APPDATA%\LampWorks` |

Lá ficam o banco (`lampworks.db`), as chaves (`.env`), os vídeos, as músicas, os logins do Google,
os vídeos de referência (`referencias/`), os estilos aprendidos (`estilos/`) e o modelo de transcrição (`modelos/`).
Essa pasta fica fora do código, então nada disso vai para o Git.

## Comandos de terminal

Todos aceitam `--json` para uso por agentes de IA.

| Comando | O que faz |
|---|---|
| `lampworks iniciar` | Abre o app |
| `lampworks versao` | Mostra a versão e a pasta de dados |
| `lampworks chaves listar` | Mostra quais chaves estão configuradas (sem mostrar o valor) |
| `lampworks chaves definir NOME` | Salva uma chave (digitação escondida) |
| `lampworks chaves testar [NOME]` | Testa as chaves com chamadas grátis |
| `lampworks cacar "NICHO"` | Caça vídeos virais (`--idioma`, `--formato`, `--forcar`) |
| `lampworks angulos VIDEO_ID` | Cria 5 ideias novas com a IA (custa centavos) |
| `lampworks ideias listar` | Lista as ideias guardadas |
| `lampworks ideias guardar ANGULO_ID` | Manda um ângulo para produção |
| `lampworks cota` | Mostra a cota do YouTube usada hoje |
| `lampworks molde listar` | Lista os Moldes |
| `lampworks molde criar --nome "Canal"` | Cria um Molde (`--nicho`, `--formato`, `--estilo` ou `--arquivo molde.json`) |
| `lampworks molde ver ID` | Mostra o Molde completo em JSON |
| `lampworks molde aprender VIDEO` | Analisa um vídeo de referência (`--salvar` guarda o Molde) |
| `lampworks estilos` | Lista os estilos de edição |
| `lampworks ideias molde IDEIA_ID MOLDE_ID` | Leva uma ideia para um Molde |
| `lampworks produzir --ideia ID` | Põe ideias prontas na fila (ou `--molde ID --tema "..."`, ou `--demo`) |
| `lampworks produzir ... --agora` | Produz já, no terminal, e espera terminar |
| `lampworks fila listar` | Mostra a fila de produção |
| `lampworks fila rodar` | Produz tudo o que está na fila e sai |
| `lampworks video ID` | Mostra um vídeo: arquivo, thumbnails, metadados e checagem |
| `lampworks custo --videos 20` | Estima quanto um lote vai custar |
| `lampworks canais conectar` | Abre o login do Google e conecta um canal (`--monetizado`) |
| `lampworks canais listar` | Lista os canais conectados |
| `lampworks canais molde CANAL MOLDE` | Liga o canal a um Molde (`--idioma en` para canal irmão) |
| `lampworks postar VIDEO_ID` | Agenda no YouTube (`--quando "2026-12-20 18:00"`, `--canal`, `--enviar-ja`) |
| `lampworks upload listar` | Mostra a fila de publicações |
| `lampworks upload rodar` | Envia o que está na fila e confere o que já foi publicado |
| `lampworks upload reagendar ID "AAAA-MM-DD HH:MM"` | Muda a data de publicação |
| `lampworks upload cancelar ID` | Cancela (se já foi enviado, o vídeo fica privado) |
| `lampworks painel` | Receita, custo de IA, lucro e números por canal (`--mes AAAA-MM`, `--atualizar`) |
| `lampworks receita CANAL venda 150.00` | Lança uma venda (ou `parceria`) |
| `lampworks custo` | Gastos de IA do mês por vídeo e por canal + estimativa (`--videos 20`) |
| `lampworks piloto listar` | Mostra o piloto automático de cada Molde |
| `lampworks piloto configurar MOLDE --ligar --hora 07:00 --videos 2` | Liga e configura o piloto |
| `lampworks piloto rodar MOLDE` | Roda uma rodada do piloto agora |
| `lampworks mcp` | Liga o servidor MCP (para agentes de IA) |
| `lampworks instrucoes --molde ID --tema "..."` | Modo agente: regras e formato para o agente escrever o roteiro |
| `lampworks produzir --molde ID --roteiro roteiro.json` | Modo agente: produz com o roteiro escrito pelo agente (`--metadados`) |
| `lampworks angulos VIDEO --instrucoes` / `--arquivo angulos.json` | Modo agente: o agente escreve os ângulos |
| `lampworks molde atualizar ID --campos '{...}'` | Muda só alguns campos do Molde |
| `lampworks hermes instalar` | Registra no Hermes Agent e copia as skills (`--perfil NOME`) |

## Limites reais do YouTube

- A YouTube Data API dá, por padrão, **100 uploads e 100 buscas por dia** por projeto do Google Cloud,
  mais **10.000 unidades** para o resto (cada thumbnail gasta 50).
  Para mais, o Google pede uma auditoria.
- O YouTube pode **desmonetizar** conteúdo repetitivo ou feito em massa sem variação.
- O YouTube exige **marcar conteúdo realista feito com IA**. O LampWorks preenche esse campo no upload.

## Ajustes opcionais (arquivo .env)

| Nome | Para que serve | Padrão |
|---|---|---|
| `LAMPWORKS_MODELO_BARATO` | Modelo do Claude para tarefas simples (ângulos) | `claude-haiku-5-5` |
| `LAMPWORKS_MODELO_FORTE` | Modelo do Claude para roteiro (Fase 4) | `claude-opus-5-5` |
| `LAMPWORKS_DOLAR` | Cotação do dólar para mostrar custos em reais | `5.5` |
| `LAMPWORKS_COTA_UNIDADES` | Limite diário de unidades do YouTube | `10000` |
| `LAMPWORKS_COTA_BUSCAS` | Limite diário de buscas do YouTube | `100` |
| `LAMPWORKS_WHISPER_MODELO` | Modelo de transcrição (`tiny`, `base`, `small`, `medium`) | `base` |
| `LAMPWORKS_MODO_IA` | `agente` (o agente escreve, sem API paga) ou `api` (o app usa a chave do Claude) | `agente` |
| `LAMPWORKS_MODO` | Só no modo API: `completo` ou `economico` (roteiro mais barato) | `completo` |
| `LAMPWORKS_MODELO_ECONOMICO` | Modelo do roteiro no modo econômico | `claude-sonnet-5-5` |
| `LAMPWORKS_QUALIDADE` | `final` (1080p) ou `rapida` (540p, para testar) | `final` |
| `LAMPWORKS_PARALELO` | Vídeos produzidos ao mesmo tempo (1 ou 2) | `1` |
| `LAMPWORKS_IMAGEM_IA` | `openai` liga a IA de imagem (custa mais por vídeo) | desligada |
| `LAMPWORKS_PIPER_VOZ` | Voz do Piper (ex.: `pt_BR-faber-medium`) | por idioma |
| `LAMPWORKS_COTA_UPLOADS` | Limite diário de uploads do seu projeto | `100` |

## Vários canais com segurança

1. Use **um canal por Conta de Marca** do Google.
2. Conecte cada canal com seu **próprio login OAuth**. O LampWorks guarda um token por canal,
   cifrado (a chave fica no chaveiro do sistema ou num arquivo que só você lê).
3. Em canal novo, **comece devagar**: poucos vídeos por semana e aumente aos poucos.
4. Faça cada vídeo **diferente de verdade**: roteiro original, visuais variados, narração com valor.
5. Use só **música, imagem e vídeo com licença livre**.
6. Leia as [regras de monetização do YouTube](https://support.google.com/youtube/answer/1311392)
   antes de ativar a monetização.
7. **Nunca** crie contas falsas nem tente burlar limites da API.

## Fases do projeto

1. ✅ **Base:** estrutura, banco, tela inicial, configurações e teste de chaves.
2. ✅ **Ideias:** caçador de outliers com cache e contador de cota.
3. ✅ **Moldes:** perfis de canal, aprender com vídeo de referência e 14 estilos.
4. ✅ **Produção:** roteiro, voz, edição, thumbnail e metadados.
5. ✅ **Upload:** OAuth, envio, agendamento e fila.
6. ✅ **Painel e agentes:** Analytics, custos, CLI completa, servidor MCP e piloto automático.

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
