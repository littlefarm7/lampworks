"""Roda DENTRO do Blender (blender -b --python blender_cena.py -- cena.json saida/ L A fps quadros amostras).

Monta a cena 3D declarativa (cena.json, escrita pelo LampWorks a partir do plano do agente),
anima e renderiza uma sequência PNG com o Cycles na CPU (funciona sem placa de vídeo e sem tela).
Não executa nenhum código vindo do agente: só lê o JSON.

Recursos: primitivas, engrenagens, texto 3D, modelos importados (.glb/.gltf/.obj/.fbx/.stl),
boneco articulado que anda, ambientes prontos (fábrica, laboratório, cidade, estúdio, deserto),
névoa volumétrica, partículas (faíscas, poeira, brasas, fumaça), luzes extras, quadros-chave,
câmera em órbita ou travelling e profundidade de campo.
"""

import json
import math
import random
import sys

import bpy  # noqa: I001 (só existe dentro do Blender)

args = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(args[0], encoding="utf-8"))
saida, largura, altura, fps, quadros, amostras = args[1], int(args[2]), int(args[3]), int(args[4]), int(args[5]), int(args[6])
rnd = random.Random(7)


def cor(h):
    h = h.lstrip("#")
    lin = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in lin] + [1.0]


def quadro_de(segundos):
    return max(1, min(quadros, 1 + round(segundos * fps)))


bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene
cena.render.engine = "CYCLES"
cena.cycles.device = "CPU"
cena.cycles.samples = amostras
cena.cycles.max_bounces = 4
cena.cycles.sample_clamp_direct = 6.0  # corta "vagalumes" (pontos brancos) com poucas amostras
cena.cycles.sample_clamp_indirect = 1.5
cena.cycles.blur_glossy = 1.0
# Denoiser só se esta versão do Blender tiver (algumas distribuições Linux vêm sem).
cena.cycles.use_denoising = bool(getattr(bpy.app.build_options, "openimagedenoise", False))
cena.render.resolution_x, cena.render.resolution_y = largura, altura
cena.render.fps = fps
cena.frame_start, cena.frame_end = 1, quadros
cena.render.image_settings.file_format = "PNG"
cena.render.filepath = saida.rstrip("/") + "/q_"
cena.view_settings.view_transform = "Filmic" if spec.get("filmico", True) else "Standard"
try:
    cena.view_settings.look = "Medium High Contrast" if spec.get("filmico", True) else "None"
except TypeError:
    pass

mundo = bpy.data.worlds.new("Mundo")
cena.world = mundo
mundo.use_nodes = True
nos = mundo.node_tree.nodes
nos["Background"].inputs[0].default_value = cor(spec.get("fundo", "#101010"))
nos["Background"].inputs[1].default_value = 0.6
if spec.get("nevoa", 0) > 0:  # névoa volumétrica no mundo inteiro
    vol = nos.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.002 + 0.014 * spec["nevoa"]
    vol.inputs["Color"].default_value = cor(spec.get("cor_nevoa", "#B8B0A0"))
    mundo.node_tree.links.new(vol.outputs[0], nos["World Output"].inputs["Volume"])
    cena.cycles.volume_step_rate = 4


def material(nome, c, metal=0.0, rug=0.5, emissao=0.0, vidro=False):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = cor(c)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rug
    if emissao > 0:
        nome_e = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        bsdf.inputs[nome_e].default_value = cor(c)
        bsdf.inputs["Emission Strength"].default_value = emissao
    if vidro:
        chave = "Transmission Weight" if "Transmission Weight" in bsdf.inputs else "Transmission"
        bsdf.inputs[chave].default_value = 1.0
        bsdf.inputs["Roughness"].default_value = 0.05
    return m


def marcar(obj):
    obj["lw"] = 1
    return obj


def juntar(objetos, ativo):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objetos:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ativo
    bpy.ops.object.join()
    return bpy.context.active_object


def engrenagem(dentes):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.0, depth=0.3)
    corpo = bpy.context.active_object
    partes = [corpo]
    for k in range(dentes):
        a = 2 * math.pi * k / dentes
        bpy.ops.mesh.primitive_cube_add(size=1, location=(math.cos(a) * 1.08, math.sin(a) * 1.08, 0))
        d = bpy.context.active_object
        d.scale = (0.3, 2 * math.pi / dentes * 0.5, 0.3)
        d.rotation_euler[2] = a
        partes.append(d)
    return juntar(partes, corpo)


def caixa(nome, pos, esc, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = marcar(bpy.context.active_object)
    o.name = nome
    o.scale = esc
    o.data.materials.append(mat)
    return o


def suavizar(obj, angulo=35):
    bpy.ops.object.shade_smooth()
    if hasattr(obj.data, "use_auto_smooth"):
        obj.data.use_auto_smooth = True
        obj.data.auto_smooth_angle = math.radians(angulo)
    elif hasattr(bpy.ops.object, "shade_smooth_by_angle"):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angulo))


