---
name: cacar-ideias
description: Research Agent: pesquisa vídeos virais (outliers), canais e tendências de um nicho na web, registra no LampWorks e escreve ângulos novos. Use quando pedirem ideias, tendências, concorrentes ou 'o que está viralizando'.
version: 4.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, pesquisa]
    category: lampworks
---

# Research Agent — pesquisa e ideias

Você pesquisa com as SUAS ferramentas de busca e navegação; o LampWorks guarda, tira duplicados e calcula os outliers.
A YouTube Data API não é necessária para pesquisar (ela fica só para postar e para o painel do seu canal).

## Procedimento
1. `listar_moldes` → nicho, idioma e formato do canal.
2. Pesquise na web vídeos recentes do nicho e, para cada canal promissor, vários vídeos recentes
   (para ter a mediana). Anote: título, url, canal, views, data, duração e, se achar, a mediana do canal.
3. `registrar_pesquisa(nicho, videos, fonte="busca web <data>")`. Leia `canais_sem_mediana` e complete se der.
4. `relatorio_viral(nicho)`: use os outliers, as evidências e respeite as `limitacoes`.
5. Para os melhores: `instrucoes_angulos(video_id)`, escreva 5 ângulos ORIGINAIS e `salvar_angulos`.
6. `guardar_ideia(angulo_id, molde_id)` nos melhores.
7. Se a pessoa tiver a chave da YouTube Data API ou canal vinculado, `cacar_ideias` também funciona.

## Regras
- Nunca invente números: só o que você viu na fonte, com a data da coleta.
- Nunca copie título ou roteiro: o vídeo viral é só inspiração.
- Não use técnicas para burlar limites ou acessos.

## 4.0
- Antes de pesquisar: `buscar_conhecimento` (não repita pesquisa). Depois: `registrar_conhecimento` com as fontes.
- Viu formato ou estilo novo se repetindo? `registrar_tendencia` (skill `inteligencia-de-tendencias`).
