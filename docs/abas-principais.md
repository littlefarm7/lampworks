# As 4 abas principais (5.2)

> Nota da 6.0: a navegação mudou para Produção, Ideias, Moldes, Publicação, Números e Motores; Início, Resultados e Painel viraram uma tela só (Números), e Upload virou Publicação. Veja `docs/versao-6.0.md`. Este documento fica como referência das telas da 5.2.

O dia a dia do LampWorks fica em 4 abas, no topo da barra lateral: **Ideias**, **Moldes**, **Upload** e **Painel**.
O resto (Hermes, Canais, Vídeos, Estúdio, Lab, Ajustes) fica em "Mais". O tema escuro é o padrão.

## 1. Ideias
1. Escreva o pedido numa frase e clique em **Caçar**. Exemplos:
   - "caça 15 ideias do nicho saúde e cuidado de gatos em inglês com outlier alto"
   - "10 ideias de gatos em português de canais de até 5 mil inscritos"
   - "8 shorts sobre receitas fit com outlier de 20x dos últimos 3 meses"
2. O app entende: quantidade, nicho, idioma (13 idiomas), outlier (alto = 10x, altíssimo = 30x, ou "20x"),
   faixa de inscritos ("até 5 mil", "mais de 100k"), formato (shorts ou longos) e idade ("últimos 3 meses").
3. A barrinha mostra 5 etapas: pedido recebido → buscando vídeos → verificando outliers → escolhendo os melhores →
   carregando na página. Dá para cancelar.
4. Cada caçada fica salva com nome e data (menu ao lado do campo). "Excluir esta caçada" apaga.
5. Cartão: selo vermelho com o outlier (views ÷ média do canal), inscritos, views, duração e idade.
   No ▾: Adicionar à fila, Guardar nas anotações, Criar ideias novas com o Hermes, Abrir no YouTube, Copiar tudo.
6. **Anotações** (direita): escreva e aperte Enter. "+ Divisão" cria um grupo com nome e cor. Arraste as ideias
   entre os grupos.

## 2. Moldes
Um molde por canal. Clique no cartão para abrir o painel lateral (◀ ▶ trocam de molde). Os campos salvam sozinhos:
- Nicho, objetivo, estilo da edição, estilo da thumbnail, produto, preço, link da página de vendas, observações.
- **Anúncio do produto começa em** (ex.: 3:00): o Hermes anuncia ali e no encerramento, com cenas da página de
  vendas (o app captura a página no navegador embutido).
- Ícone e cor do canal.
- Para voz, legenda, cores e horários: ⋮ → "Editar tudo".
- Também dá para criar o molde conversando com o Hermes (pedido pronto na página).

## 3. Upload
- **Produção**: os vídeos que você adicionou. Escolha o molde de cada um e clique em **▶ Produzir tudo** (ou ▶ numa
  linha). O Hermes escreve roteiro NOVO, roteiro de edição, thumbnail e metadados; o LampWorks faz o resto.
- **Fila de Upload**: vídeo pronto com thumb (dá para trocar), título (100), descrição (5.000) e tags (500) com
  contador, link do original, canal, dia e hora. **Upload** manda para o YouTube; **Tirar da fila** guarda o vídeo
  sem enviar.
- **Agendados**: o que já tem data. Dá para apagar.
- Contador "0/6 hoje": quantos uploads cabem hoje na cota do YouTube (cada upload gasta ~1.600 unidades de 10.000).
  Ajuste com `LAMPWORKS_UPLOADS_DIA`.

## 4. Painel
- Topo: **últimos 28 dias** e **últimos 7 dias** (AdSense + vendas).
- Período: 7, 28, 30, 90 ou 365 dias, um mês, ou datas.
- Um cartão por canal: visualizações, tempo de exibição (h), inscritos, receita estimada, gráfico, comparação com
  o período anterior e as vendas do produto do canal (total, 30 dias, 7 dias, período). Cada cartão pode ter
  período próprio ("igual ao topo").
- **Vendas**: importe da **Kiwify** (chaves `KIWIFY_CLIENT_ID`, `KIWIFY_CLIENT_SECRET`, `KIWIFY_ACCOUNT_ID` em Ajustes,
  ficam só no `.env`) ou envie o **CSV** exportado de qualquer plataforma. A venda vai para o canal cujo molde
  vende aquele produto.

## Regras que continuam valendo
- Modelar um vídeo = mesma estrutura, tema e tipo de gancho; roteiro, falas, fatos, título e arte **novos**.
- Thumbnail no **estilo** da referência, com arte própria (copiar a arte de outro criador dá strike).
- Upload sempre pede confirmação e respeita a cota.

## Para o Hermes (MCP)
`cacar_em_frase` → `ver_cacada` → `adicionar_a_fila` → `fila_de_producao` → `instrucoes_roteiro` →
`produzir_item`. Também: `salvar_molde_livre`, `capturar_pagina_produto`, `anotacoes_ideias`, `importar_vendas`,
`painel_canais`.
