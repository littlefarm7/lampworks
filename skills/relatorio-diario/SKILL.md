---
name: relatorio-diario
description: Gera o relatório diário dos canais do LampWorks (views, inscritos, receita, lucro e filas) em poucas linhas, bom para mandar no Telegram. Use quando pedirem resumo, relatório ou "como estão os canais".
version: 2.0.0
metadata:
  hermes:
    tags: [youtube, lampworks, relatorio]
    category: lampworks
---

# Relatório diário

## Procedimento
1. `atualizar_painel` (grátis: YouTube Analytics).
2. `painel` (mês atual).
3. `listar_fila_producao` e `listar_publicacoes`.
4. Escreva no máximo 10 linhas:
   - receita do mês e lucro (R$);
   - uma linha por canal: inscritos, views em 30 dias e variação (↑/↓ %);
   - vídeos prontos ou com erro desde ontem;
   - publicações de hoje, com horário;
   - avisos: login vencido, vídeo que continua privado, cota cheia.

## Regras
- Só leitura: não publica nada.

## Verificação
- O texto cita o mês, os totais e cada canal conectado.
