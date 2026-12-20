#!/usr/bin/env python3
"""Florantia 3D: guion JSON -> video vertical 1080x1920 de flores 3D animadas, con música original y efectos.

USO
  python3 render3d/flores3d.py guion.json salida.mp4            # video completo (+ salida.jpg = portada)
  python3 render3d/flores3d.py guion.json --vista carpeta       # 1 cuadro por escena + portada.jpg (rápido)
  Opciones: --muestras N (8 por defecto), --fps 24
Requisitos: pip install bpy pillow numpy --break-system-packages y ffmpeg. Sin GPU: ~5-8 s por cuadro.

GUION (JSON)
{
  "flor": "nochebuena" | "rosa" | "girasol" | "tulipan" | "orquidea" | "cempasuchil" | "margarita" | "lavanda",
  "color": [1.0, 0.3, 0.6],       # opcional: cambia el color de los pétalos (RGB 0-1)
  "tema": "dato" | "cuidado" | "especie",   # etiqueta de la primera escena: DATO CURIOSO / CUIDADOS / CONOCE LA FLOR
  "recipiente": "maceta" | "florero",
  "semilla": 7,
  "gancho": "Texto de portada (máx. 8 palabras)",
  "cierre": "Sigue a Florantia para más flores",   # tarjeta final (último 1.6 s)
  "escenas": [ {"accion": "florece", "dur": 2.2, "texto": "...", "badge": "¡MIRA!"}, ... ]
}
ACCIONES (dur sugerida en s):
  brota 2.0 (crece desde la tierra, queda en botón) · florece 2.2 (se abre) · gira 2.0 (vuelta completa) ·
  acerca 2.2 (cámara al centro de la flor) · aleja 1.6 · riega 2.6 (regadera con gotas) · sol 2.2 (sale el sol y la flor lo sigue) ·
  marchita 2.0 (se cae y se cierra) · revive 2.0 · pregunta 1.8 (signo ? flotando) · ramo 2.2 (brotan 2 flores más) ·
  lluvia_petalos 2.6 · tijeras 2.0 (corte del tallo en diagonal) · pose 1.4
Texto: "texto" = tarjeta abajo; "badge" = etiqueta corta arriba. Duración total ideal 10-13 s.
"""
import json, math, os, random, subprocess, sys, time, wave

ARGS = sys.argv[1:]
if not ARGS or ARGS[0] in ("-h", "--help"):
    print(__doc__); sys.exit(0)
GUION = json.load(open(ARGS[0], encoding="utf-8"))
VISTA = ARGS[ARGS.index("--vista") + 1] if "--vista" in ARGS else None
SALIDA = None if VISTA else ARGS[1]
MUESTRAS = int(ARGS[ARGS.index("--muestras") + 1]) if "--muestras" in ARGS else 8
FPS = int(ARGS[ARGS.index("--fps") + 1]) if "--fps" in ARGS else 24
AQUI = os.path.dirname(os.path.abspath(__file__))
FUENTE = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"

import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS
rng = random.Random(GUION.get("semilla", 1))
prefs = bpy.context.preferences.edit
R = math.radians

# ============================== utilidades ==============================
def mat(name, color, rough=0.45, emit=0.0, coat=0.15, sss=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss; b.inputs["Subsurface Radius"].default_value = (0.05, 0.02, 0.02)
        b.inputs["Subsurface Scale"].default_value = 0.05
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1); b.inputs["Emission Strength"].default_value = emit
    return m

def upd(): bpy.context.view_layer.update()
def par(o, p):
    upd(); o.parent = p; o.matrix_parent_inverse = p.matrix_world.inverted(); upd(); return o
def vacio(n, loc=(0, 0, 0), p=None, rot=(0, 0, 0)):
    e = bpy.data.objects.new(n, None); sc.collection.objects.link(e); e.location = loc; e.rotation_euler = rot
    if p: e.parent = p
    return e
def hijo(o, p):
    """Pone o dentro de p usando coordenadas locales de p (sin compensar)."""
    o.parent = p; return o
_MALLAS = {}
def malla(tipo):
    if tipo not in _MALLAS:
        if tipo == "esfera": bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10)
        elif tipo == "petalo":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=10)
            o = bpy.context.object
            for v in o.data.vertices:       # pétalo: punta más angosta
                y = v.co.y; v.co.x *= (1 - 0.45 * y * y) if y > 0 else (1 - 0.25 * y * y)
        elif tipo == "cubo": bpy.ops.mesh.primitive_cube_add(size=1)
        elif tipo == "cilindro": bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1, depth=1)
        elif tipo == "cono": bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=1, radius2=0.72, depth=1)
        elif tipo == "toro": bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.12, major_segments=32, minor_segments=10)
        o = bpy.context.object; m = o.data
        for p in m.polygons: p.use_smooth = True
        bpy.data.objects.remove(o); _MALLAS[tipo] = m
    return _MALLAS[tipo]
def obj(n, tipo, loc, tam, m, rot=(0, 0, 0), padre=None):
    me = malla(tipo)
    if not me.materials: me.materials.append(m)
    o = bpy.data.objects.new(n, me); sc.collection.objects.link(o)
    o.location = loc; o.scale = tam; o.rotation_euler = rot
    o.material_slots[0].link = "OBJECT"; o.material_slots[0].material = m   # material propio (la malla se comparte)
    if padre: o.parent = padre
    return o
