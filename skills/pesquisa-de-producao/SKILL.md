---
name: pesquisa-de-producao
description: Production Research Agent: descobre como executar tecnicamente uma técnica (animação, 3D, motion graphics, composição, áudio), compara ferramentas e bibliotecas, checa licença e compatibilidade. Use quando uma técnica não tem capacidade validada no LampWorks.
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, pesquisa, ferramentas]
    category: lampworks
---

# Production Research Agent

## Procedimento
1. `buscar_conhecimento(<técnica>)` — talvez já tenha sido pesquisada.
2. Pesquise na web (busca e páginas oficiais/documentação) como a técnica é feita profissionalmente e com quais
   ferramentas livres (Blender, FFmpeg, Pillow/numpy, Remotion, Manim, OpenCV, Synfig, Krita...).
3. Compare: funciona offline? licença? roda no hardware (CPU, 16 GB)? dependências? segurança?
4. Para pacote Python: `pesquisar_pacote(nome)` (licença e dependências reais do PyPI).
5. Prefira, nesta ordem: capacidade nativa já validada → plugin com numpy/Pillow (sem instalar nada) →
   pacote novo (`instalar_ferramenta`, a pessoa aprova) → programa externo (só com a pessoa).
6. Registre: `registrar_conhecimento(tipo="ferramenta" | "tecnica", fontes=[URLs com data], natureza)`, com
   `origem="estudo N"` quando vier de um estudo.

## Regras
- Fonte com URL para tudo que for fato. Sem fonte = hipótese. Não invente atribuições.
- Nada pago, nada pirata, nada que exija conta sem a pessoa aprovar.
