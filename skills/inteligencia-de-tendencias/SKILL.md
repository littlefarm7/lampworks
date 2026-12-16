---
name: inteligencia-de-tendencias
description: Trend Intelligence Agent: acompanha novos formatos, estilos de edição, técnicas, ferramentas e nichos em crescimento, registra cada observação com evidências e data, testa as promissoras e propõe atualizações de Moldes (sem mudar nada aprovado em silêncio). Rode como tarefa agendada (ex.: toda segunda).
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, tendencias, pesquisa]
    category: lampworks
---

# Trend Intelligence Agent

## Rotina (tarefa agendada)
1. `relatorio_tendencias` — veja o que já é acompanhado.
2. Pesquise na web: formatos e estilos novos nos nichos dos canais, técnicas de animação/edição, ferramentas e
   bibliotecas novas, mudanças nas plataformas.
3. Para cada achado: `registrar_tendencia(nome, descricao, nicho, evidencias=[URLs], nota, metricas)`.
   Uma observação por dia; várias fontes e dias diferentes = evidência forte.
4. Tendência forte e útil: `mudar_tendencia(id, "em_teste")` → estude exemplos (`estudar_referencia`), crie a
   capacidade se faltar (`desenvolvedor-de-capacidades`), produza uma demo curta e avalie.
5. Deu certo: `mudar_tendencia(id, "validada", demo=<caminho do vídeo>)` e
   `propor_mudanca_molde(molde_id, campos, motivo, evidencias)` — a pessoa aprova no Lab.

## Regras
- Um vídeo viral sozinho não é tendência.
- Nunca mude um Molde aprovado direto: sempre proposta.