def key(o, path, f, val, idx=None):
    if idx is None: setattr(o, path, val); o.keyframe_insert(path, frame=f)
    else: getattr(o, path)[idx] = val; o.keyframe_insert(path, index=idx, frame=f)
def texto3d(s, loc, m, size=0.45, padre=None, ext=0.04):
    cu = bpy.data.curves.new("t_" + s, "FONT"); cu.body = s; cu.size = size; cu.extrude = ext
    cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.bevel_depth = 0.008
    if os.path.exists(FUENTE): cu.font = bpy.data.fonts.load(FUENTE)
    o = bpy.data.objects.new("t_" + s, cu); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (math.pi / 2, 0, 0); o.data.materials.append(m)
    if padre: o.parent = padre
    return o
def lerp(a, b, t): return a + (b - a) * t
def mezcla(c, k): return tuple(min(1, x * k) for x in c)

# ============================== flores ==============================
VERDE = (0.08, 0.32, 0.08); VERDE_CL = (0.12, 0.42, 0.08)
# capa: n pétalos, ancho, largo, grosor, elevación abierta / cerrada (grados), desfase de giro, factor de color
FLORES = {
    "nochebuena": dict(color=(0.62, 0.0, 0.03), tallo=0.95, grosor=0.03, inclina=0.95, hojas_tallo=2, capas=[
        dict(n=6, w=0.10, l=0.36, t=0.014, ab=-4, ce=60, off=0, col="verde"),
        dict(n=6, w=0.10, l=0.32, t=0.014, ab=6, ce=82, off=30),
        dict(n=6, w=0.08, l=0.22, t=0.012, ab=20, ce=86, off=0, k=1.12)],
        centro="ciatios"),
    "rosa": dict(tam=1.5, color=(0.7, 0.0, 0.12), tallo=1.0, grosor=0.022, inclina=0.75, hojas_tallo=2, capas=[
        dict(n=5, w=0.15, l=0.16, t=0.02, ab=30, ce=80, off=0, k=1.0),
        dict(n=5, w=0.13, l=0.14, t=0.02, ab=48, ce=84, off=36, k=0.92),
        dict(n=5, w=0.11, l=0.12, t=0.02, ab=62, ce=86, off=10, k=0.85),
        dict(n=4, w=0.09, l=0.10, t=0.02, ab=72, ce=88, off=50, k=0.78),
        dict(n=3, w=0.07, l=0.08, t=0.02, ab=82, ce=89, off=20, k=0.7)], centro=None),
    "girasol": dict(color=(1.0, 0.72, 0.02), tallo=1.05, grosor=0.04, inclina=1.05, hojas_tallo=3, capas=[
        dict(n=20, w=0.05, l=0.22, t=0.012, ab=4, ce=78, off=0),
        dict(n=20, w=0.045, l=0.19, t=0.012, ab=14, ce=82, off=9, k=0.9)], centro="disco_grande"),
    "tulipan": dict(tam=1.2, color=(1.0, 0.2, 0.45), tallo=0.95, grosor=0.025, inclina=0.2, hojas_tallo=2, capas=[
        dict(n=3, w=0.13, l=0.27, t=0.022, ab=58, ce=84, off=0),
        dict(n=3, w=0.12, l=0.25, t=0.022, ab=66, ce=87, off=60, k=0.9)], centro=None),
    "orquidea": dict(color=(0.98, 0.75, 0.92), tallo=1.0, grosor=0.018, inclina=1.3, hojas_tallo=0, capas=[
        dict(n=3, w=0.09, l=0.21, t=0.014, ab=-2, ce=78, off=0),
        dict(n=2, w=0.17, l=0.18, t=0.014, ab=4, ce=80, off=90, k=1.04)], centro="labelo"),
    "cempasuchil": dict(tam=1.5, color=(1.0, 0.42, 0.0), tallo=0.85, grosor=0.025, inclina=0.85, hojas_tallo=3, capas=[
        dict(n=16, w=0.055, l=0.12, t=0.014, ab=8, ce=82, off=0),
        dict(n=14, w=0.05, l=0.11, t=0.014, ab=28, ce=84, off=12, k=1.06),
        dict(n=12, w=0.05, l=0.10, t=0.014, ab=48, ce=86, off=5, k=0.95),
        dict(n=10, w=0.045, l=0.08, t=0.014, ab=64, ce=88, off=17, k=1.08),
        dict(n=7, w=0.04, l=0.06, t=0.014, ab=78, ce=89, off=8, k=0.9)], centro=None),
    "margarita": dict(color=(0.98, 0.98, 0.96), tallo=0.95, grosor=0.018, inclina=1.0, hojas_tallo=2, capas=[
        dict(n=22, w=0.035, l=0.19, t=0.01, ab=4, ce=80, off=0)], centro="disco"),
    "lavanda": dict(tam=1.6, color=(0.55, 0.38, 0.9), tallo=0.8, grosor=0.014, inclina=0.0, hojas_tallo=2, capas=[], centro="espiga"),
}
NOMBRE = GUION.get("flor", "rosa")
if NOMBRE not in FLORES: raise SystemExit("flor desconocida: " + NOMBRE)
F = FLORES[NOMBRE]
if GUION.get("color"): F["color"] = tuple(GUION["color"])
SSS = 0.0
M_TALLO = mat("tallo", VERDE, 0.5); M_HOJA = mat("hoja", VERDE_CL, 0.45, coat=0.3)
M_PET = {}
def m_pet(k, verde=False):
    if verde: return M_HOJA
    if k not in M_PET: M_PET[k] = mat(f"pet{k}", mezcla(F["color"], k), 0.42, coat=0.25, sss=SSS)
    return M_PET[k]

