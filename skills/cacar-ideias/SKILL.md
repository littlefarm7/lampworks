---
name: cacar-ideias
description: Caça vídeos virais (outliers) num nicho do YouTube com o LampWorks e escreve ângulos novos para um canal. Use quando pedirem ideias, temas ou "o que está viralizando" num nicho ou canal, ou numa rotina diária de caça.
version: 2.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, ideias]
    category: lampworks
---

# Caçar ideias com o LampWorks

Você pensa e escreve; o LampWorks busca no YouTube. Nada aqui gasta crédito de API (só a cota grátis do YouTube).

## Quando usar
- "Me dá ideias para o canal X", "o que está viralizando em curiosidades?", rotina agendada de caça.

## Procedimento
1. `listar_moldes` → pegue `id`, `nicho`, `idioma` e `formato` do canal.
2. `cacar_ideias(nicho, idioma, formato)` com `shorts` se o Molde for `short`, senão `longos`.
3. Escolha os vídeos mais promissores (multiplicador alto, recentes, que combinam com o canal).
4. Para cada um: `instrucoes_angulos(video_id)` e escreva **você** 5 ângulos novos
   (título, gancho dos 3 primeiros segundos, por que funciona). Inspire-se no tema, nunca copie título ou roteiro.
5. `salvar_angulos(video_id, angulos)`.
6. Guarde os melhores: `guardar_ideia(angulo_id, molde_id)`. Eles ficam "prontos" para a skill produzir-video.

## Regras
- Nunca copie título, roteiro ou imagens do vídeo viral: ele é só inspiração de tema e ângulo.
- Ângulos diferentes entre si e com valor próprio (o YouTube pune conteúdo repetitivo).

## Verificação
- `listar_ideias` mostra as ideias novas com `status: pronta` e o `molde_id` certo.
