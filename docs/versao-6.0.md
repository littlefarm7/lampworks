# LampWorks 6.0 — motores reais, direção visual por cena e QA visual

A 6.0 responde à auditoria (`docs/auditoria-6.0.md`): o LampWorks deixa de desenhar o vídeo em SVG e passa a
**coordenar motores reais**, guardando um projeto audiovisual por vídeo. O agente decide **como** cada cena é
feita (ficha de direção visual); os motores fazem; o QA visual olha a folha de quadros e reprova o que parece slide.

## 1. Camada de motores (`lampworks/motores/`)

Todos os adaptadores têm a mesma interface:

| Método | O que faz |
|---|---|
| `detectar()` | instalado? versão? CLI? MCP? o que falta? |
| `capacidades()` | operações e capacidades do motor |
| `criar_projeto(pasta, ...)` | prepara a pasta do motor dentro da cena |
| `executar(pasta, operacoes)` | roda operações declarativas, uma a uma, e registra cada uma em `motor/operacoes.jsonl` |
| `previa(t)` | um quadro (ou folha) para olhar antes do render final |
| `renderizar(perfil)` | o arquivo final |
| `erros()` | falhas registradas no log |
| `cancelar()` | flag `motor/cancelar.flag`: para antes da próxima operação |

**Caixa de areia:** todo caminho vindo de fora passa por `resolver_caminho(pasta, relativo)`: só aceita caminho
relativo e dentro da pasta do projeto (recusa absoluto, `..` e link simbólico que escapa). Motor externo nunca
recebe código do agente: só operações declaradas e validadas pelo adaptador.

| Adaptador | Motor | Faz | Estado neste PC sem instalar |
|---|---|---|---|
| `arquivo` | Openverse, Commons, NASA, The Met, Pexels, Pixabay | filmagem/foto real (imagem **e** vídeo) com licença e crédito | integrado |
| `ativos3d` | Poly Haven (CC0), NASA 3D Resources | modelos, HDRI e texturas livres, com crédito | integrado |
| `blender` | Blender headless | `cena_3d` declarativa validada → PNGs → MP4 pelo FFmpeg | precisa do Blender (4.2 LTS recomendado) |
| `effectcraft` | `effectcraft-cli` 0.26.0 | composição, VFX, motion graphics, tipografia, partículas | instalar em **Motores** / `instalar_motor` |
| `anicraft` | `anicraft-cli` 0.3.0 | animação 2D vetorial (tweens, símbolos, SVG/XFL) | instalar em **Motores** / `instalar_motor` |
| `filmcraft` | `filmcraft-cli` 0.21.1 | montagem, cor, mixagem e export final H.264 | instalar em **Motores** / `instalar_motor` |
| `ffmpeg` | FFmpeg embutido | cenas a partir de imagem/vídeo, cortes, junções, conversões e **reserva** | sempre pronto |
| `hyperframes` | HyperFrames local | HTML animado + GSAP (legendas, tipografia) | quando o HyperFrames local está pronto |

### Instalação dos motores externos (`lampworks/motores/instalacao.py`)

- Versão **fixa** + **SHA-256** do pacote oficial de cada plataforma (Linux x86_64/aarch64, macOS universal,
  Windows x64). O download só acontece com o "sim" da pessoa: `instalar_motor(nome, confirmado=True)` no MCP,
  `lampworks instalar-motor NOME --sim` na CLI ou o botão com confirmação na tela **Motores**.
- O pacote é conferido pelo SHA-256 antes de extrair; se não bater, nada é instalado. A extração recusa caminho
  suspeito (`..`, absoluto, link que escapa) e vai para `ferramentas/<motor>/` na pasta de dados.
- O adaptador encontra o CLI na pasta do LampWorks, no PATH ou em `LAMPWORKS_<NOME>_CLI`.

### Reserva e plano B

Cada ficha tem **motor** e **plano B** (diferente). Se o principal não estiver instalado ou falhar, o próximo
candidato disponível entra sozinho; a tentativa (motor, ok/erro) fica em `versoes/vN/resultado.json` e o
`produzir_cena` devolve `plano_b: true`. O FFmpeg é a última reserva: usa mídia que esteja em `assets/` ou, no
último caso, gera um cartão com o texto da cena (registrado como `cartao: true` para o QA reprovar).

## 2. Direção visual por cena (`lampworks/direcao_visual.py`)

`FichaCena` (o campo `cenas[].direcao` do roteiro ou `cenas/NN/ficha.json` do projeto):

- `objetivo`, `o_que_ver` (o que o espectador precisa ver), `linguagem`
  (`arquivo | reconstrucao_3d | animacao_2d | motion_graphics | hibrida`), `camera`, `movimento`, `luz`,
  `paleta` (hex), `duracao_s`, `som`, `motor`, `plano_b`, `busca` (em inglês), `texto`, `notas`, `dados`.

