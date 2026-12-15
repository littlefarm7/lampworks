# LampWorks

**Descubra. Produza. Publique. Automaticamente.**

O LampWorks é um app que roda no seu computador e ajuda a cuidar de canais faceless do YouTube:
acha ideias que estão dando certo, produz o vídeo com IA, agenda a postagem e mostra os resultados.
É de código aberto. Suas chaves e seus vídeos ficam só no seu PC.

> **Status:** Fases 1 e 2 de 6 prontas (base, configurações e caçador de ideias).
> Os módulos Moldes, Produção, Upload e Painel chegam nas próximas fases.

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

## Onde ficam seus dados

| Sistema | Pasta |
|---|---|
| Linux | `~/.local/share/lampworks` |
| Windows | `%APPDATA%\LampWorks` |

Lá ficam o banco (`lampworks.db`), as chaves (`.env`), os vídeos, as músicas e os logins do Google.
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
3. ⏳ **Moldes:** perfis de canal, aprender com vídeo de referência e 14 estilos.
4. ⏳ **Produção:** roteiro, voz, edição, thumbnail e metadados.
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
