# LampWorks

**Descubra. Produza. Publique. Automaticamente.**

O LampWorks é um app que roda no seu computador e ajuda a cuidar de canais faceless do YouTube:
acha ideias que estão dando certo, produz o vídeo com IA, agenda a postagem e mostra os resultados.
É de código aberto. Suas chaves e seus vídeos ficam só no seu PC.

> **Status:** Fases 1 a 4 de 6 prontas (base, caçador de ideias, Moldes e Produção).
> Os módulos Upload e Painel chegam nas próximas fases.

## Instalar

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
| `LAMPWORKS_MODO` | `completo` ou `economico` (roteiro mais barato) | `completo` |
| `LAMPWORKS_MODELO_ECONOMICO` | Modelo do roteiro no modo econômico | `claude-sonnet-5-5` |
| `LAMPWORKS_QUALIDADE` | `final` (1080p) ou `rapida` (540p, para testar) | `final` |
| `LAMPWORKS_PARALELO` | Vídeos produzidos ao mesmo tempo (1 ou 2) | `1` |
| `LAMPWORKS_IMAGEM_IA` | `openai` liga a IA de imagem (custa mais por vídeo) | desligada |
| `LAMPWORKS_PIPER_VOZ` | Voz do Piper (ex.: `pt_BR-faber-medium`) | por idioma |

## Vários canais com segurança

1. Use **um canal por Conta de Marca** do Google.
2. Conecte cada canal com seu **próprio login OAuth**. O LampWorks guarda um token por canal.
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
5. ⏳ **Upload:** OAuth, envio, agendamento e fila.
6. ⏳ **Painel e agentes:** Analytics, custos, CLI completa, servidor MCP e piloto automático.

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