# ---------------------------------------------------------------- ambientes prontos

def ambiente(nome):
    if nome == "fabrica":
        parede = material("Parede", "#5a4a3c", 0, 0.9)
        metal_ = material("Viga", "#3b3b3b", 0.8, 0.4)
        luz = material("Lampada", "#FFD9A0", 0, 0.5, emissao=12)
        caixa("ParedeFundo", (0, 9, 4), (30, 0.4, 8), parede)
        caixa("ParedeEsq", (-12, 0, 4), (0.4, 20, 8), parede)
        for k in range(6):
            x = -10 + k * 4
            caixa(f"Pilar{k}", (x, 6, 4), (0.5, 0.5, 8), metal_)
            caixa(f"Lamp{k}", (x, 2, 6.5), (0.8, 0.8, 0.12), luz)
            bpy.ops.object.light_add(type="POINT", location=(x, 2, 6.2))
            bpy.context.active_object.data.energy = 220
            bpy.context.active_object.data.color = cor("#FFD9A0")[:3]
        caixa("Viga", (0, 6, 7.6), (28, 0.5, 0.5), metal_)
        esteira = caixa("Esteira", (0, -1.5, 0.45), (14, 1.6, 0.25), material("Esteira", "#202020", 0.2, 0.6))
        for k in range(10):
            caixa(f"Rolete{k}", (-6.3 + k * 1.4, -1.5, 0.2), (0.2, 1.7, 0.2), metal_)
        for k in range(4):  # janelas altas com luz
            caixa(f"Janela{k}", (-8 + k * 5, 8.75, 6), (2.2, 0.1, 1.4), material(f"Jan{k}", "#CFE3FF", 0, 0.5, emissao=3))
        return esteira
    if nome == "laboratorio":
        branco = material("Lab", "#E6E6E6", 0, 0.3)
        caixa("ParedeFundo", (0, 6, 3), (20, 0.3, 6), branco)
        caixa("Bancada", (0, 1, 0.9), (8, 1.4, 0.15), material("Bancada", "#2B2B2B", 0.4, 0.3))
        for k in range(5):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.6, location=(-3 + k * 1.5, 1, 1.3))
            marcar(bpy.context.active_object).data.materials.append(
                material(f"Frasco{k}", ["#7CD3FF", "#B6FF8F", "#FFC870", "#FF8FB1", "#D2B8FF"][k], 0, 0.05, vidro=True))
        bpy.ops.object.light_add(type="AREA", location=(0, -2, 5))
        bpy.context.active_object.data.energy = 600
        bpy.context.active_object.data.size = 6
        return None
    if nome == "cidade":
        concreto = [material(f"Predio{k}", c, 0.1, 0.7) for k, c in enumerate(("#3A3F47", "#4B4F57", "#2E3238"))]
        janela = material("Janelas", "#FFE2A8", 0, 0.5, emissao=4)
        for k in range(26):
            x, y = rnd.uniform(-18, 18), rnd.uniform(4, 22)
            h = rnd.uniform(3, 14)
            caixa(f"Predio{k}", (x, y, h / 2), (rnd.uniform(1.5, 3.5), rnd.uniform(1.5, 3.5), h), concreto[k % 3])
            for j in range(int(h // 2)):
                if rnd.random() < 0.6:
                    caixa(f"J{k}_{j}", (x, y - 1.8, 1 + j * 2), (0.5, 0.05, 0.6), janela)
        return None
    if nome == "deserto":
        bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
        duna = marcar(bpy.context.active_object)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=40)
        bpy.ops.object.mode_set(mode="OBJECT")
        for v in duna.data.vertices:
            v.co.z = math.sin(v.co.x * 0.25) * 0.8 + math.cos(v.co.y * 0.18 + v.co.x * 0.05) * 1.2
        duna.data.materials.append(material("Areia", "#C9A66B", 0, 0.9))
        suavizar(duna, 80)
        return None
    if nome == "estudio":  # fundo infinito
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 8, 0))
        fundo = marcar(bpy.context.active_object)
        fundo.data.materials.append(material("Infinito", spec.get("cor_chao", "#202020"), 0, 0.6))
        return None
    return None


if spec.get("chao", True) and spec.get("ambiente", "") not in ("deserto", "estudio"):
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    chao = marcar(bpy.context.active_object)
    chao.data.materials.append(material("Chao", spec.get("cor_chao", "#202020"), 0.0, 0.8))
ambiente(spec.get("ambiente", ""))


# ---------------------------------------------------------------- boneco articulado