def hacer_flor(nombre_obj, base, esc=1.0):
    """Construye la flor. Devuelve dict con raíz, tallo, cabeza, pivotes de pétalos y hojas."""
    raiz = vacio(nombre_obj, base); raiz.scale = (esc,) * 3
    tallo = obj(nombre_obj + "_tallo", "cilindro", (0, 0, F["tallo"] / 2), (F["grosor"], F["grosor"], F["tallo"]), M_TALLO, padre=raiz)
    # el tallo crece desde abajo: lo metemos en un vacío en la base
    tbase = vacio(nombre_obj + "_tbase", (0, 0, 0), raiz); tallo.parent = tbase
    cab = vacio(nombre_obj + "_cab", (0, 0, F["tallo"]), raiz)
    cabi = vacio(nombre_obj + "_cabi", (0, 0, 0), cab, rot=(F["inclina"], 0, 0))   # inclinación hacia la cámara
    cabi.scale = (F.get("tam", 1.0),) * 3
    piv = []
    for ci, c in enumerate(F["capas"]):
        for i in range(c["n"]):
            az = R(c["off"]) + 2 * math.pi * i / c["n"] + rng.uniform(-0.05, 0.05)
            pz = vacio(f"{nombre_obj}_az{ci}_{i}", (0, 0, 0.006 * ci), cabi, rot=(0, 0, az))
            pp = vacio(f"{nombre_obj}_pp{ci}_{i}", (0, 0, 0), pz)
            obj(f"{nombre_obj}_p{ci}_{i}", "petalo", (0, c["l"] * 0.92, 0), (c["w"], c["l"], c["t"]),
                m_pet(c.get("k", 1.0) * rng.uniform(0.95, 1.05) if c.get("col") != "verde" else 1, c.get("col") == "verde"), padre=pp)
            piv.append((pp, R(c["ab"]) + rng.uniform(-0.04, 0.04), R(c["ce"])))
    centro = []
    ce = F["centro"]
    if ce == "ciatios":
        mc = mat("ciatio", (0.85, 0.8, 0.1), 0.4, emit=0.15); mr = mat("ciatio_r", (0.7, 0.05, 0.05), 0.4)
        for i in range(7):
            a = 2 * math.pi * i / 6; r = 0 if i == 6 else 0.04
            centro.append(obj(f"{nombre_obj}_ci{i}", "esfera", (r * math.cos(a), r * math.sin(a), 0.03), (0.022, 0.022, 0.026), mc, padre=cabi))
            if i < 6: centro.append(obj(f"{nombre_obj}_cr{i}", "esfera", (r * math.cos(a) * 1.3, r * math.sin(a) * 1.3, 0.04), (0.008,) * 3, mr, padre=cabi))
    elif ce in ("disco", "disco_grande"):
        g = ce == "disco_grande"; r = 0.13 if g else 0.06
        mdc = mat("disco", (0.25, 0.12, 0.03) if g else (1.0, 0.72, 0.05), 0.7, emit=0 if g else 0.05)
        centro.append(obj(nombre_obj + "_disco", "esfera", (0, 0, 0.015), (r, r, r * 0.32), mdc, padre=cabi))
        if g:
            ms = mat("semillas", (0.12, 0.06, 0.02), 0.8)
            for i in range(60):    # espiral tipo girasol (ángulo áureo)
                a = i * 2.39996; rr = 0.115 * math.sqrt(i / 60)
                centro.append(obj(f"{nombre_obj}_s{i}", "esfera", (rr * math.cos(a), rr * math.sin(a), 0.045 - rr * 0.12), (0.011,) * 3, ms, padre=cabi))
    elif ce == "labelo":
        ml = mat("labelo", (0.8, 0.08, 0.45), 0.35, coat=0.4); my = mat("labelo_am", (1.0, 0.85, 0.2), 0.4)
        centro.append(obj(nombre_obj + "_lab", "petalo", (0, -0.07, 0.03), (0.06, 0.09, 0.04), ml, rot=(R(20), 0, math.pi), padre=cabi))
        centro.append(obj(nombre_obj + "_col", "esfera", (0, 0.0, 0.04), (0.025, 0.035, 0.025), my, padre=cabi))
    elif ce == "espiga":
        for i in range(34):
            z = 0.02 + i * 0.012; a = i * 2.39996; r = 0.028 * (1 - i / 50)
            o = obj(f"{nombre_obj}_esp{i}", "esfera", (r * math.cos(a), r * math.sin(a), z), (0.018,) * 3,
                    m_pet(rng.uniform(0.8, 1.15)), padre=cabi)
            piv.append((o, 1.0, 0.45))     # en lavanda "abrir" = crecer cada florecita (escala)
    hojas = []
    for i in range(F["hojas_tallo"]):
        z = F["tallo"] * (0.28 + 0.22 * i); a = math.pi * 0.5 + i * 2.2
        hp = vacio(f"{nombre_obj}_hp{i}", (0, 0, z), raiz, rot=(0, 0, a))
        hpp = vacio(f"{nombre_obj}_hpp{i}", (0, 0, 0), hp, rot=(R(35), 0, 0))
        obj(f"{nombre_obj}_h{i}", "petalo", (0, 0.13, 0), (0.06, 0.15, 0.012), M_HOJA, padre=hpp)
        hojas.append(hp)
    return dict(raiz=raiz, tbase=tbase, cab=cab, cabi=cabi, piv=piv, hojas=hojas, centro=centro)

