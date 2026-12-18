---
name: lampworks-blender
description: Artista 3D do LampWorks 6.0. Reconstrói cenas em 3D no Blender headless por cena_3d declarativa (JSON validado), com câmera, luz, modelos e render por CPU. Use quando a ficha pedir reconstrucao_3d ou motor blender.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, blender, 3d, motores]
    category: lampworks
---

# Blender (motor 3D do LampWorks 6.0)

O Blender é chamado sem tela (`blender -b --factory-startup --python blender_cena.py`) e recebe só uma
`cena_3d` declarativa validada. Você nunca manda código Python ao Blender.

## Procedimento
1. `motores_disponiveis()` → confirme `blender.instalado` (se faltar, use o plano B da ficha; `instalar_motor`
   só cobre filmcraft/effectcraft/anicraft — o Blender vem do site oficial, 4.2 LTS recomendado).
2. `buscar_ativos3d(consulta, "modelo")` → escolha um modelo livre (Poly Haven CC0 ou NASA 3D Resources).
3. `adquirir_ativo3d(projeto_id, cena, consulta, "modelo")` → o arquivo vai para `assets/` da cena com licença.
4. `dirigir_cena(projeto_id, cena, campos={"linguagem": "reconstrucao_3d", "motor": "blender",
   "plano_b": "arquivo", "dados": {"cena_3d": {...}}})`.
5. `produzir_cena(projeto_id, cena)` → `previa_cena` → abra a folha → `avaliar_cena`.

## Anatomia da cena_3d
- `objetos`: `{"tipo": "modelo", "arquivo": "assets/nome.glb", "posicao": [x,y,z], "escala": [1,1,1], "rotacao":
  [0,0,0], "girar_eixo": "y", "girar_voltas": 1, "mover_ate": [x,y,z]}`; tipos: cubo, esfera, cilindro, cone,
  toro, plano, engrenagem, texto, boneco, modelo.
- `ambiente`: fabrica, laboratorio, cidade, deserto, estudio.
- `luzes`: `[{"tipo": "area", "posicao": [x,y,z], "energia": 800, "cor": "#FFFFFF", "mirar": [0,0,0]}]`.
- `camera_posicao`, `camera_alvo`, `camera_ate` (travelling), `camera_orbita_graus`, `lente_mm`, `desfoque_fundo`.
- `particulas`, `nevoa`, `chao`, `fundo`, `cor_chao`.

## Regras
- Objeto real → modelo/geometria que lembra o objeto. Nada de "formas abstratas no lugar da coisa".
- Render 3D em CPU é lento: cenas curtas (3–6 s), prévia antes do final.
- Modelo importado: use só arquivos dentro da pasta do projeto (caixa de areia do adaptador).
- Sem Blender instalado o plano B entra sozinho; registre isso ao avaliar.
