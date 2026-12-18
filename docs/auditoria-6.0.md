# Auditoria técnica para o LampWorks 6.0 (fases A, B e C)

Data: 18/12/2026. Base: commit `c60442e` (5.2.0). Nada da estrutura foi alterado ainda.

Legenda de estado: **FUNCIONA** (testado agora) · **PARCIAL** · **SÓ DOCUMENTADO** · **NÃO TESTADO** · **NÃO EXISTE**.

---

## Fase A — Por que os vídeos parecem slides animados

O vídeo da Voyager **não está nesta sessão** (os únicos vídeos enviados são 2 referências de edição e 2 vídeos
de outro criador). A análise usa o código e os vídeos de demonstração que o próprio pipeline produziu
(`demo51`, mesma arquitetura).

### Causa 1 — o padrão de toda cena é "desenhar com código"
- `producao/roteiro.py:194`: `Arte.tecnica` tem padrão **`animacao_2d`**.
- `roteiro.guia_arte()` manda o agente "desenhar com path, rect, circle, polygon, gradientes e text" em 2 a 5
  camadas SVG. O agente (um modelo de linguagem) escreve SVG à mão: o resultado são **círculos, linhas, cartões e
  títulos**. É exatamente o "documentário feito de formas geométricas".
- `producao/primitivas.py` (596 linhas) acrescenta personagens de bastão, gráficos, partículas desenhadas em
  código. Útil para infográfico, inadequado para documentário.

### Causa 2 — quando não há arte, a imagem é parada
- `visuais.obter()`: ordem Pexels → Pixabay → bancos abertos (**só `tipo="imagem"`**) → **`desenhar()`**, que é
  texto + rabiscos feitos com PIL (`Visual(..., "codigo", "Cena desenhada pelo LampWorks")`).
- Vídeo de banco só entra com chave da Pexels/Pixabay. Sem elas, toda cena é **foto parada com zoom** (Ken Burns).
- Não existe busca de **filmagem de arquivo** (NASA Images tem vídeo, mas o pipeline pede só imagem).

### Causa 3 — o 3D existe, mas é feito de primitivas e quase nunca é escolhido
- `motor3d.py` + `blender_cena.py` (454 linhas): **FUNCIONA** com Blender headless, mas a cena é montada com
  `primitive_cube/sphere/cylinder`; o "boneco" é feito de cilindros e esferas.
- Importar glTF/OBJ/FBX existe (`blender_cena.importar`), mas **não existe aquisição de modelos 3D**
  (`midia_busca` busca imagem, vídeo e áudio; nenhum banco de modelos, HDRI ou textura).
- O 3D só roda se o agente escrever `tecnica: "3d"` e uma `cena_3d` inteira em JSON. Na prática, nunca.
- Sem iluminação por HDRI, sem materiais PBR com textura, sem denoiser (o Blender do Debian/Ubuntu é
  compilado **sem OpenImageDenoise**: testado agora, `Error: Build without OpenImageDenoiser`).

### Causa 4 — o "editor" é uma página HTML
- `hf_compositor.py` (737 linhas): monta o vídeo no HyperFrames (HTML + GSAP). Ótimo para tipografia e
  legenda; não é um editor de vídeo. Não tem correção de cor por plano, mixagem por faixa, efeitos de
  composição, máscaras, 3D, partículas reais.
- Como o compositor é bom em **texto**, o Editor automático (`edicao.py`) enche cada cena de títulos,
  números e cartões: reforça a cara de apresentação.

### Causa 5 — o controle de qualidade aprova o que é tecnicamente correto
- `qa_video.py` mede: contraste, área segura, tempo de leitura, quadro preto, volume, ritmo.
- **Não mede**: se a imagem mostra o assunto, variedade visual, repetição de elementos genéricos, profundidade,
  iluminação, movimento real dentro do plano. Um vídeo só de cartões passa com P0 = 0 (aconteceu no `demo51`).
- Não existe "reconstruir cena reprovada com outra técnica". O QA só reprova o vídeo inteiro.

### Estado de cada parte

| Parte | Estado | Evidência |
|---|---|---|
| Pipeline de produção (`producao/__init__.py`, 1.017 linhas) | FUNCIONA | 257 testes passam |
| Motor 2D (SVG em camadas) | FUNCIONA | é a causa do visual de slide |
| Motor 3D (Blender por JSON) | PARCIAL | renderiza; só primitivas; sem assets; quase nunca escolhido |
| HyperFrames (montagem) | FUNCIONA | bom para texto, não é NLE |
| Busca de mídia (Openverse, Commons, NASA, Met, Pexels, Pixabay) | PARCIAL | só imagem no pipeline; The Met responde 410 |
| Navegador (Chrome headless) | NÃO TESTADO | o certificado do proxy deste ambiente bloqueia |
| Efeitos sonoros reais CC0 | FUNCIONA | 3 takes por efeito |
| Mixagem (2 passadas, -14 LUFS) | FUNCIONA | medido, não ouvido |
| QA técnico do vídeo | FUNCIONA | não julga qualidade visual |
| QA de qualidade visual / reconstrução de cena | NÃO EXISTE | |
| Direção visual por cena (escolher técnica/motor) | NÃO EXISTE | `diretor.tecnica_da_cena` só lê o que o agente pôs |
| Aquisição de modelos 3D, HDRI, texturas | NÃO EXISTE | |
| Servidor MCP do LampWorks | FUNCIONA | 123 ferramentas |
| Skills para o Hermes | PARCIAL | 49 pastas `SKILL.md`; formato não verificado contra o Hermes real nesta sessão |
| FilmCraft / EffectCraft / AniCraft | NÃO EXISTE no LampWorks | testados à parte (fase B) |