# ============================== escenario: la florería ==============================
TEMA_COL = {"dato": ((1.0, 0.86, 0.9), (0.96, 0.62, 0.74)), "cuidado": ((0.86, 0.96, 0.86), (0.55, 0.8, 0.6)),
            "especie": ((1.0, 0.93, 0.8), (0.95, 0.72, 0.5))}
TEMA = GUION.get("tema", "dato")
PARED, ACENTO = TEMA_COL.get(TEMA, TEMA_COL["dato"])
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 4.5, 0), rotation=(math.pi / 2, 0, 0))
bpy.context.object.data.materials.append(mat("pared", PARED, 0.9, coat=0))
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.02))
bpy.context.object.data.materials.append(mat("piso", (0.92, 0.85, 0.76), 0.8, coat=0))
MADERA = mat("madera", (0.62, 0.38, 0.2), 0.55)
obj("mesa", "cubo", (0, 0.3, -0.06), (3.2, 2.2, 0.1), MADERA)
# repisas con macetitas de colores
COLS = [(1, 0.3, 0.5), (1, 0.8, 0.15), (0.6, 0.4, 1), (1, 0.5, 0.2), (1, 1, 1), (0.9, 0.15, 0.2)]
TERRA = mat("terracota", (0.78, 0.36, 0.2), 0.7)
for fila, z in enumerate([1.05, 1.95]):
    obj(f"repisa{fila}", "cubo", (0, 4.25, z), (6.5, 0.45, 0.07), MADERA)
    for k in range(9):
        x = -3.0 + k * 0.75 + fila * 0.35 + rng.uniform(-0.08, 0.08)
        obj(f"mac{fila}{k}", "cono", (x, 4.25, z + 0.16), (0.13, 0.13, 0.25), TERRA, rot=(math.pi, 0, 0))
        mcol = mat(f"bola{fila}{k}", COLS[(k + fila) % 6], 0.5)
        for j in range(3):
            obj(f"bol{fila}{k}{j}", "esfera", (x + rng.uniform(-0.1, 0.1), 4.25 + rng.uniform(-0.05, 0.05), z + 0.38 + rng.uniform(0, 0.15)),
                (0.09,) * 3, mcol if j else M_HOJA)
LETRERO = mat("letrero", (0.85, 0.25, 0.45), 0.4, emit=0.2)
texto3d("FLORANTIA", (0, 4.38, 2.75), LETRERO, size=0.55)

# recipiente y flor principal
REC = GUION.get("recipiente", "maceta")
if REC == "florero":
    mv = mat("florero", (0.9, 0.93, 1.0), 0.15, coat=0.6)
    obj("florero", "cilindro", (0, 0, 0.3), (0.2, 0.2, 0.6), mv); obj("florero_b", "toro", (0, 0, 0.6), (0.2, 0.2, 0.3), mv)
    obj("agua", "cilindro", (0, 0, 0.58), (0.18, 0.18, 0.01), mat("agua", (0.6, 0.85, 1.0), 0.1, emit=0.2))
    TOPE = 0.58
else:
    obj("maceta", "cono", (0, 0, 0.25), (0.3, 0.3, 0.5), TERRA, rot=(math.pi, 0, 0))
    obj("borde", "cilindro", (0, 0, 0.5), (0.33, 0.33, 0.1), TERRA)
    obj("tierra", "cilindro", (0, 0, 0.54), (0.3, 0.3, 0.03), mat("tierra", (0.22, 0.13, 0.07), 0.9))
    TOPE = 0.55
FL = hacer_flor("flor", (0, 0, TOPE))
AMIGAS = [hacer_flor("amiga0", (-0.16, 0.12, TOPE), 0.82), hacer_flor("amiga1", (0.17, 0.1, TOPE), 0.78)]
for k, a in enumerate(AMIGAS): a["raiz"].rotation_euler = (0, R(-14 if k == 0 else 14), R(25 if k == 0 else -25))
CABEZA_Z = TOPE + F["tallo"]

# luces y mundo
def area(loc, rot, e, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot); l = bpy.context.object
    l.data.energy = e; l.data.size = size; l.data.color = color