def boneco(o, mat_roupa, mat_pele):
    """Manequim low-poly com quadris, joelhos e ombros; anda se tiver mover_ate."""
    raiz = bpy.data.objects.new(o.get("nome") or "Boneco", None)
    cena.collection.objects.link(raiz)

    def peca(tipo, pos, esc, mat, pai):
        if tipo == "cil":
            bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, vertices=20, location=(0, 0, 0))
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=20, ring_count=12, location=(0, 0, 0))
        p = marcar(bpy.context.active_object)
        p.scale = esc
        p.data.materials.append(mat)
        bpy.ops.object.shade_smooth()
        p.parent = pai
        p.location = pos
        return p

    def junta(nome, pos, pai):
        j = bpy.data.objects.new(nome, None)
        cena.collection.objects.link(j)
        j.parent = pai
        j.location = pos
        return j

    peca("cil", (0, 0, 1.25), (0.42, 0.26, 0.75), mat_roupa, raiz)
    peca("esf", (0, 0, 1.85), (0.34, 0.34, 0.38), mat_pele, raiz)
    pernas, bracos = [], []
    for lado in (-1, 1):
        quadril = junta(f"Quadril{lado}", (0.12 * lado, 0, 0.9), raiz)
        peca("cil", (0, 0, -0.42), (0.16, 0.16, 0.85), mat_roupa, quadril)
        pernas.append(quadril)
        ombro = junta(f"Ombro{lado}", (0.27 * lado, 0, 1.55), raiz)
        peca("cil", (0, 0, -0.33), (0.12, 0.12, 0.66), mat_roupa, ombro)
        peca("esf", (0, 0, -0.7), (0.13, 0.13, 0.13), mat_pele, ombro)
        bracos.append(ombro)
    raiz.location = o["posicao"]
    raiz.rotation_euler = [math.radians(v) for v in o["rotacao"]]
    raiz.scale = o["escala"]
    raiz.keyframe_insert("location", frame=1)
    if o.get("mover_ate"):
        raiz.location = o["mover_ate"]
        raiz.keyframe_insert("location", frame=quadros)
        raiz.location = o["posicao"]
        passo = max(4, round(fps * 0.45))
        for f in range(1, quadros + 1, passo):
            s = 1 if (f // passo) % 2 == 0 else -1
            for i, j in enumerate(pernas):
                j.rotation_euler[0] = math.radians(28 * s * (1 if i == 0 else -1))
                j.keyframe_insert("rotation_euler", frame=f)
            for i, j in enumerate(bracos):
                j.rotation_euler[0] = math.radians(-24 * s * (1 if i == 0 else -1))
                j.keyframe_insert("rotation_euler", frame=f)
    return raiz


# ---------------------------------------------------------------- objetos

def importar(caminho):
    ext = caminho.lower().rsplit(".", 1)[-1]
    antes = set(bpy.data.objects)
    if ext in ("glb", "gltf"):
        bpy.ops.import_scene.gltf(filepath=caminho)
    elif ext == "obj":
        (bpy.ops.wm.obj_import if hasattr(bpy.ops.wm, "obj_import") else bpy.ops.import_scene.obj)(filepath=caminho)
    elif ext == "fbx":
        bpy.ops.import_scene.fbx(filepath=caminho)
    elif ext == "stl":
        (bpy.ops.wm.stl_import if hasattr(bpy.ops.wm, "stl_import") else bpy.ops.import_mesh.stl)(filepath=caminho)
    novos = [o for o in bpy.data.objects if o not in antes]
    raiz = bpy.data.objects.new("Modelo", None)
    cena.collection.objects.link(raiz)
    for o in novos:
        if o.parent is None:
            o.parent = raiz
        marcar(o)
    return raiz


for i, o in enumerate(spec["objetos"]):
    t = o["tipo"]
    mat = material(f"m{i}", o["cor"], o["metal"], o["rugosidade"], o.get("emissao", 0), o.get("vidro", False))
    if t == "boneco":
        obj = boneco(o, mat, material(f"pele{i}", o.get("cor_pele", "#D9A77E"), 0, 0.6))
        continue
    if t == "modelo":
        obj = importar(o["arquivo"])
    elif t == "cubo":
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
    if t != "modelo":
        obj = bpy.context.active_object
    marcar(obj)
    obj.name = o.get("nome") or f"obj{i}"
    if t in ("esfera", "toro"):
        bpy.ops.object.shade_smooth()
    elif t in ("cilindro", "cone", "engrenagem"):
        suavizar(obj)  # suaviza só as curvas; as faces planas (tampa, dentes) ficam retas
    obj.location = o["posicao"]
    obj.rotation_euler = [math.radians(v) for v in o["rotacao"]]
    obj.scale = o["escala"]
    if t != "modelo" and obj.data is not None and hasattr(obj.data, "materials"):
        obj.data.materials.append(mat)
    obj.keyframe_insert("location", frame=1)
    obj.keyframe_insert("rotation_euler", frame=1)
    obj.keyframe_insert("scale", frame=1)
    for q in o.get("quadros") or []:  # quadros-chave livres
        f = quadro_de(q["em_s"])
        if q.get("posicao"):
            obj.location = q["posicao"]
            obj.keyframe_insert("location", frame=f)
        if q.get("rotacao"):
            obj.rotation_euler = [math.radians(v) for v in q["rotacao"]]
            obj.keyframe_insert("rotation_euler", frame=f)
        if q.get("escala"):
            obj.scale = q["escala"]
            obj.keyframe_insert("scale", frame=f)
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


# ---------------------------------------------------------------- partículas

def particulas(p):
    tipo = p["tipo"]
    cores = {"faiscas": ("#FFB648", 25), "brasas": ("#FF6A1F", 15), "poeira": ("#E8DCC0", 0), "fumaca": ("#7A7A7A", 0)}
    c, emit = cores.get(tipo, ("#FFFFFF", 0))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.03 if tipo != "fumaca" else 0.35, location=(0, 0, -50))
    grao = marcar(bpy.context.active_object)
    m = material(f"part_{tipo}", c, 0, 0.8, emissao=emit)
    if tipo == "fumaca":
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Alpha"].default_value = 0.25
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else m.blend_method
    grao.data.materials.append(m)
    bpy.ops.mesh.primitive_plane_add(size=1, location=p.get("origem", [0, 0, 1]))
    emissor = marcar(bpy.context.active_object)
    emissor.scale = (p.get("raio", 1.0), p.get("raio", 1.0), 1)
    emissor.hide_render = True
    bpy.ops.object.particle_system_add()
    ps = emissor.particle_systems[0].settings
    ps.count = int(p.get("quantidade", 300))
    ps.frame_start, ps.frame_end = 1, quadros
    ps.lifetime = {"faiscas": 18, "brasas": 60, "poeira": 200, "fumaca": 90}.get(tipo, 60)
    ps.render_type = "OBJECT"
    ps.instance_object = grao
    ps.particle_size = 1.0
    ps.size_random = 0.6
    ps.normal_factor = {"faiscas": 4.0, "brasas": 0.6, "poeira": 0.05, "fumaca": 0.8}.get(tipo, 1)
    ps.factor_random = {"faiscas": 2.5, "brasas": 0.4, "poeira": 0.3, "fumaca": 0.3}.get(tipo, 0.5)
    ps.effector_weights.gravity = {"faiscas": 1.0, "brasas": -0.05, "poeira": 0.0, "fumaca": -0.1}.get(tipo, 0)