### Interface (testada: 63 páginas abertas, nenhuma dá erro 4xx/5xx; os problemas são de coerência)
1. **Três telas de dinheiro com números diferentes**: Início ("Receita do mês"), Resultados e Painel. Resultados
   e Início ignoram as vendas importadas (tabela `Venda`, nova na 5.2); o Painel soma. Mesmos dados, totais
   diferentes.
2. **Quatro lugares para "vídeos"**: Upload, Publicação antiga, Vídeos e Estúdio. Não fica claro onde se acompanha
   uma produção.
3. **Duas abas Ideias** (nova e "simples") e dois formulários de Molde (painel lateral e "Editar tudo").
4. **Identidade quebrada**: a 5.2 trouxe acento vermelho; a identidade do LampWorks é monocromática. As telas
   antigas ficaram com botões brancos e as novas com vermelho.
5. **Quebra de layout**: nas caixas de métrica de Início e Resultados o texto quebra uma palavra por linha
   ("Ver / canais", "AdSense / R$ / 430,10").
6. Telas novas (Upload, Painel) sem título; antigas com título grande: hierarquia inconsistente.
7. Nenhuma tela mostra **qual motor fez cada cena**, nem o progresso real da produção por etapa e por cena.

---

## Fase B — Pesquisa técnica dos motores (feita agora, nesta máquina Linux)

### FilmCraft 0.21.1 (github.com/storytold/filmcraft)
- Editor não linear em Rust. Licença **MIT OU Apache-2.0**. Alfa: "~56% pronto para trabalho real".
- CLI `filmcraft-cli` com **748 comandos**; MCP `filmcraft-cli mcp --headless` (stdio).
- **TESTADO E FUNCIONA**: criar projeto `.fcproj`, importar mídia, `timeline.place` de 2 planos, exportar H.264
  1280×720 com áudio: 7 s exportados em **4,1 s** (CPU).
- Atenção: o MCP headless **"não é confinado a pastas"** (documentação oficial). O LampWorks não pode entregar
  esse MCP cru ao agente; precisa de um adaptador que valida caminhos.
- Exporta H.264 por software; H.265 só por hardware. Linux é menos testado que macOS (dito pelo projeto).

### EffectCraft 0.26.0 (github.com/storytold/effectcraft)
- Composição, motion graphics e VFX: 766 comandos, **308 efeitos**, câmeras e luzes 3D, expressões, partículas.
  MIT OU Apache-2.0. Alfa: "~45% pronto para produção", primeiro commit em 01/10/2026.
- CLI com `render`, `render-frame`, `set` de propriedade por caminho, templates `.ectemplate` com valores, MCP.
- **TESTADO E FUNCIONA**: render do projeto demo, 300 quadros em **3,5 s** (render por software, CPU).

### AniCraft 0.3.0 (github.com/storytold/anicraft)
- Animação 2D vetorial (estilo Animate): timeline, tweens, símbolos, importa SVG e XFL. MIT OU Apache-2.0.
- **Alfa inicial, "ainda não para produção"** (dito pelo projeto).
- **TESTADO E FUNCIONA**: render de quadro do exemplo. É ferramenta 2D: não substitui 3D.

### Blender
- Instalado aqui: 4.0.2 (pacote Ubuntu). **Cycles por CPU funciona headless**: 720p, 32 amostras, 2,3 s
  (cena simples, 4 núcleos). **EEVEE não roda neste container** (sem `libEGL`, sem GPU); na sua máquina deve rodar
  pela RX 5500 XT (Mesa/OpenGL): NÃO TESTADO.
- O pacote do Debian/Ubuntu vem **sem OpenImageDenoise**. Recomendação: Blender **4.2 LTS oficial** (tarball do
  blender.org) na sua máquina, que traz o denoiser.
- GPU: a RX 5500 XT é RDNA1 (gfx1012). O Cycles por HIP exige RDNA2 ou mais nova: **Cycles vai rodar na CPU**
  (Xeon de 14 núcleos/28 threads). EEVEE usa a GPU. Perfil proposto: prévia em EEVEE, final em EEVEE ou Cycles CPU.
- **blender-mcp (ahujasid)** avaliado e **reprovado** para o LampWorks: licença mudou para **GPL-3**, envia
  **telemetria**, exige o Blender aberto com addon e socket na porta 9876, e a ferramenta principal é
  `execute_code` (`exec()` de Python arbitrário). Proposta: adaptador próprio, headless, com operações
  declarativas e validadas (o caminho que o LampWorks já usa, ampliado).