area((-2.5, -3.5, 4.2), (0.75, 0, -0.6), 700, 3.5, (1, 0.96, 0.9)); area((3, -2.5, 2.5), (1.1, 0, 1.0), 250, 3, (1, 0.88, 0.95))
area((0, 2.5, 3.6), (-0.8, 0, 0), 350, 2.5, (1, 0.9, 0.8))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (*PARED, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.8

# ============================== cámara ==============================
mira = vacio("mira", (0, 0, CABEZA_Z - 0.15))
bpy.ops.object.camera_add(location=(0.45, -3.4, CABEZA_Z + 0.1)); cam = bpy.context.object; sc.camera = cam
cam.data.lens = 40; tc = cam.constraints.new("TRACK_TO"); tc.target = mira; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
cam.data.dof.use_dof = True; cam.data.dof.focus_object = mira; cam.data.dof.aperture_fstop = 3.2

# ============================== utilerías animadas ==============================
def agua_mat(): return bpy.data.materials.get("gota") or mat("gota", (0.35, 0.7, 1.0), 0.1, emit=0.6)
reg = vacio("regadera", (1.6, -0.2, CABEZA_Z + 0.2)); reg.scale = (0, 0, 0)
MREG = mat("regadera_m", (0.3, 0.75, 0.6), 0.3, coat=0.5)
obj("reg_cuerpo", "cilindro", (0, 0, 0), (0.17, 0.17, 0.3), MREG, padre=reg)
obj("reg_pico", "cilindro", (-0.27, 0, 0.12), (0.025, 0.025, 0.42), MREG, rot=(0, R(-55), 0), padre=reg)
obj("reg_asa", "toro", (0.12, 0, 0.12), (0.13, 0.13, 0.13), MREG, rot=(math.pi / 2, 0, 0), padre=reg)
sol = vacio("sol", (0.72, 0.35, CABEZA_Z + 0.62)); sol.scale = (0, 0, 0)
MSOL = mat("sol_m", (1.0, 0.75, 0.1), 0.3, emit=4.0)
obj("sol_b", "esfera", (0, 0, 0), (0.22,) * 3, MSOL, padre=sol)
rayos = vacio("rayos", (0, 0, 0), sol, rot=(math.pi / 2, 0, 0))
for i in range(10):
    a = 2 * math.pi * i / 10
    obj(f"rayo{i}", "cubo", (0.36 * math.cos(a), 0.36 * math.sin(a), 0), (0.1, 0.035, 0.035), MSOL, rot=(0, 0, a), padre=rayos)
preg = texto3d("?", (0.62, -0.25, CABEZA_Z + 0.35), mat("preg", (0.95, 0.15, 0.45), 0.3, emit=0.8), size=0.6, ext=0.06); preg.scale = (0, 0, 0)
tij = vacio("tijeras", (0.38, -0.15, TOPE + 0.35)); tij.scale = (0, 0, 0)
MTIJ = mat("tij", (0.8, 0.82, 0.86), 0.2, coat=0.4); MTIJ_M = mat("tij_m", (1.0, 0.35, 0.55), 0.4)
hojas_t = []
for s in (-1, 1):
    h = vacio(f"hoja_t{s}", (0, 0, 0), tij)
    obj(f"filo{s}", "cubo", (-0.18, 0, 0), (0.34, 0.02, 0.05), MTIJ, padre=h)
    obj(f"mango{s}", "toro", (0.13, 0, s * 0.06), (0.07, 0.07, 0.1), MTIJ_M, rot=(math.pi / 2, 0, 0), padre=h)
    hojas_t.append(h)

# ============================== animación por escenas ==============================
escenas = GUION["escenas"]
DUR_DEF = dict(brota=2.0, florece=2.2, gira=2.0, acerca=2.2, aleja=1.6, riega=2.6, sol=2.2, marchita=2.0, revive=2.0,
               pregunta=1.8, ramo=2.2, lluvia_petalos=2.6, tijeras=2.0, pose=1.4)
inicios = []; f = 1
for e in escenas:
    if e["accion"] not in DUR_DEF: raise SystemExit("acción desconocida: " + e["accion"])
    n = max(18, round(float(e.get("dur", DUR_DEF[e["accion"]])) * FPS)); inicios.append((f, n)); f += n
NF = f - 1; sc.frame_start, sc.frame_end = 1, NF
prefs.keyframe_new_interpolation_type = "BEZIER"

def apertura(fl, fr, ap):
    for (pp, ab, ce) in fl["piv"]:
        if pp.type == "MESH":    # florecitas de lavanda
            s = lerp(ce, ab, ap); key(pp, "scale", fr, (0.018 * s, 0.018 * s, 0.018 * s * 1.2))
        else:
            key(pp, "rotation_euler", fr, lerp(ce, ab, ap), 0); s = 0.6 + 0.4 * ap; key(pp, "scale", fr, (s, s, s))
def crecimiento(fl, fr, g):
    key(fl["tbase"], "scale", fr, (1, 1, max(0.001, g)))
    key(fl["cab"], "location", fr, (0, 0, F["tallo"] * max(0.001, g)))
    s = max(0.001, 0.25 + 0.75 * g) if g > 0.001 else 0.001; key(fl["cab"], "scale", fr, (s, s, s))
    for h in fl["hojas"]: hs = max(0.001, min(1, g * 1.4)); key(h, "scale", fr, (hs, hs, hs))
def postura(fl, fr, caida=0.0, hacia_sol=0.0):
    key(fl["cab"], "rotation_euler", fr, (caida, hacia_sol, 0))
    key(fl["tbase"], "rotation_euler", fr, (caida * 0.25, hacia_sol * 0.3, 0))

# estado inicial
primera = escenas[0]["accion"]
G = 0.0 if primera == "brota" else 1.0
AP = 0.0 if primera in ("brota", "florece") else 1.0
CAIDA = 0.0; SOLT = 0.0; YAW = 0.0
crecimiento(FL, 1, G); apertura(FL, 1, AP); postura(FL, 1)
for a in AMIGAS: crecimiento(a, 1, 0); apertura(a, 1, 1)
key(FL["raiz"], "rotation_euler", 1, 0.0, 2)
CAM = [(1, (0.45, -3.4, CABEZA_Z + 0.1), (0, 0, CABEZA_Z - 0.15))]
SFX = []
def S(fr, tipo): SFX.append(((fr - 1) / FPS, tipo))
def camara(fr, loc, look): CAM.append((fr, loc, look))
VISTA_NORMAL = ((0.45, -3.4, CABEZA_Z + 0.1), (0, 0, CABEZA_Z - 0.15))
VISTA_CERCA = ((0.15, -1.55, CABEZA_Z + 0.45), (0, -0.25, CABEZA_Z + 0.1))
VISTA_ABAJO = ((0.55, -2.6, TOPE + 0.55), (0, 0, TOPE + 0.35))
cam_actual = VISTA_NORMAL
def lluvia(f0, f1, n=55):
    mpet = list(M_PET.values()) or [m_pet(1.0)]
    for i in range(n):
        o = obj(f"llu{f0}_{i}", "petalo", (0, 0, -5), (0.045, 0.07, 0.008), mpet[i % len(mpet)])
        s0 = f0 + int(rng.uniform(0, (f1 - f0) * 0.55)); dur = int(rng.uniform(1.3, 2.2) * FPS)
        x = rng.uniform(-1.3, 1.3); y = rng.uniform(-1.2, 0.8); z0 = CABEZA_Z + rng.uniform(1.2, 1.7)
        key(o, "scale", s0 - 1, (0, 0, 0)); key(o, "scale", s0, (0.045, 0.07, 0.008))
        prefs.keyframe_new_interpolation_type = "LINEAR"
        key(o, "location", s0, (x, y, z0)); key(o, "location", s0 + dur, (x + rng.uniform(-0.4, 0.4), y, max(0.05, z0 - 2.6)))
        key(o, "rotation_euler", s0, (rng.uniform(0, 6), rng.uniform(0, 6), 0))
        key(o, "rotation_euler", s0 + dur, (rng.uniform(6, 14), rng.uniform(6, 14), rng.uniform(0, 4)))
        prefs.keyframe_new_interpolation_type = "BEZIER"
def gotas(f0, f1, origen, destino):
    mg = agua_mat(); prefs.keyframe_new_interpolation_type = "LINEAR"
    for i, s0 in enumerate(range(f0, f1, 2)):
        o = obj(f"gota{s0}", "esfera", (0, 0, -5), (0.022, 0.022, 0.035), mg)
        jx = rng.uniform(-0.04, 0.04)
        key(o, "scale", s0 - 1, (0, 0, 0)); key(o, "scale", s0, (0.022, 0.022, 0.035))
        key(o, "location", s0, Vector(origen) + Vector((jx, 0, 0)))
        key(o, "location", s0 + 9, Vector(destino) + Vector((jx * 3, rng.uniform(-0.05, 0.05), 0)))
        key(o, "scale", s0 + 9, (0.022, 0.022, 0.035)); key(o, "scale", s0 + 10, (0, 0, 0))
    prefs.keyframe_new_interpolation_type = "BEZIER"
def aparece(o, f0, f1, s=1.0):
    key(o, "scale", f0, (0, 0, 0)); key(o, "scale", f0 + 7, (s * 1.12,) * 3); key(o, "scale", f0 + 10, (s,) * 3)
    key(o, "scale", f1 - 5, (s,) * 3); key(o, "scale", f1, (0, 0, 0))

for i, (e, (f0, n)) in enumerate(zip(escenas, inicios)):
    a = e["accion"]; f1 = f0 + n - 1
    # sostener estado al inicio de la escena
    crecimiento(FL, f0, G); apertura(FL, f0, AP); postura(FL, f0, CAIDA, SOLT); key(FL["raiz"], "rotation_euler", f0, YAW, 2)
    nueva_cam = cam_actual if a in ("gira", "pose") else VISTA_NORMAL
    if a == "brota":
        S(f0 + 2, "pop"); G = 1.0; AP = 0.0
        crecimiento(FL, f0 + int(n * 0.85), G); apertura(FL, f0 + int(n * 0.85), AP)
    elif a == "florece":
        S(f0 + int(n * 0.2), "sparkle"); AP = 1.0; G = 1.0
        crecimiento(FL, f0 + 4, G); apertura(FL, f0 + int(n * 0.8), AP)
    elif a == "gira":
        S(f0 + 2, "whoosh"); YAW += 2 * math.pi; key(FL["raiz"], "rotation_euler", f0 + int(n * 0.9), YAW, 2)
    elif a == "acerca":
        S(f0 + 1, "whoosh"); nueva_cam = VISTA_CERCA
    elif a == "aleja":
        S(f0 + 1, "whoosh"); nueva_cam = VISTA_NORMAL
    elif a == "riega":
        nueva_cam = VISTA_NORMAL
        key(reg, "location", f0, (1.6, -0.2, CABEZA_Z + 0.1)); key(reg, "scale", f0, (0, 0, 0))
        key(reg, "scale", f0 + 6, (1, 1, 1)); key(reg, "location", f0 + 10, (0.62, -0.15, TOPE + 0.55))
        key(reg, "rotation_euler", f0 + 10, (0, 0, 0)); key(reg, "rotation_euler", f0 + 16, (0, R(-32), 0))
        key(reg, "rotation_euler", f1 - 8, (0, R(-32), 0)); key(reg, "rotation_euler", f1 - 3, (0, 0, 0))
        key(reg, "scale", f1 - 3, (1, 1, 1)); key(reg, "location", f1 - 3, (0.62, -0.15, TOPE + 0.55)); key(reg, "location", f1, (1.5, -0.2, CABEZA_Z)); key(reg, "scale", f1, (0, 0, 0))
        gotas(f0 + 16, f1 - 8, (0.26, -0.15, TOPE + 0.5), (0.12, -0.12, TOPE))
        S(f0 + 15, "agua"); S(f0 + 26, "agua")
        if CAIDA: CAIDA = 0.0; AP = 1.0; postura(FL, f1, CAIDA, SOLT); apertura(FL, f1, AP)
    elif a == "sol":
        S(f0 + 3, "ding"); aparece(sol, f0, f1)
        key(rayos, "rotation_euler", f0, 0.0, 2); key(rayos, "rotation_euler", f1, 1.4, 2)
        SOLT = 0.45; postura(FL, f0 + int(n * 0.6), CAIDA, SOLT); SOLT = 0.0; postura(FL, f1, CAIDA, SOLT)
    elif a == "marchita":
        S(f0 + 3, "triste"); CAIDA = 1.0; AP = 0.45; postura(FL, f0 + int(n * 0.7), CAIDA, SOLT); apertura(FL, f0 + int(n * 0.7), AP)
    elif a == "revive":
        S(f0 + 3, "sparkle"); CAIDA = 0.0; AP = 1.0; postura(FL, f0 + int(n * 0.6), CAIDA, SOLT); apertura(FL, f0 + int(n * 0.6), AP)
    elif a == "pregunta":
        S(f0 + 2, "boing"); aparece(preg, f0, f1)
        key(preg, "rotation_euler", f0, R(-20), 2); key(preg, "rotation_euler", f1, R(20), 2)
        key(preg, "location", f0, (0.62, -0.25, CABEZA_Z + 0.3)); key(preg, "location", f1, (0.62, -0.25, CABEZA_Z + 0.42))
    elif a == "ramo":
        for k, am in enumerate(AMIGAS):
            fs = f0 + 2 + k * 8; S(fs, "pop"); crecimiento(am, fs, 0.0); crecimiento(am, fs + int(n * 0.55), 1.0)
        nueva_cam = VISTA_NORMAL
    elif a == "lluvia_petalos":
        S(f0 + 2, "sparkle"); lluvia(f0, f1 + 1)
    elif a == "tijeras":
        nueva_cam = VISTA_ABAJO; S(f0 + int(n * 0.45), "corte")
        key(tij, "scale", f0, (0, 0, 0)); key(tij, "scale", f0 + 6, (1, 1, 1)); key(tij, "rotation_euler", f0, (0, R(-30), 0))
        for s, h in zip((-1, 1), hojas_t):
            key(h, "rotation_euler", f0 + 6, (0, 0, s * 0.45)); key(h, "rotation_euler", f0 + int(n * 0.45), (0, 0, 0))
            key(h, "rotation_euler", f0 + int(n * 0.6), (0, 0, s * 0.45))
        key(tij, "scale", f1 - 4, (1, 1, 1)); key(tij, "scale", f1, (0, 0, 0))
    # pose: solo el vaivén
    if nueva_cam is not cam_actual or i == 0:
        camara(f0, *cam_actual); camara(f0 + min(14, n - 2), *nueva_cam); cam_actual = nueva_cam
    camara(f1, *cam_actual)
    crecimiento(FL, f1, G); apertura(FL, f1, AP); postura(FL, f1, CAIDA, SOLT); key(FL["raiz"], "rotation_euler", f1, YAW, 2)

# vaivén suave (viento) en toda la toma
prefs.keyframe_new_interpolation_type = "BEZIER"
for fr in range(1, NF + 1, 8):
    key(FL["raiz"], "rotation_euler", fr, 0.045 * math.sin(fr / 13.0), 1)
    key(FL["raiz"], "rotation_euler", fr, 0.03 * math.sin(fr / 17.0 + 1), 0)
CAM.sort(key=lambda c: c[0])
vist = {}
for fr, loc, look in CAM:
    if fr in vist: continue
    vist[fr] = 1
    # pequeño paneo lateral continuo para que la toma respire
    dx = 0.12 * math.sin(fr / 40.0)
    key(cam, "location", fr, (loc[0] + dx, loc[1], loc[2])); key(mira, "location", fr, look)

# ============================== render de cuadros ==============================
r = sc.render; r.engine = "CYCLES"
sc.cycles.device = "CPU"; sc.cycles.samples = MUESTRAS; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 1; sc.cycles.transparent_max_bounces = 2
r.resolution_x, r.resolution_y, r.resolution_percentage = 540, 960, 100
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Punchy"; sc.view_settings.exposure = -0.15
r.image_settings.file_format = "JPEG"; r.image_settings.quality = 92

f0p, n0p = inicios[0]
PORTADA = f0p + int(n0p * 0.85) if escenas[0]["accion"] in ("florece", "brota") else f0p + int(n0p * 0.6)
tmp = (VISTA or os.path.splitext(SALIDA)[0] + "_cuadros"); os.makedirs(tmp, exist_ok=True)
if VISTA:
    cuadros = sorted(set([PORTADA] + [f0 + int(n * 0.6) for f0, n in inicios]))
else:
    cuadros = list(range(1, NF + 1))
t0 = time.time()
for fr in cuadros:
    p = f"{tmp}/f{fr:04d}.jpg"
    if os.path.exists(p) and not VISTA: continue
    sc.frame_set(fr); r.filepath = p + ".tmp.jpg"; bpy.ops.render.render(write_still=True); os.replace(p + ".tmp.jpg", p)
    print(f"cuadro {fr}/{NF} {time.time() - t0:.0f}s", flush=True)

# ============================== textos, audio y video ==============================
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.join(AQUI, "..", "render")); import shitxuia as S2
W, H = 1080, 1920; TINTA = (40, 90, 60)
GANCHO = GUION.get("gancho", ""); CIERRE = GUION.get("cierre", "Sigue a Florantia para más flores")
DUR = NF / FPS
ETIQ = {"dato": "DATO CURIOSO", "cuidado": "CUIDADOS", "especie": "CONOCE LA FLOR"}
BADGE_COL = [(225, 60, 120), (60, 150, 95), (240, 130, 40), (150, 80, 200), (210, 40, 70)]