for p in spec.get("particulas") or []:
    particulas(p)

# ---------------------------------------------------------------- luzes

bpy.ops.object.light_add(type="SUN")
sol = bpy.context.active_object
sol.data.energy = spec.get("luz_energia", 4.0)
sol.data.color = cor(spec.get("cor_luz", "#FFFFFF"))[:3]
sol.rotation_euler = [math.radians(v) for v in spec.get("luz_angulo", [50, 10, 30])]
bpy.ops.object.light_add(type="AREA", location=(-4, -3, 5))
bpy.context.active_object.data.energy = 300 * spec.get("luz_preenchimento", 1.0)
for luz in spec.get("luzes") or []:
    bpy.ops.object.light_add(type={"ponto": "POINT", "area": "AREA", "spot": "SPOT"}[luz.get("tipo", "ponto")],
                             location=luz["posicao"])
    lz = bpy.context.active_object
    lz.data.energy = luz.get("energia", 500)
    lz.data.color = cor(luz.get("cor", "#FFFFFF"))[:3]
    if luz.get("mirar"):
        tr = lz.constraints.new("TRACK_TO")
        alvo_l = bpy.data.objects.new("AlvoLuz", None)
        cena.collection.objects.link(alvo_l)
        alvo_l.location = luz["mirar"]
        tr.target = alvo_l
        tr.track_axis, tr.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"

# ---------------------------------------------------------------- câmera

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
if spec.get("camera_ate"):  # travelling: a câmera anda de um ponto ao outro
    cam.keyframe_insert("location", frame=1)
    cam.location = spec["camera_ate"]
    cam.keyframe_insert("location", frame=quadros)
if spec.get("camera_alvo_ate"):
    alvo.keyframe_insert("location", frame=1)
    alvo.location = spec["camera_alvo_ate"]
    alvo.keyframe_insert("location", frame=quadros)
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
if spec.get("desfoque_fundo"):  # profundidade de campo: foco no alvo da câmera
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = alvo
    cam.data.dof.aperture_fstop = spec.get("abertura", 2.0)

bpy.ops.render.render(animation=True)
print("LAMPWORKS_3D_DENOISE", int(cena.cycles.use_denoising))
print("LAMPWORKS_3D_OK", quadros)
