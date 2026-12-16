---
name: estilo-proprio
description: Diretor de Estilo (LampWorks 4.2): transforma estudos de vídeos em receitas passo a passo, cria um estilo próprio a partir delas (sem copiar), sorteia uma pauta, escreve o roteiro, avalia e aprova ou reprova sozinho antes de produzir. Usa recorte, rotoscopia, curvas de câmera e cor medida.
version: 4.2.0
metadata:
  hermes:
    tags: [lampworks, estilo, receita, rotoscopia, recorte, cor, roteiro]
    category: lampworks
---

# Estilo próprio (via LampWorks)

## Regras que não mudam
- Referência é inspiração: copie a linguagem (ritmo, curva, cor), nunca o texto, a música ou as imagens.
- Só use imagens e vídeos com licença em recorte e rotoscopia.
- Não publique nem gaste dinheiro sem a pessoa pedir. O Molde criado por receita nasce não aprovado.

## Fluxo
1. Estude a referência (`estudar_video`) e espere ficar pronta.
2. `receita_de_estudo(estudo_id)`: salva cada passo (medida → decisão → campo do Molde) em JSON e Markdown.
3. `criar_estilo_proprio(receitas_base=[...], ousadia=0.4)`: mistura e desloca ritmo, aceleração, cor e paleta.
   Guarde a `semente`: com ela o estilo sai igual de novo. Se recusar por estar perto demais, aumente a ousadia.
4. `molde_de_receita(slug, nome_canal)` cria o Molde (ou `aplicar_receita` num Molde existente).
5. `sortear_pauta()` e escreva o roteiro no formato de `produzir_com_roteiro`.
6. `avaliar_roteiro(roteiro, molde_id=..., receita=...)`. Nota >= 70 e sem bloqueio: aprovado, pode produzir.
   Senão: siga `consertar` e avalie de novo (no máximo 3 vezes; depois mostre à pessoa).
7. Produza. Confira a cor com `medir_cor` e o resultado com `qualidade`.

## Ferramentas de imagem
- `recortar_imagem`: tira o fundo (PNG com transparência) → camada `{"tipo":"imagem","dados":{"arquivo","x","y","largura"}}`.
- `rotoscopia_video`: assunto recortado quadro a quadro (WebM com transparência) → camada `{"tipo":"video",...}`.
- `chroma_key`: fundo verde.
- Curva da câmera na cena: `arte.curva` = suave, linear, entrada (acelera), saida (freia).
