---
name: criar-molde
description: Cria ou ajusta o Molde (perfil) de um canal no LampWorks, inclusive aprendendo o estilo de um vídeo de referência que a pessoa admira. Use quando pedirem para criar um canal, copiar o estilo de um vídeo (sem copiar o conteúdo) ou mudar voz, formato, horários e regras do canal.
version: 1.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, molde]
    category: lampworks
---

# Criar o Molde de um canal

## Do zero
1. Pergunte o essencial: nome do canal, nicho, idioma, Short ou longo, horários de postagem.
2. `listar_estilos` e escolha o estilo que combina com o nicho.
3. `criar_molde(nome_canal, nicho, idioma, formato, duracao_alvo_s, estilo_edicao)`.
4. Ajustes finos com `atualizar_molde(molde_id, campos)` (ex.: `{"tom_voz": "...", "postagem": {"horarios": ["18:00"]}}`).

## A partir de um vídeo de referência
1. `analisar_video_referencia(caminho)`: mede cortes, ritmo, volume e cores e tira 1 quadro por cena.
2. **Olhe os quadros** (os caminhos vêm em `quadros`): tipo de imagem, câmera, legendas, cores, transições.
   Leia a `transcricao` para captar o tom da narração.
3. Decida os campos: nome do canal, nicho, público, tom de voz, `estilo_edicao` (um de `estilos_disponiveis`),
   posição da legenda, regras de thumbnail.
4. `criar_molde_da_analise(analise_id, campos)`. Com `usar_estilo_aprendido=true`, cria também um estilo novo
   com o ritmo e as cores do vídeo.

## Regras
- O vídeo de referência serve só para aprender o estilo: nunca copie roteiro, imagens ou áudio.

## Verificação
- `ver_molde(id)` mostra os campos certos.