def capas(img, t):
    for i, (e, (f0, n)) in enumerate(zip(escenas, inicios)):
        a0 = (f0 - 1) / FPS; a1 = (f0 - 1 + n) / FPS
        if not (a0 <= t < a1): continue
        txt = e.get("texto") or (GANCHO if i == 0 else "")
        if txt and not (CIERRE and t >= DUR - 1.6):
            al = min(1, (t - a0) / 0.2, (a1 - t) / 0.2) if i else min(1, (a1 - t) / 0.2)
            S2.card(img, 1420, [txt], alpha=max(0, al), ink=TINTA)
        bd = e.get("badge") or (ETIQ.get(TEMA) if i == 0 else None)
        if bd: S2.badge(img, bd, t - a0 - 0.1, BADGE_COL[i % len(BADGE_COL)], y=150)
    if CIERRE and t >= DUR - 1.6:
        tt = t - (DUR - 1.6); al = min(1, tt / 0.25); sl = int(40 * (1 - S2.ease_out(tt / 0.35)))
        S2.card(img, 1420, [CIERRE], alpha=al, slide=sl, ink=TINTA)

from PIL import ImageEnhance
def cargar(fr):   # AgX deslava los colores: se les devuelve saturación aquí
    im = Image.open(f"{tmp}/f{fr:04d}.jpg").resize((W, H), Image.LANCZOS)
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.45)).enhance(1.08)
    return im.convert("RGBA")