Regras automáticas:
- assunto real → `arquivo` ou `reconstrucao_3d`; dado → `motion_graphics`; nunca formas genéricas no lugar do objeto;
- cada linguagem tem uma cadeia de motores (`MOTORES_POR_LINGUAGEM`) e o motor precisa combinar com a linguagem;
- o plano B precisa ser diferente do principal; `validar(ficha, disponiveis)` já sugere o plano B se o motor faltar;
- `sugerir(visual, narracao, busca, duracao_s, texto)` dá uma ficha inicial (usada por `projeto_de_roteiro`);
- `guia()` é o texto que vai para `instrucoes_roteiro()["direcao_visual"]`.

O formato antigo `cenas[].arte` (camadas SVG / cena_3d) continua aceito como **legado 5.x** no pipeline
`produzir_com_roteiro`; na 6.0 o padrão é a ficha + motores.

## 3. Projeto audiovisual (`lampworks/projeto.py`)

`pasta_dados()/projetos/<id>/`:

```
projeto.json          manifesto (formato, resolução, fps, cenas, montagem, final)
cenas/01/
    ficha.json        direção visual da cena
    assets/           mídia baixada + .json de licença e crédito; LICENCAS.json
    motor/            cena_3d.json / .ecproj / .anicraft / operacoes.jsonl / hf/
    render.mp4        último render da cena
    versoes/v1/       ficha.json, render.mp4, previa.jpg, folha.jpg, quadros/q*.jpg,
                      resultado.json, avaliacao.json (e avaliacoes.json)
    versoes/v2/       cada reconstrução cria uma versão nova; a anterior NUNCA é apagada
montagem.fcproj       projeto do FilmCraft (quando ele monta)
montagem.json         como a montagem foi feita (motor, cenas, erro do FilmCraft)
final.mp4 / final.json
```

## 4. Produção, QA visual e montagem (`lampworks/producao_projeto.py`)

Fluxo do agente:

1. `dirigir_cena(projeto_id, cena, ficha)` → valida e salva `cenas/NN/ficha.json` (mostra avisos de motor/plano B).
2. `produzir_cena(projeto_id, cena)` (ou `produzir_projeto`) → escolhe o motor da ficha (ou plano B), cria uma
   versão nova, adquire mídia/ativos com licença e gera `render.mp4` + `folha.jpg` (6 quadros) + `previa.jpg`.
3. `previa_cena(projeto_id, cena)` → devolve a folha de quadros e os 6 critérios do QA visual. **O agente abre a
   folha** (imagem) antes de avaliar.
4. `avaliar_cena(projeto_id, cena, nota, aprovado, problemas, evidencias, criterios)` → grava `avaliacao.json` e
   marca a versão como `aprovada` ou `reprovada`. Critérios: `assunto_visivel`, `variedade`, `profundidade`,
   `luz`, `movimento_real`, `sem_repeticao_generica`.
5. Reprovada → `reconstruir_cena(projeto_id, cena, linguagem=..., motor=..., motivo=..., dados=...)` → escolhe
   outra técnica/motor (o próximo disponível se não for dito), cria a versão seguinte e devolve a comparação de
   todas as versões (motor, nota, status, motivo).
6. `montar_no_filmcraft(projeto_id, perfil="padrao", forcar_ffmpeg=False)` → com FilmCraft instalado: importa os
   renders das cenas, posiciona em sequência na trilha V1 (`timeline.place`) e exporta `final.mp4`; se faltar ou
   falhar, a reserva em FFmpeg junta os clipes e grava o motivo em `erro_filmcraft`. Tudo fica em `final.json`.

Operações por motor em `dados` da ficha:
- Blender: `{"cena_3d": {...}}` (objetos, ambiente, luzes, câmera, animação — formato validado do 3.0 em diante).
- EffectCraft: `{"operacoes": [{"comando": "layer.newSolid", "params": {...}}, {"op": "set", ...}]}`
  (`COMANDOS_CONHECIDOS` no adaptador; comandos fora da lista são recusados).
- AniCraft: `{"operacoes": [{"comando": "draw.rect", "params": {...}}]}`.
- Arquivo: `{"preferir_video": true, "tipo_midia": "video"}` (opcional) ou `{"midia": "assets/arquivo.jpg"}` para
  usar mídia já adquirida.
- HyperFrames: `{"html": "<html>..."}` ou `operacoes` (`escrever_arquivo`, `copiar_midia`, `renderizar`).
- FFmpeg (reserva): `{"midia": "assets/..."}`; sem mídia, cartão com `texto`/`o_que_ver`.

