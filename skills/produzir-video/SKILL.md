---
name: produzir-video
description: Creative Director. Coordena os agentes do estúdio e escreve o roteiro, os metadados e a ARTE de cada cena (camadas SVG animadas e cenas 3D) e manda o LampWorks produzir o vídeo completo. Use quando pedirem para produzir, fazer ou gerar vídeos de um canal.
version: 5.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, video, animacao, 3d]
    category: lampworks
---

# Produzir vídeos com o LampWorks

Você é o diretor: escreve o roteiro e desenha cada cena. O LampWorks executa de graça e no computador:
anima as camadas SVG (câmera, profundidade, entradas e movimentos), renderiza cenas 3D no Blender,
faz a voz, a trilha original, os efeitos sonoros, as legendas, a edição e a checagem.

## Quando usar
- "Produz 2 vídeos do canal X", "faz um vídeo sobre a máquina a vapor para o Engenharia Antiga".

## 5.0 — o fluxo obrigatório (vale sobre o resto)
1. `preparar_skills(tipo_projeto, com_referencia)`: as skills profissionais do projeto (hyperframes-pro,
   motion-design, reverse-engineer-video...) ficam prontas no Hermes. Leia as que vierem.
2. Com referência: skill `reverse-engineer-video` (`estrutura_de_edicao`). História e falas NOVAS, estrutura copiada.
3. Roteiro (skill roteirista) + **roteiro de edição** (skill editor-de-video) em `roteiro.edicao`. O roteiro de
   edição é obrigatório: o que você não marcar, o Editor do LampWorks marca com as metas medidas.
4. `produzir_com_roteiro`: o vídeo é montado no HyperFrames (motor padrão, local) a partir do roteiro de edição.
5. `ver_roteiro_edicao` + `qa_do_video` + (com referência) `critica_cega`: skill controle-de-qualidade.
   P0 = reprovado: corrija e produza de novo. Só mostre à pessoa o que você mesmo aprovaria.

## Procedimento
1. Ache o Molde (`listar_moldes`). Ideias prontas: `listar_ideias` (status `pronta`).
2. `instrucoes_roteiro(molde_id, tema="...")`. Leia `regras`, `plano`, `formato_roteiro` e **`arte`**.
3. Escreva o roteiro: gancho na 1ª cena, frases curtas, fatos verificáveis, final do Molde.
4. **Desenhe cada cena** (`cenas[].arte`), sempre mostrando o que a narração diz:
   - 2 a 5 camadas `svg` com o `viewBox` indicado: fundo (profundidade 0) + elementos + destaque (1);
   - escolha `entrada` (surgir, deslizar, subir, crescer, desenhar), `movimento` (flutuar, girar, pulsar...)
     e `atraso_s` para revelar as coisas no ritmo da fala; varie a `camera` entre as cenas;
   - ponha `som` nas camadas que entram (impacto, mecanico, sino, vapor, clique...);
   - mantenha o mesmo traço e paleta em todas as cenas; deixe livre a área da legenda;
   - use `tecnica: "3d"` ou `"hibrida"` com `cena_3d` em 1 ou 2 cenas que ganham com 3D
     (engrenagens, máquinas, objetos girando). Confira `arte.3d.disponivel` antes.
5. Escreva os metadados (3 títulos, descrição, tags, hashtags, texto_thumb).
6. Use os agentes: roteirista (texto), storyboard (planos), animacao-2d (personagens e cenários),
   motion-graphics (números, mapas, datas), artista-3d (máquinas e lugares em 3D), diretor-de-audio.
   `storyboard_previa(molde_id, roteiro)` e olhe a folha; `planejar_video(molde_id, roteiro)` até `valido`.
7. `produzir_com_roteiro(molde_id, roteiro, metadados, ideia_id)`.
8. Acompanhe com `relatorio_producao(id)` a cada 1 ou 2 minutos até `estado: concluída`.
9. Se `com falhas`: leia `checagem` e as `cenas` reprovadas e mande só a cena corrigida com
   `corrigir_cena(video_id, cena, {"arte": {...}})`. Não refaça o vídeo inteiro.
10. Chame a skill controle-de-qualidade: `amostrar_quadros`, olhe, `avaliar_video`.
11. Informe: título, duração, caminho do arquivo e as técnicas usadas (do relatório, sem inventar).

## Regras
- Nunca copie personagens, logos ou imagens de terceiros. Desenhe tudo original.
- Cena sem arte e sem imagem reprova: o LampWorks não aceita fundo genérico.

## Canais irmãos (outros idiomas)
- Adapte o roteiro ao idioma (não traduza palavra por palavra) e chame `produzir_com_roteiro(..., idioma="en")`.

## Verificação
- `relatorio_producao` com `estado: concluída` e `checagem.ok: true`.

## 4.0 — antes de planejar
- `listar_capacidades`: use só técnicas validadas. Faltou técnica? Diga à pessoa e acione
  `desenvolvedor-de-capacidades` (não troque por template genérico sem autorização).
- Molde com `referencia_lock`: siga o bloco `reference_lock` de `instrucoes_roteiro` e, no fim, rode
  `comparar_com_referencia`.
- Fatos do roteiro: pesquise, registre com fonte (`registrar_conhecimento`) e marque incertezas ("cerca de").
- Avaliação final: `qa_tecnico` + `amostrar_quadros` (olhe) + `avaliar_por_dimensao` com evidências.

## Fila da aba Upload (5.2)
Quando a pessoa clicar em "Produzir tudo" (ou pedir "produza a fila"):
1. `fila_de_producao` → cada item traz `molde_em_texto` (nicho, objetivo, estilo da edição, estilo da thumb,
   produto, observações), o vídeo original e a `ideia_id`.
2. Para cada item: `instrucoes_roteiro(molde_id, ideia_id=...)`. Siga `molde_em_texto` à risca; com `produto`,
   anuncie no minuto pedido e no fim, com cenas da página de vendas (`capturar_pagina_produto`).
3. Roteiro NOVO na mesma estrutura do original (nunca tradução), roteiro de edição, thumbnail no estilo descrito
   com arte própria, metadados → `produzir_item(item_id, roteiro, metadados)`.
4. Não faça upload sozinho: o vídeo pronto vai para a Fila de Upload e a pessoa escolhe canal, dia e hora.