portada = cargar(PORTADA)
if GANCHO: S2.card(portada, 1420, [GANCHO], ink=TINTA)
S2.badge(portada, ETIQ.get(TEMA, "FLORANTIA"), 1.0, BADGE_COL[0], y=150)
if VISTA:
    portada.convert("RGB").save(os.path.join(VISTA, "portada.jpg"), quality=92)
    for f0, n in inicios:
        fr = f0 + int(n * 0.6); im = cargar(fr); capas(im, (fr - 1) / FPS); im.convert("RGB").save(f"{VISTA}/escena_{fr:04d}.jpg", quality=90)
    print("vista lista en", VISTA, "| duración", round(DUR, 1), "s |", NF, "cuadros"); sys.exit(0)

def sfx(tipo, i):
    if tipo == "agua":
        n = int(0.6 * S2.SR); rs = np.random.RandomState(i); tt = np.arange(n) / S2.SR
        return 0.35 * np.convolve(rs.randn(n), np.ones(6) / 6, mode="same") * np.sin(np.pi * tt / 0.6)
    if tipo == "corte":
        n = int(0.12 * S2.SR); rs = np.random.RandomState(i)
        return 0.6 * rs.randn(n) * np.exp(-np.arange(n) / 600)
    if tipo == "triste":
        n = int(0.7 * S2.SR); tt = np.arange(n) / S2.SR; fq = 700 - 400 * tt / 0.7
        return 0.3 * np.sin(2 * np.pi * np.cumsum(fq) / S2.SR) * np.sin(np.pi * tt / 0.7)
    return S2.sfx(tipo, i)