## 5. Portas: MCP, CLI e tela

**MCP (16 ferramentas novas/ampliadas):** `motores_disponiveis` (agora com todos os 8 motores), `instalar_motor`
(pede `confirmado=true`), `criar_projeto_audiovisual`, `listar_projetos`, `ver_projeto`, `projeto_de_roteiro`,
`dirigir_cena`, `produzir_cena`, `produzir_projeto`, `previa_cena`, `avaliar_cena`, `reconstruir_cena`,
`cancelar_cena`, `montar_no_filmcraft`, `buscar_ativos3d`, `adquirir_ativo3d`.

**CLI:** `lampworks motores --json`, `lampworks instalar-motor NOME [--sim]`, e o sub-app `lampworks projeto`:
`criar`, `listar`, `ver`, `do-roteiro`, `dirigir`, `produzir`, `produzir-tudo`, `previa`, `avaliar`,
`reconstruir`, `montar`, `cancelar-cena`.

**Telas novas:**
- **Produção** (`/producao`): projetos audiovisuais; abrir um projeto (`/producao/p/<id>`) mostra as cenas com
  motor, linguagem, plano B, versões, folha de quadros, nota do QA, formulários de ficha/avaliação/reconstrução,
  botões produzir/produzir tudo/montar e o vídeo final.
- **Motores** (`/motores`): estado de cada motor (instalado, versão, CLI, MCP, capacidades, o que falta), links
  oficiais e instalação dos externos com confirmação e tamanho do download.

**Navegação 6.0 (6 abas principais):** Produção, Ideias, Moldes, Publicação, Números, Motores. Em "Mais":
Começar, Hermes, Canais, Lab, Ajustes.
- **Números** junta Início, Resultados e Painel numa tela só (`/`, `/painel`, `/analytics`): métricas, gráfico,
  canais, totais de 28/7 dias, cartões por canal, vendas Kiwify/CSV, receita manual e pedidos do Hermes.
- **Publicação** (`/upload`) tem abas Produção, Fila de Upload, Agendados e **Vídeos** (fluxo 5.x + link para o
  Estúdio). O fluxo 5.x de vídeos fica em `/producao/classico` (link em Produção e Publicação).
- O link da aba antiga de Ideias e o segundo link de formulário de Molde saíram da navegação; a busca simples
  (`/ideias/simples`) e o formulário completo (`/moldes/novo`, agora "Campos avançados") continuam por link direto.
- **Monocromático de volta:** `--acento` e `--verde-ok` apontam para o texto; o antigo botão vermelho agora é o
  mesmo botão primário; acabaram o azul dos gráficos e o roxo do ponto do agente. Erro continua com `--erro`.
- **Layout:** caixas de métrica com `minmax(0, 1fr)`, valor sem quebra, notas em `flex-wrap`, cartões por canal
  sem corte de texto e sem colunas fixas que espremem.

## 6. Skills novas (`skills/`)

`lampworks-direcao-visual`, `lampworks-blender`, `lampworks-effectcraft`, `lampworks-filmcraft`,
`lampworks-ativos`, `lampworks-qa-visual` (registradas em `hermes.SKILLS`, em `skills_catalogo.EMBUTIDAS` e em
`SEMPRE`; `preparar()` já as indica em `leia_primeiro`).

## 7. Variáveis opcionais novas (`.env` / ambiente)

- `LAMPWORKS_BLENDER` — caminho do Blender (se não estiver no PATH).
- `LAMPWORKS_FILMCRAFT_CLI`, `LAMPWORKS_EFFECTCRAFT_CLI`, `LAMPWORKS_ANICRAFT_CLI` — caminho alternativo do CLI.
- `LAMPWORKS_3D_AMOSTRAS`, `LAMPWORKS_3D_ESCALA`, `LAMPWORKS_3D_FPS` — já existiam para o Blender.

## 8. Testes

Suíte completa: `.venv/bin/pytest`. Novos arquivos:
- `tests/test_motores60.py` — interface comum, caixa de areia, FFmpeg, arquivo (mock), ativos 3D (mock), SHA-256 e
  extração segura, adaptadores FilmCraft/EffectCraft com CLI falso, AniCraft sequência→MP4.
- `tests/test_projeto60.py` — ficha/sugestão/validação, projeto e versões, fluxo completo arquivo→QA→reconstrução→
  montagem, plano B automático, falha total marcando erro, montagem com FilmCraft falso, roteiro→projeto.
- `tests/test_portas60.py` — MCP (16 ferramentas e fluxo completo), CLI (motores, projeto, instalar-motor), skills.
- `tests/test_web60.py` — navegação nova, Números unificados, monocromático, Produção/Motores, fluxo web completo,
  aba Vídeos de Publicação.
