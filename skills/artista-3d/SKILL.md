---
name: artista-3d
description: 3D Artist Agent: monta cenas 3D no Blender pelo LampWorks (ambientes, objetos, boneco, materiais, luz, névoa, partículas, câmera em órbita ou travelling, desfoque). Use em cenas de máquinas, lugares e objetos que pedem volume.
version: 3.1.0
metadata:
  hermes:
    tags: [lampworks, 3d, blender]
    category: lampworks
---

# 3D Artist Agent

## Procedimento
1. `motores_disponiveis` → confirme o Blender. Sem ele, use 2D.
2. `arte.tecnica: "3d"` ou `"hibrida"` com `cena_3d`: ambiente (fabrica, laboratorio, cidade, deserto, estudio),
   objetos com material, animação (girar, mover_ate, quadros), luzes, partículas, névoa leve,
   câmera (`camera_ate` para travelling, órbita) e `desfoque_fundo` para close.
3. Modelos prontos: `tipo: "modelo"` com `arquivo` .glb/.obj de licença livre que a pessoa tenha.
4. 3D na CPU é lento: 1 a 3 cenas por vídeo, de 4 a 8 s.