portada.convert("RGB").save(os.path.splitext(SALIDA)[0] + ".jpg", quality=92)
semilla = int(GUION.get("semilla", 1))
S2.make_music(SALIDA + ".m.wav", DUR, semilla=semilla, tempo=104)
mus = S2._read_wav(SALIDA + ".m.wav"); n_a = int((DUR + 0.3) * S2.SR); mix = np.zeros(n_a); m_ = mus[:n_a]; mix[:len(m_)] += m_ * 0.5
for i, (t, k) in enumerate(SFX):
    s_ = sfx(k, i) * 1.3; st = int(t * S2.SR)
    if st >= n_a: continue
    e_ = min(n_a, st + len(s_)); mix[st:e_] += s_[:e_ - st]
mix = mix / (np.abs(mix).max() or 1) * 0.9
with wave.open(SALIDA + ".a.wav", "wb") as wv:
    wv.setnchannels(2); wv.setsampwidth(2); wv.setframerate(S2.SR)
    wv.writeframes(np.repeat((mix * 32767).astype(np.int16)[:, None], 2, axis=1).tobytes())
OFPS = 30
ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(OFPS),
                       "-i", "-", "-i", SALIDA + ".a.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", SALIDA + ".tmp.mp4"], stdin=subprocess.PIPE)
cache = {}
for i in range(int(DUR * OFPS)):
    t = i / OFPS
    if i == 0: img = portada.copy()
    else:
        k = min(NF, int(t * FPS) + 1)
        if k not in cache: cache.clear(); cache[k] = cargar(k)
        img = cache[k].copy(); capas(img, t)
    ff.stdin.write(img.convert("RGB").tobytes())
ff.stdin.close(); ff.wait()
if ff.returncode != 0: raise SystemExit("ffmpeg falló")
os.replace(SALIDA + ".tmp.mp4", SALIDA)
for x in (SALIDA + ".m.wav", SALIDA + ".a.wav"): os.remove(x)
import shutil; shutil.rmtree(tmp, ignore_errors=True)
print("listo", SALIDA, f"{DUR:.1f}s", f"render {time.time() - t0:.0f}s")