### Outros
- FFmpeg: já embutido. **FUNCIONA**.
- OpenTimelineIO: FilmCraft importa/exporta OTIO: útil como formato de troca entre motores.
- ComfyUI e modelos generativos: 16 GB de RAM e RX 5500 XT (8 GB, sem ROCm oficial) não rodam modelos de vídeo
  locais com qualidade. Só como opção externa, ligada pela pessoa.
- Manim, OpenToonz, Krita: não acrescentam ao documentário mais que Blender + EffectCraft + FilmCraft agora.

---

## Fase C — Arquitetura proposta (6.0)

### Princípio
O LampWorks deixa de desenhar o vídeo. Ele **coordena motores reais** e guarda o projeto. O agente decide
**como** cada cena é feita; os motores fazem.

### Camada de motores (`lampworks/motores/`)
Um adaptador por software, todos com a mesma interface:
`detectar()` (instalado? versão? CLI? MCP?) · `capacidades()` · `criar_projeto()` · `executar(operacoes)` ·
`previa(t)` · `renderizar(perfil)` · `erros()` · `cancelar()`. Todo caminho passa por uma **caixa de areia**
(só a pasta do projeto) e toda operação fica num log por cena.

| Adaptador | Motor | Faz |
|---|---|---|
| `arquivo` | Openverse/Commons/NASA (imagem **e vídeo**), Pexels/Pixabay | filmagem e foto real, com licença |
| `blender` | Blender headless (Python próprio, operações declaradas) | reconstrução 3D, câmera, luz, render |
| `ativos3d` | NASA 3D Resources (domínio público), Poly Haven (CC0: HDRI, texturas, modelos) | modelos, HDRI, materiais |
| `effectcraft` | `effectcraft-cli` | composição, VFX, tipografia, partículas sobre o render |
| `anicraft` | `anicraft-cli` | animação 2D quando a linguagem pedir ilustração |
| `filmcraft` | `filmcraft-cli` | montagem, cor, mixagem, export final |
| `ffmpeg` | embutido | conversões, reserva |
| `hyperframes` | já existe | legendas e tipografia (vira um motor entre outros) |

### Direção visual por cena (`direcao_visual`)
Antes de produzir, cada cena recebe uma ficha: objetivo, o que o espectador precisa ver, linguagem (arquivo,
reconstrução 3D, 2D, motion graphics), câmera e movimento, luz, paleta, duração, som, **motor escolhido** e
**plano B**. O padrão deixa de ser SVG. Regra: assunto real → arquivo real ou reconstrução 3D; dado → gráfico
no EffectCraft; nunca formas genéricas no lugar do objeto.

### Projeto audiovisual
`projeto/` com `cenas/NN/` (ficha, assets com licença, arquivos do motor, prévias, versões), `montagem.fcproj`
e o vídeo final. Cada cena tem versões; reconstruir não apaga a anterior.

### QA visual por cena
Folha de quadros por cena + critérios (assunto visível, variedade, profundidade, luz, movimento real, elemento
genérico repetido). O agente olha e dá nota; reprovada → nova técnica/motor → novo render → comparação.

### Hermes
Ferramentas MCP de alto nível do LampWorks (`motores_disponiveis`, `dirigir_cena`, `produzir_cena`,
`previa_cena`, `avaliar_cena`, `reconstruir_cena`, `montar_no_filmcraft`, ...), não os MCPs crus dos motores.
Skills novas (`lampworks-blender`, `lampworks-effectcraft`, `lampworks-filmcraft`, `lampworks-direcao-visual`,
`lampworks-ativos`, `lampworks-qa-visual`, ...) no formato `SKILL.md` que o Hermes já carrega do LampWorks.

### Interface
Uma tela **Produção** (por projeto): cenas em fila com o motor de cada uma ("Cena 02 — Blender + EffectCraft"),
prévia, nota do QA, versões e erros. Uma tela **Motores**: instalado, versão, CLI/MCP, dependências faltando.
Juntar Início/Resultados/Painel num só lugar de números; juntar Vídeos/Estúdio/Upload. Voltar ao monocromático.

### Instalação dos motores
FilmCraft, EffectCraft e AniCraft: baixar o `.tar.gz` oficial da release (versão fixa, conferida por SHA-256),
para a pasta de dados do LampWorks, com o seu "sim". Blender: oficial 4.2 LTS recomendado; o do sistema serve.

### Riscos
- FilmCraft, EffectCraft e AniCraft são **alfa**. Podem quebrar entre versões: por isso versão fixa + testes
  de cada adaptador + reserva em FFmpeg/HyperFrames.
- Render 3D na CPU é lento para cenas longas: prévia em baixa resolução, final por perfil (720p/1080p,
  amostras), em lotes.
- O vídeo final de teste (Voyager) precisa de um modelo 3D com licença: o da NASA é de domínio público
  (a conferir na hora de baixar).
