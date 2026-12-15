---
name: produzir-video
description: Escreve o roteiro e os metadados de um vídeo e manda o LampWorks produzir (voz, imagens, edição, legendas, thumbnail). Use quando pedirem para produzir, fazer ou gerar vídeos de um canal.
version: 2.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, video]
    category: lampworks
---

# Produzir vídeos com o LampWorks

Você escreve; o LampWorks executa de graça (voz Edge, fotos do Pexels ou cenas desenhadas, FFmpeg).

## Quando usar
- "Produz 2 vídeos do canal X", "faz um vídeo sobre polvos para o Fatos Incríveis".

## Procedimento
1. Ache o Molde (`listar_moldes`). Para ideias prontas: `listar_ideias` (status `pronta`).
2. `instrucoes_roteiro(molde_id, ideia_id=...)` ou `instrucoes_roteiro(molde_id, tema="...")`.
   Leia `regras`, `plano` (quantas cenas e palavras) e `formato_roteiro`.
3. Escreva **você** o roteiro no formato pedido:
   - gancho forte na 1ª cena, frases curtas, final em loop ou chamada para ação (conforme as regras);
   - `busca_banco` em inglês (2 a 4 palavras) para achar fotos;
   - nada de fatos inventados.
4. Revise com a lista `revise_antes_de_enviar` e corrija.
5. Escreva os metadados (3 títulos, descrição, tags, hashtags, texto_thumb) no `formato_metadados`.
6. Opcional: se você tiver uma ferramenta de imagem, gere imagens e ponha o caminho em `cenas[].imagem`
   e `imagem_thumb`.
7. `produzir_com_roteiro(molde_id, roteiro, metadados, ideia_id)`.
8. Acompanhe com `ver_video(id)` a cada 1 ou 2 minutos até `status: pronto`.
9. Informe: título, duração e caminho do arquivo. Se `status: erro`, leia o `erro` e corrija o roteiro.

## Canais irmãos (outros idiomas)
- Escreva o roteiro adaptado ao outro idioma (não traduza palavra por palavra) e chame
  `produzir_com_roteiro(..., idioma="en")`.

## Verificação
- `ver_video` com `status: pronto` e `checagem.ok: true`.
