---
name: lampworks-ativos
description: Curador de ativos 3D e de arquivo do LampWorks 6.0. Encontra e baixa modelos, HDRIs e texturas livres (Poly Haven CC0, NASA 3D Resources) e filmagem/foto real com licença (Openverse, Commons, NASA, The Met, Pexels, Pixabay), sempre com crédito.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, ativos, licenca, midia]
    category: lampworks
---

# Ativos 3D e arquivo real (com licença)

## Onde cada coisa entra
- **Filmagem/foto real** → motor `arquivo` (`buscar_midia`/`baixar_midia` do 5.1 ou a ficha `linguagem:
  "arquivo"` com `busca` em inglês; o `produzir_cena` adquire sozinho e grava `assets/LICENCAS.json`).
- **Modelo 3D** → `buscar_ativos3d(consulta, "modelo")` (Poly Haven CC0 + NASA 3D Resources) e
  `adquirir_ativo3d(projeto_id, cena, consulta, "modelo")`; depois use `dados.cena_3d` com
  `{"tipo": "modelo", "arquivo": "assets/nome.glb"}` no motor `blender`.
- **HDRI/textura** → `buscar_ativos3d(consulta, "hdri"|"textura")` / `adquirir_ativo3d(...)`.

## Regras de licença
- Só entram licenças que permitem canal monetizado: CC0, domínio público, CC BY, CC BY-SA, Pexels, Pixabay, NASA.
  NC (não comercial) e ND (sem derivados) ficam de fora.
- CC BY e CC BY-SA **exigem crédito** na descrição (o LampWorks guarda o crédito no `.json` ao lado do arquivo).
- NASA 3D Resources: modelos oficiais da NASA; confira as diretrizes de mídia da NASA e mantenha o crédito.
- Nunca reaproveite fala, imagem ou música de outro criador; arquivo real só de banco com licença.

## Procedimento
1. `buscar_ativos3d(consulta, tipo)` / `buscar_midia(consulta, tipo)` → compare licença, resolução e crédito.
2. `adquirir_ativo3d(projeto_id, cena, consulta, tipo)` / `baixar_midia(...)` → arquivo + `.json` de licença.
3. Registre o crédito na ficha (`notas`) quando a licença pedir.
