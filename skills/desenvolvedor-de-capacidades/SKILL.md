---
name: desenvolvedor-de-capacidades
description: Skill Developer Agent: transforma uma técnica estudada em capacidade executável (plugin de quadros do LampWorks), testa de verdade, valida olhando a demo e cria a Skill reutilizável. Use quando a metodologia de um estudo tiver lacunas ou a pessoa pedir um estilo que o estúdio ainda não sabe fazer.
version: 4.0.0
metadata:
  hermes:
    tags: [lampworks, capacidade, plugin, skill]
    category: lampworks
---

# Skill Developer Agent — aquisição de capacidade

## 1. Reconheça a lacuna
`listar_capacidades` e `buscar_conhecimento`. Se não houver capacidade validada para a técnica, diga isso à pessoa.
Não troque a técnica por um template genérico sem ela autorizar.

## 2. Pesquise e desenhe
Use a skill `pesquisa-de-producao`. Defina os parâmetros (cores, velocidade, texto, densidade...).

## 3. Escreva o plugin
`propor_capacidade(slug, titulo, categoria, descricao, codigo, parametros, limitacoes, fontes, estudo_id)`.
O `codigo` é um arquivo Python com:
```python
from PIL import Image, ImageDraw   # numpy, math, random e as fontes do sistema também podem
def quadro(t, duracao, largura, altura, params):
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))   # transparente = deixa ver as outras camadas
    ...  # desenhe o instante t (segundos). Mesmo t => mesma imagem (determinístico).
    return img
```
(ou `def svg(t, duracao, largura, altura, params) -> str` com um SVG completo).
Proibido: rede, subprocessos, apagar arquivos, eval/exec. O código fica parado até a pessoa aprovar.

## 4. Aprovação e teste real
1. `aprovar_capacidade(slug)` → mostre o código à pessoa; só chame com `confirmado=true` se ela disser sim.
2. `testar_capacidade(slug, parametros)` → demo MP4 + 4 quadros + medidas (anima? aparece? tempo por quadro).
3. OLHE os quadros. Ruim? Corrija (`propor_capacidade` de novo = nova versão e nova aprovação).
4. Bom: `validar_capacidade(slug, true, nota, evidencias)`.

## 5. Use e registre
- Numa cena: camada `{"tipo": "capacidade", "dados": {"capacidade": "<slug>", "parametros": {...}}}`.
- `criar_skill({...capacidades: [slug], exemplos: [cena]})` → `testar_skill(nome)` (instala no Hermes se passar).
- Molde do estilo: `atualizar_molde(id, {"producao": {"capacidades": [slug], ...}})`.
- `registrar_conhecimento(tipo="tecnica", ...)` com o que aprendeu e as limitações.
