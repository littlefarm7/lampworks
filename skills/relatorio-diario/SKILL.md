---
name: relatorio-diario
description: Gera o relatório diário dos canais do LampWorks (views, inscritos, receita, custo de IA, lucro e filas) em poucas linhas, bom para mandar no Telegram. Use quando pedirem resumo, relatório ou "como estão os canais".
version: 1.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, relatorio]
    category: lampworks
---

# Relatório diário

## Quando usar
- "Como estão os canais?", "manda o relatório", tarefa agendada de todo dia de manhã.

## Procedimento
1. Chame `atualizar_painel` para puxar os números de ontem do YouTube Analytics. Isso é grátis.
2. Chame `painel` (mês atual).
3. Chame `listar_fila_producao` e `listar_publicacoes` para ver o que está na fila e o que publica hoje.
4. Escreva no máximo 10 linhas:
   - Receita do mês, custo de IA e lucro (em R$).
   - Uma linha por canal: inscritos, views em 30 dias e variação (↑/↓ %).
   - Vídeos produzidos ou com erro desde ontem.
   - Publicações de hoje, com horário.
   - Avisos: canal com login vencido, vídeo que continua privado, cota cheia.

## Regras
- Só leitura: este relatório não gasta dinheiro nem publica nada.
- Números sempre em reais (R$) e com data do período.

## Verificação
- O texto cita o mês, os totais e cada canal conectado.
