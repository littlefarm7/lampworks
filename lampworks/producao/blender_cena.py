"""Roda DENTRO do Blender (blender -b --python blender_cena.py -- cena.json saida/ L A fps quadros amostras).

Monta a cena 3D declarativa (cena.json, escrita pelo LampWorks a partir do plano do agente),
anima e renderiza uma sequência PNG com o Cycles na CPU (funciona sem placa de vídeo e sem tela).
Não executa nenhum código vindo do agente: só lê o JSON.
"""

import json
import math
import sys

import bpy  # noqa: I001 (só existe dentro do Blender)

args = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(args[0], encoding="utf-8"))
saida, largura, altura, fps, quadros, amostras = args[1], int(args[2]), int(args[3]), int(args[4]), int(args[5]), int(args[6])


def cor(h):
    h = h.lstrip("#")
    lin = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in lin] + [1.0]


bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene
cena.render.engine = "CYCLES"
cena.cycles.device = "CPU"
cena.cycles.samples = amostras
# Denoiser só se esta versão do Blender tiver (algumas distribuições Linux vêm sem).
cena.cycles.use_denoising = bool(getattr(bpy.app.build_options, "openimagedenoise", False))
cena.render.resolution_x, cena.render.resolution_y = largura, altura
cena.render.fps = fps
cena.frame_start, cena.frame_end = 1, quadros
cena.render.image_settings.file_format = "PNG"
cena.render.filepath = saida.rstrip("/") + "/q_"
cena.view_settings.view_transform = "Standard"

mundo = bpy.data.worlds.new("Mundo")
cena.world = mundo
mundo.use_nodes = True
mundo.node_tree.nodes["Background"].inputs[0].default_value = cor(spec.get("fundo", "#101010"))
mundo.node_tree.nodes["Background"].inputs[1].default_value = 0.6


def material(nome, c, metal=0.0, rug=0.5):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = cor(c)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rug
    return m


def engrenagem(dentes):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.0, depth=0.3)
    corpo = bpy.context.active_object
    for k in range(dentes):
        a = 2 * math.pi * k / dentes
        bpy.ops.mesh.primitive_cube_add(size=1, location=(math.cos(a) * 1.08, math.sin(a) * 1.08, 0))
        d = bpy.context.active_object
        d.scale = (0.3, 2 * math.pi / dentes * 0.5, 0.3)
        d.rotation_euler[2] = a
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.get("lw") is None:
            o.select_set(True)
    bpy.context.view_layer.objects.active = corpo
    bpy.ops.object.join()
    return bpy.context.active_object


if spec.get("chao", True):
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
    chao = bpy.context.active_object
    chao["lw"] = 1
    chao.data.materials.append(material("Chao", spec.get("cor_chao", "#202020"), 0.0, 0.8))

for i, o in enumerate(spec["objetos"]):
    t = o["tipo"]
    if t == "cubo":
        bpy.ops.mesh.primitive_cube_add(size=1)
    elif t == "esfera":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=48, ring_count=24)
    elif t == "cilindro":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, vertices=48)
    elif t == "cone":
        bpy.ops.mesh.primitive_cone_add(radius1=0.5, depth=1, vertices=48)
    elif t == "toro":
        bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.15)
    elif t == "plano":
        bpy.ops.mesh.primitive_plane_add(size=1)
    elif t == "engrenagem":
        engrenagem(int(o.get("dentes", 16)))
    elif t == "texto":
        bpy.ops.object.text_add()
        bpy.context.active_object.data.body = o.get("texto", "") or " "
        bpy.context.active_object.data.extrude = 0.05
        bpy.context.active_object.data.align_x = "CENTER"
    obj = bpy.context.active_object
    obj["lw"] = 1
    obj.name = o.get("nome") or f"obj{i}"
    if t in ("esfera", "toro"):
        bpy.ops.object.shade_smooth()
    elif t in ("cilindro", "cone", "engrenagem"):
        # suaviza só as curvas; as faces planas (tampa, dentes) ficam retas
        bpy.ops.object.shade_smooth()
        if hasattr(obj.data, "use_auto_smooth"):
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = math.radians(35)
        elif hasattr(bpy.ops.object, "shade_smooth_by_angle"):
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    obj.location = o["posicao"]
    obj.rotation_euler = [math.radians(v) for v in o["rotacao"]]
    obj.scale = o["escala"]
    if obj.data is not None and hasattr(obj.data, "materials"):
        obj.data.materials.append(material(f"m{i}", o["cor"], o["metal"], o["rugosidade"]))
    obj.keyframe_insert("location", frame=1)
    obj.keyframe_insert("rotation_euler", frame=1)
    if o.get("mover_ate"):
        obj.location = o["mover_ate"]
        obj.keyframe_insert("location", frame=quadros)
        obj.location = o["posicao"]
    if o.get("girar_eixo") and o.get("girar_voltas"):
        eixo = "xyz".index(o["girar_eixo"])
        rot = list(obj.rotation_euler)
        rot[eixo] += 2 * math.pi * o["girar_voltas"]
        obj.rotation_euler = rot
        obj.keyframe_insert("rotation_euler", frame=quadros)
    if obj.animation_data and obj.animation_data.action:
        for curva in obj.animation_data.action.fcurves:
            for k in curva.keyframe_points:
                k.interpolation = "LINEAR" if curva.data_path == "rotation_euler" else "BEZIER"

# câmera olhando para o alvo, com giro opcional em volta dele
alvo = bpy.data.objects.new("Alvo", None)
cena.collection.objects.link(alvo)
alvo.location = spec["camera_alvo"]
bpy.ops.object.camera_add(location=spec["camera_posicao"])
cam = bpy.context.active_object
cam.data.lens = spec.get("lente_mm", 40)
trava = cam.constraints.new("TRACK_TO")
trava.target = alvo
trava.track_axis, trava.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
cena.camera = cam
orbita = spec.get("camera_orbita_graus", 0)
if orbita:
    pivo = bpy.data.objects.new("Pivo", None)
    cena.collection.objects.link(pivo)
    pivo.location = spec["camera_alvo"]
    cam.parent = pivo
    cam.location = [p - a for p, a in zip(spec["camera_posicao"], spec["camera_alvo"])]
    pivo.keyframe_insert("rotation_euler", frame=1)
    pivo.rotation_euler[2] = math.radians(orbita)
    pivo.keyframe_insert("rotation_euler", frame=quadros)

bpy.ops.object.light_add(type="SUN")
sol = bpy.context.active_object
sol.data.energy = spec.get("luz_energia", 4.0)
sol.rotation_euler = [math.radians(v) for v in spec.get("luz_angulo", [50, 10, 30])]
bpy.ops.object.light_add(type="AREA", location=(-4, -3, 5))
bpy.context.active_object.data.energy = 300

bpy.ops.render.render(animation=True)
print("LAMPWORKS_3D_OK", quadros)
