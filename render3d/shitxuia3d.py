#!/usr/bin/env python3
"""Shitxuia 3D (estilo bloques): guion JSON -> video vertical 1080x1920 con música y efectos.

USO
  python3 render3d/shitxuia3d.py guion.json salida.mp4            # video completo (+ salida.jpg = portada)
  python3 render3d/shitxuia3d.py guion.json --vista carpeta       # 1 cuadro por escena + portada.jpg (rápido, para revisar)
  Opciones: --muestras N (6 por defecto), --fps 24
Requisitos: pip install bpy pillow numpy --break-system-packages  (Blender 4.2+ como módulo). Sin GPU: ~5-8 s por cuadro.

GUION (JSON)
{
  "escenario": "sala_navidad" | "cocina" | "nieve" | "posada" | "recamara" | "parque",
  "disfraz": "ninguno" | "gorro_santa" | "bufanda" | "lentes" | "gorro_chef" | "corona" | "sombrero",
  "nieve": true,                # nieve cayendo (siempre sí en "nieve")
  "semilla": 7,                 # música y detalles distintos por video
  "gancho": "Texto de portada (máx. 8 palabras)",
  "cierre": "Sígueme: mañana la parte 2",     # tarjeta final (último 1.6 s)
  "escenas": [
     {"accion": "sale_regalo", "dur": 2.2, "texto": "...", "badge": "¡SORPRESA!", "expresion": "feliz", "objeto": "tamal"},
     ...
  ]
}
ACCIONES (dur sugerida en s): sale_regalo 2.2 · cae_del_cielo 1.6 · entra_caminando 2.0 · curioso 2.0 · baila 3.0 ·
  brinca_feliz 2.0 · gira 1.4 · sorprendido 1.6 · enojado 2.0 · triste 2.2 · duerme 2.4 · come 2.4 (objeto: tamal,
  croquetas, pastel, pan, pizza) · tiembla_frio 2.0 · saluda 1.8 · enamorado 2.0 · pinata 2.4 · guino 1.6 · pose 1.2
EXPRESIONES: normal, feliz, sorprendido, enojado, triste, dormido (cada acción ya trae la suya).
Texto: "texto" = tarjeta abajo durante la escena; "badge" = etiqueta corta arriba. Duración total ideal 10-13 s.
"""
import json, math, os, random, subprocess, sys, time, wave

ARGS = sys.argv[1:]
if not ARGS or ARGS[0] in ("-h", "--help"):
    print(__doc__); sys.exit(0)
GUION = json.load(open(ARGS[0], encoding="utf-8"))
VISTA = ARGS[ARGS.index("--vista") + 1] if "--vista" in ARGS else None
SALIDA = None if VISTA else ARGS[1]
MUESTRAS = int(ARGS[ARGS.index("--muestras") + 1]) if "--muestras" in ARGS else 6
FPS = int(ARGS[ARGS.index("--fps") + 1]) if "--fps" in ARGS else 24
AQUI = os.path.dirname(os.path.abspath(__file__))

import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS
rng = random.Random(GUION.get("semilla", 1))
prefs = bpy.context.preferences.edit

# ============================== utilidades ==============================
def mat(name, color, rough=0.32, emit=0.0, coat=0.35):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.15
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1); b.inputs["Emission Strength"].default_value = emit
    return m

def upd(): bpy.context.view_layer.update()
def par(o, p):
    upd(); o.parent = p; o.matrix_parent_inverse = p.matrix_world.inverted(); upd(); return o
def vacio(n, loc=(0, 0, 0), p=None):
    e = bpy.data.objects.new(n, None); sc.collection.objects.link(e); e.location = loc
    return par(e, p) if p else e
def bloque(n, loc, tam, m, rot=(0, 0, 0), bisel=0.035, padre=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = bpy.context.object
    o.name = n; o.scale = tam; o.data.materials.append(m)
    if bisel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bisel; b.segments = 3; b.limit_method = "NONE"
        bpy.ops.object.shade_smooth()
    if padre: par(o, padre)
    return o
def key(o, path, f, val, idx=None):
    if idx is None: setattr(o, path, val); o.keyframe_insert(path, frame=f)
    else: getattr(o, path)[idx] = val; o.keyframe_insert(path, index=idx, frame=f)
def texto3d(s, loc, m, size=0.45, padre=None):
    cu = bpy.data.curves.new("t_" + s, "FONT"); cu.body = s; cu.size = size; cu.extrude = 0.05
    cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.bevel_depth = 0.01
    o = bpy.data.objects.new("t_" + s, cu); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (math.pi / 2, 0, 0); o.data.materials.append(m)
    if padre: par(o, padre)
    return o
def pixel_corazon(n, loc, tam, m):
    """Corazón de pixeles (bloques)."""
    e = vacio(n, loc)
    pat = ["01010", "11111", "11111", "01110", "00100"]
    for r, fila in enumerate(pat):
        for c, ch in enumerate(fila):
            if ch == "1":
                bloque(f"{n}_{r}{c}", (loc[0] + (c - 2) * tam, loc[1], loc[2] + (2 - r) * tam), (tam, tam, tam), m, bisel=0.01, padre=e)
    return e

# ============================== materiales ==============================
P_BLANCO = mat("p_blanco", (0.97, 0.93, 0.86)); P_CREMA = mat("p_crema", (0.99, 0.88, 0.72))
P_CARAMELO = mat("p_caramelo", (0.72, 0.36, 0.10)); P_CARAMELO_OS = mat("p_caramelo_os", (0.5, 0.22, 0.06))
P_NEGRO = mat("p_negro", (0.01, 0.01, 0.012), 0.15); P_BRILLO = mat("p_brillo", (1, 1, 1), 0.2, emit=2.0)
P_RUBOR = mat("p_rubor", (1.0, 0.38, 0.5), 0.6); P_ROSA = mat("p_rosa", (1.0, 0.16, 0.5), 0.25)
P_BOCA = mat("p_boca", (0.3, 0.04, 0.07), 0.5); P_LENGUA = mat("p_lengua", (1.0, 0.42, 0.52), 0.3)
ROJO = mat("rojo", (0.86, 0.05, 0.09), 0.35); DORADO = mat("dorado", (1.0, 0.72, 0.18), 0.25, emit=0.4)
VERDE = mat("verde", (0.04, 0.42, 0.17), 0.6); AZUL = mat("azul", (0.18, 0.48, 0.95), 0.4)
BLANCO = mat("blanco", (0.98, 0.97, 0.96), 0.6); NIEVE_M = mat("nieve", (1, 1, 1), 0.5, emit=0.6)
AMARILLO = mat("amarillo", (1.0, 0.85, 0.1), 0.3, emit=0.8); CAFE = mat("cafe", (0.4, 0.2, 0.08), 0.6)
CIELO_AZ = mat("lagrima", (0.3, 0.7, 1.0), 0.1, emit=0.5); GRIS = mat("gris", (0.75, 0.75, 0.78), 0.5)
CONF = [mat(f"conf{i}", c, 0.4, emit=0.25) for i, c in enumerate(
    [(1, 0.2, 0.5), (1, 0.8, 0.1), (0.2, 0.6, 1), (0.3, 0.85, 0.4), (0.7, 0.3, 1), (1, 0.45, 0.1)])]

# ============================== personaje ==============================
raiz = vacio("raiz"); cuerpo = vacio("cuerpo", (0, 0, 0), raiz)
cab = vacio("cabeza", (0, -0.3, 0.88), cuerpo)
bloque("torso", (0, 0.05, 0.6), (0.66, 0.92, 0.52), P_BLANCO, padre=cuerpo)
bloque("manta", (0, 0.2, 0.88), (0.68, 0.6, 0.1), P_CARAMELO, padre=cuerpo)
bloque("pecho", (0, -0.42, 0.55), (0.5, 0.06, 0.4), P_CREMA, bisel=0.02, padre=cuerpo)
patas_del, patas_tras = [], []
for s in (-1, 1):
    pv = vacio(f"hombro{s}", (s * 0.2, -0.28, 0.45), cuerpo)
    bloque(f"pata_d{s}", (s * 0.2, -0.28, 0.2), (0.22, 0.24, 0.42), P_BLANCO, padre=pv)
    bloque(f"pie_d{s}", (s * 0.2, -0.33, 0.05), (0.24, 0.3, 0.1), P_CREMA, bisel=0.03, padre=pv); patas_del.append(pv)
    pt = vacio(f"cadera{s}", (s * 0.2, 0.36, 0.45), cuerpo)
    bloque(f"pata_t{s}", (s * 0.2, 0.36, 0.2), (0.22, 0.24, 0.42), P_BLANCO, padre=pt)
    bloque(f"pie_t{s}", (s * 0.2, 0.33, 0.05), (0.24, 0.3, 0.1), P_CREMA, bisel=0.03, padre=pt); patas_tras.append(pt)
colap = vacio("cola_pv", (0, 0.5, 0.8), cuerpo)
bloque("cola", (0, 0.58, 1.02), (0.2, 0.2, 0.42), P_CARAMELO, rot=(-0.45, 0, 0), padre=colap)
bloque("cola_punta", (0, 0.68, 1.22), (0.22, 0.22, 0.16), P_CARAMELO_OS, rot=(-0.45, 0, 0), padre=colap)
bloque("cabeza_b", (0, -0.35, 1.28), (0.95, 0.82, 0.82), P_BLANCO, bisel=0.06, padre=cab)
bloque("mancha_iz", (-0.25, -0.762, 1.36), (0.34, 0.02, 0.3), P_CARAMELO, bisel=0.01, padre=cab)
bloque("hocico", (0, -0.86, 1.08), (0.4, 0.2, 0.26), P_CREMA, bisel=0.05, padre=cab)
bloque("nariz", (0, -0.97, 1.16), (0.14, 0.05, 0.09), P_NEGRO, bisel=0.02, padre=cab)
bloque("nariz_br", (0.035, -0.996, 1.185), (0.035, 0.01, 0.02), P_BRILLO, bisel=0, padre=cab)
bloque("boca", (0, -0.962, 1.0), (0.12, 0.02, 0.045), P_BOCA, bisel=0.01, padre=cab)
lengua = bloque("lengua", (0, -0.965, 0.96), (0.08, 0.04, 0.08), P_LENGUA, bisel=0.015, padre=cab)
ojos, cejas, orejas = [], [], []
for s in (-1, 1):
    op = vacio(f"ojo_pv{s}", (s * 0.24, -0.775, 1.36), cab); ojos.append(op)
    bloque(f"ojo{s}", (s * 0.24, -0.775, 1.36), (0.17, 0.02, 0.22), P_NEGRO, bisel=0.03, padre=op)
    bloque(f"br{s}", (s * 0.24 + 0.035, -0.79, 1.41), (0.065, 0.01, 0.065), P_BRILLO, bisel=0.01, padre=op)
    bloque(f"br2{s}", (s * 0.24 - 0.04, -0.79, 1.3), (0.03, 0.01, 0.03), P_BRILLO, bisel=0.005, padre=op)
    bloque(f"rubor{s}", (s * 0.37, -0.772, 1.13), (0.14, 0.012, 0.07), P_RUBOR, bisel=0.01, padre=cab)
    cp = vacio(f"ceja_pv{s}", (s * 0.24, -0.78, 1.55), cab)
    bloque(f"ceja{s}", (s * 0.24, -0.78, 1.55), (0.22, 0.03, 0.05), P_CARAMELO_OS, bisel=0.01, padre=cp)
    cp.scale = (0, 0, 0); cejas.append(cp)
    orp = vacio(f"oreja_pv{s}", (s * 0.5, -0.38, 1.6), cab); orejas.append(orp)
    bloque(f"oreja{s}", (s * 0.53, -0.38, 1.22), (0.14, 0.36, 0.62), P_CARAMELO, rot=(0, s * 0.08, 0), padre=orp)
    bloque(f"oreja_p{s}", (s * 0.56, -0.38, 0.92), (0.15, 0.37, 0.12), P_CARAMELO_OS, rot=(0, s * 0.08, 0), padre=orp)
bloque("copete", (0, -0.38, 1.8), (0.34, 0.32, 0.26), P_CARAMELO, padre=cab)
for s in (-1, 1):
    bloque(f"lazo{s}", (s * 0.2, -0.4, 2.02), (0.28, 0.1, 0.2), P_ROSA, rot=(0, s * 0.3, 0), padre=cab)
bloque("nudo", (0, -0.42, 2.0), (0.13, 0.12, 0.13), P_ROSA, padre=cab)

# disfraces
DISFRAZ = GUION.get("disfraz", "ninguno")
if DISFRAZ == "gorro_santa":
    g = vacio("gorro", (0.28, -0.55, 1.72), cab)
    rojo2 = mat("g_rojo", (0.9, 0.05, 0.08))
    bloque("g_borde", (0.28, -0.55, 1.72), (0.5, 0.5, 0.12), P_BLANCO, padre=g)
    bloque("g1", (0.28, -0.55, 1.88), (0.42, 0.42, 0.22), rojo2, padre=g)
    bloque("g2", (0.33, -0.55, 2.06), (0.3, 0.3, 0.18), rojo2, padre=g)
    bloque("g3", (0.42, -0.55, 2.2), (0.18, 0.18, 0.14), rojo2, padre=g)
    bloque("g_pom", (0.52, -0.55, 2.3), (0.15, 0.15, 0.15), P_BLANCO, padre=g)
    g.rotation_euler = (0.05, 0.45, 0)
elif DISFRAZ == "bufanda":
    rayas = [mat("buf_r", (0.9, 0.1, 0.15)), P_BLANCO]
    for i, x in enumerate([-0.3, -0.15, 0, 0.15, 0.3]):
        bloque(f"buf{i}", (x, -0.42, 0.88), (0.16, 0.62, 0.16), rayas[i % 2], bisel=0.02, padre=cuerpo)
    bloque("buf_cae", (0.22, -0.55, 0.6), (0.16, 0.08, 0.45), rayas[0], bisel=0.02, padre=cuerpo)
elif DISFRAZ == "lentes":
    for s in (-1, 1):
        bloque(f"lente{s}", (s * 0.24, -0.8, 1.36), (0.26, 0.03, 0.26), mat(f"lente_m{s}", (0.05, 0.05, 0.06), 0.1), bisel=0.01, padre=cab)
    bloque("puente", (0, -0.8, 1.42), (0.2, 0.03, 0.04), P_NEGRO, bisel=0, padre=cab)
elif DISFRAZ == "gorro_chef":
    bloque("chef_b", (0, -0.4, 1.78), (0.6, 0.6, 0.18), P_BLANCO, padre=cab)
    bloque("chef_t", (0, -0.4, 2.05), (0.75, 0.7, 0.4), P_BLANCO, padre=cab)
elif DISFRAZ == "corona":
    bloque("cor_b", (0, -0.4, 1.78), (0.56, 0.5, 0.14), DORADO, padre=cab)
    for x in (-0.2, 0, 0.2):
        bloque(f"cor_p{x}", (x, -0.4, 1.94), (0.12, 0.12, 0.2), DORADO, padre=cab)
elif DISFRAZ == "sombrero":
    s_m = mat("sombrero", (0.85, 0.65, 0.3), 0.6)
    bloque("som_ala", (0, -0.38, 1.73), (1.3, 1.2, 0.07), s_m, padre=cab)
    bloque("som_copa", (0, -0.38, 1.9), (0.6, 0.55, 0.3), s_m, padre=cab)
    bloque("som_cinta", (0, -0.38, 1.79), (0.62, 0.57, 0.07), ROJO, bisel=0.01, padre=cab)

# ============================== escenario ==============================
ESC = GUION.get("escenario", "sala_navidad")
CFG = {
    "sala_navidad": dict(pared=(1.0, 0.78, 0.86), piso=((0.8, 0.1, 0.22), (0.98, 0.97, 0.96)), mundo=(1, 0.9, 0.93), luz=1.0),
    "cocina": dict(pared=(1.0, 0.93, 0.78), piso=((0.95, 0.85, 0.65), (0.98, 0.97, 0.94)), mundo=(1, 0.96, 0.9), luz=1.0),
    "nieve": dict(pared=None, piso=((0.95, 0.97, 1.0), (0.88, 0.92, 1.0)), mundo=(0.55, 0.75, 1.0), luz=1.1),
    "posada": dict(pared=(0.16, 0.12, 0.35), piso=((0.8, 0.45, 0.2), (0.95, 0.7, 0.4)), mundo=(0.35, 0.3, 0.6), luz=0.85),
    "recamara": dict(pared=(0.8, 0.72, 1.0), piso=((0.75, 0.6, 0.95), (0.95, 0.92, 1.0)), mundo=(0.92, 0.88, 1.0), luz=0.95),
    "parque": dict(pared=None, piso=((0.35, 0.75, 0.3), (0.45, 0.85, 0.38)), mundo=(0.6, 0.82, 1.0), luz=1.15),
}.get(ESC)
if CFG is None: raise SystemExit(f"escenario desconocido: {ESC}")
L = Vector((0, -1.9, 0))   # lugar principal de Shitxuia

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
bpy.context.object.data.materials.append(mat("suelo", CFG["piso"][1], 0.8, coat=0))
for i in range(-4, 5):
    for j in range(-4, 4):
        bloque(f"loseta{i}{j}", (i * 0.5, -1.9 + j * 0.5, 0.02), (0.48, 0.48, 0.04),
               mat(f"los{(i + j) % 2}", CFG["piso"][(i + j) % 2], 0.6) if False else
               (bpy.data.materials.get(f"los{(i + j) % 2}") or mat(f"los{(i + j) % 2}", CFG["piso"][(i + j) % 2], 0.6)), bisel=0.015)
if CFG["pared"]:
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 4.5, 0), rotation=(math.pi / 2, 0, 0))
    bpy.context.object.data.materials.append(mat("pared", CFG["pared"], 0.9, coat=0))
focos = []
def serie_luces(z0=3.3):
    for k in range(15):
        x = -3.5 + k * 0.5; z = z0 - 0.45 * math.cos((x / 3.5) * math.pi / 2) ** 0.5
        m = mat(f"foco{k}", [(1, 0.2, 0.3), (1, 0.85, 0.2), (0.3, 0.7, 1), (0.3, 1, 0.45)][k % 4], 0.2, emit=6)
        bloque(f"foco{k}", (x, 4.35, z), (0.13, 0.13, 0.17), m, bisel=0.02); focos.append(m)
def arbol_navidad(x, y):
    bloque("tronco", (x, y, 0.2), (0.3, 0.3, 0.4), CAFE)
    for (z, r) in [(0.55, 1.5), (1.05, 1.15), (1.5, 0.8), (1.9, 0.45)]:
        bloque("arbol", (x, y, z), (r, r, 0.45), VERDE, bisel=0.04)
    bloque("estrella", (x, y, 2.28), (0.22, 0.08, 0.22), DORADO, (0, 0.785, 0))
    for i in range(10):
        a = rng.uniform(0, 2 * math.pi); z = rng.uniform(0.4, 1.9); r = 0.75 * (1 - (z - 0.2) / 2.3) + 0.1
        bloque(f"bola{i}", (x + r * math.cos(a), y + r * math.sin(a), z), (0.13,) * 3, [ROJO, AZUL, DORADO, P_ROSA][i % 4])
def pino(x, y, s=1.0):
    bloque("pino_t", (x, y, 0.25 * s), (0.25 * s, 0.25 * s, 0.5 * s), CAFE)
    for k, (z, r) in enumerate([(0.7, 1.2), (1.2, 0.9), (1.65, 0.6), (2.0, 0.3)]):
        bloque(f"pino{k}", (x, y, z * s), (r * s, r * s, 0.45 * s), VERDE, bisel=0.04)
        bloque(f"pino_n{k}", (x, y, z * s + 0.24 * s), (r * s * 0.9, r * s * 0.9, 0.06 * s), NIEVE_M, bisel=0.02)
def regalos(lista):
    for (x, y, sz, m, rz) in lista:
        bloque("reg", (x, y, sz / 2), (sz,) * 3, m, (0, 0, rz))
        bloque("cinta", (x, y, sz / 2), (sz * 1.02, sz * 0.16, sz * 1.02), BLANCO if m is not DORADO else ROJO, (0, 0, rz), 0)

if ESC == "sala_navidad":
    serie_luces(); arbol_navidad(-2.4, 2.0)
    regalos([(1.9, 1.3, 0.5, AZUL, 0.3), (2.5, 2.1, 0.4, DORADO, -0.2), (-1.2, 2.7, 0.35, P_ROSA, 0.5)])
elif ESC == "cocina":
    mueble = mat("mueble", (0.55, 0.8, 0.75), 0.4); cub = mat("cubierta", (0.95, 0.95, 0.95), 0.3)
    for x in (-2.6, -1.4, 1.4, 2.6):
        bloque("mueble", (x, 3.6, 0.55), (1.15, 1.0, 1.1), mueble); bloque("cub", (x, 3.6, 1.15), (1.2, 1.05, 0.1), cub)
    bloque("refri", (0, 3.7, 1.2), (1.1, 0.9, 2.4), mat("refri", (0.92, 0.92, 0.95), 0.25))
    bloque("refri_m", (0.4, 3.22, 1.5), (0.08, 0.06, 0.6), GRIS, bisel=0.01)
    bloque("olla", (-1.4, 3.5, 1.4), (0.5, 0.5, 0.4), ROJO); bloque("tetera", (2.6, 3.5, 1.35), (0.4, 0.4, 0.3), AZUL)
    for k in range(6):
        bloque(f"azul{k}", (-3 + k * 1.2, 4.45, 2.0), (1.1, 0.05, 0.5), mat(f"az{k}", [(0.7, 0.9, 1), (1, 1, 1)][k % 2], 0.3), bisel=0.01)
elif ESC == "nieve":
    for (x, y, s) in [(-2.6, 2.4, 1.2), (2.7, 2.8, 1.4), (-1.2, 4.5, 1.0), (1.3, 5.0, 1.1), (3.6, 1.0, 0.9), (-3.8, 1.0, 1.0)]:
        pino(x, y, s)
    for k, (z, r) in enumerate([(0.35, 0.7), (0.95, 0.5), (1.38, 0.38)]):
        bloque(f"muneco{k}", (2.2, 0.8, z), (r, r, r), NIEVE_M, bisel=0.06)
    bloque("zanahoria", (2.2, 0.55, 1.38), (0.08, 0.3, 0.08), mat("zan", (1, 0.45, 0.05)), (0.0, 0, 0))
    for s in (-1, 1): bloque(f"m_ojo{s}", (2.2 + s * 0.09, 0.6, 1.46), (0.06, 0.04, 0.06), P_NEGRO, bisel=0.01)
    GUION["nieve"] = True
elif ESC == "posada":
    picado = [(1, 0.2, 0.5), (1, 0.8, 0.1), (0.2, 0.6, 1), (0.3, 0.85, 0.4), (0.8, 0.3, 1), (1, 0.45, 0.1)]
    for fila, z in enumerate([3.4, 2.7]):
        for k in range(10):
            bloque(f"picado{fila}{k}", (-3.6 + k * 0.8 + fila * 0.4, 4.3 - fila * 1.5, z), (0.55, 0.02, 0.5),
                   mat(f"pic{fila}{k}", picado[(k + fila) % 6], 0.6, emit=0.3), bisel=0)
    for x in (-2.8, 2.8):
        bloque("farol", (x, 3.0, 2.2), (0.4, 0.4, 0.55), mat("farol", (1, 0.6, 0.2), 0.3, emit=4))
    regalos([(2.3, 2.0, 0.45, ROJO, 0.4), (-2.4, 2.2, 0.4, DORADO, -0.3)])
    serie_luces(3.9)
elif ESC == "recamara":
    bloque("cama", (-2.2, 2.6, 0.35), (2.0, 2.4, 0.7), mat("cama", (0.55, 0.45, 0.9), 0.5))
    bloque("almohada", (-2.2, 3.5, 0.85), (1.4, 0.5, 0.3), BLANCO)
    bloque("ventana", (1.8, 4.45, 2.2), (1.6, 0.05, 1.3), mat("noche", (0.1, 0.12, 0.35), 0.3, emit=0.6), bisel=0.01)
    bloque("luna", (2.1, 4.4, 2.5), (0.3, 0.05, 0.3), AMARILLO, bisel=0.01)
    bloque("lampara", (0.6, 3.8, 0.6), (0.3, 0.3, 1.2), BLANCO); bloque("pantalla", (0.6, 3.8, 1.35), (0.6, 0.6, 0.4), mat("pant", (1, 0.85, 0.5), 0.4, emit=3))
elif ESC == "parque":
    for (x, y, s) in [(-2.6, 2.6, 1.0), (2.8, 3.0, 1.2), (-3.6, 0.8, 0.8), (3.6, 1.0, 0.9)]:
        bloque("tronco", (x, y, 0.7 * s), (0.35 * s, 0.35 * s, 1.4 * s), CAFE)
        bloque("copa", (x, y, 1.9 * s), (1.5 * s, 1.5 * s, 1.2 * s), mat("copa", (0.2, 0.65, 0.25), 0.6), bisel=0.06)
    bloque("banca", (1.2, 2.4, 0.45), (1.8, 0.5, 0.1), CAFE)
    for k in range(8):
        bloque(f"flor{k}", (rng.uniform(-3.5, 3.5), rng.uniform(0.5, 3), 0.1), (0.12, 0.12, 0.12), CONF[k % 6], bisel=0.01)
if GUION.get("nieve"): pass   # se crea abajo

def area(loc, rot, e, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot); l = bpy.context.object
    l.data.energy = e * CFG["luz"]; l.data.size = size; l.data.color = color
area((-3, -4.5, 5), (0.8, 0, -0.6), 900, 4, (1, 0.95, 0.88)); area((4, -3, 3), (1.1, 0, 1.0), 300, 3, (1, 0.85, 0.95))
area((0, 3, 4), (-0.9, 0, 0), 400, 2.5, (1, 0.88, 0.75))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (*CFG["mundo"], 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.9

# ============================== cámara (sigue a Shitxuia) ==============================
camrig = vacio("camrig"); cl = camrig.constraints.new("COPY_LOCATION"); cl.target = raiz; cl.use_z = False
mira = vacio("mira", (0, 0, 1.1)); par(mira, camrig)
bpy.ops.object.camera_add(location=(0.9, -4.4, 1.7)); cam = bpy.context.object; sc.camera = cam; par(cam, camrig)
cam.data.lens = 36; tc = cam.constraints.new("TRACK_TO"); tc.target = mira; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"

# ============================== efectos ==============================
prefs.keyframe_new_interpolation_type = "LINEAR"
def confeti(origen, f0, n=90, vel=5.0):
    for i in range(n):
        o = bloque(f"conf{f0}_{i}", (0, 0, -5), (0.11, 0.065, 0.006), CONF[i % len(CONF)], bisel=0)
        a = rng.uniform(0, 2 * math.pi); up = rng.uniform(0.5, 1.0)
        v = Vector((math.cos(a) * rng.uniform(0.4, 1) * vel * 0.6, math.sin(a) * rng.uniform(0.4, 1) * vel * 0.6 - 0.4, up * vel))
        p = Vector(origen) + Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 0))
        spin = Vector((rng.uniform(-12, 12), rng.uniform(-12, 12), rng.uniform(-6, 6))); rot = Vector((0, 0, 0))
        key(o, "scale", f0 - 1, (0, 0, 0)); key(o, "scale", f0, (0.11, 0.065, 0.006)); key(o, "location", f0 - 1, p)
        f = f0; dt = 1 / FPS
        while f <= NF:
            key(o, "location", f, p); key(o, "rotation_euler", f, rot)
            for _ in range(3):
                v.z = max(v.z - 9.0 * dt, -0.9); v.x *= 0.97; v.y *= 0.97; p = p + v * dt; rot = rot + spin * dt
                if p.z < 0.06: p.z = 0.06; v = Vector((0, 0, 0)); spin = Vector((0, 0, 0))
            f += 3
def aparece(obj, f0, f1):
    key(obj, "scale", max(0, f0 - 1), (0, 0, 0)); key(obj, "scale", f0, (1, 1, 1))
    key(obj, "scale", f1, (1, 1, 1)); key(obj, "scale", f1 + 1, (0, 0, 0))
def flotante(obj, f0, f1, desde, hasta, escala=1.0):
    key(obj, "scale", f0 - 1, (0, 0, 0)); key(obj, "scale", f0 + 4, (escala,) * 3)
    key(obj, "scale", f1 - 4, (escala,) * 3); key(obj, "scale", f1, (0, 0, 0))
    key(obj, "location", f0, desde); key(obj, "location", f1, hasta)

# ============================== animación por escenas ==============================
escenas = GUION["escenas"]
DUR_DEF = dict(sale_regalo=2.2, cae_del_cielo=1.6, entra_caminando=2.0, curioso=2.0, baila=3.0, brinca_feliz=2.0, gira=1.4,
               sorprendido=1.6, enojado=2.0, triste=2.2, duerme=2.4, come=2.4, tiembla_frio=2.0, saluda=1.8,
               enamorado=2.0, pinata=2.4, guino=1.6, pose=1.2)
EXPR_DEF = dict(sorprendido="sorprendido", enojado="enojado", triste="triste", duerme="dormido", brinca_feliz="feliz",
                enamorado="feliz", baila="feliz")
inicios = []; f = 1
for e in escenas:
    if e["accion"] not in DUR_DEF: raise SystemExit("acción desconocida: " + e["accion"])
    n = max(18, round(float(e.get("dur", DUR_DEF[e["accion"]])) * FPS)); inicios.append((f, n)); f += n
NF = f - 1; sc.frame_start, sc.frame_end = 1, NF
prefs.keyframe_new_interpolation_type = "BEZIER"

pos = Vector(L); yaw = 0.0
def expresion(fr, ex):
    ojo = {"normal": (1, 1, 1), "feliz": (1.05, 1, 0.3), "sorprendido": (1.3, 1, 1.35), "enojado": (1, 1, 0.75),
           "triste": (1, 1, 0.85), "dormido": (1, 1, 0.08)}.get(ex, (1, 1, 1))
    for o in ojos: key(o, "scale", fr, ojo)
    vis = ex in ("enojado", "triste")
    for i, c in enumerate(cejas):
        s = -1 if i == 0 else 1
        key(c, "scale", fr, (1, 1, 1) if vis else (0, 0, 0))
        key(c, "rotation_euler", fr, (0, s * (0.35 if ex == "enojado" else -0.35), 0) if vis else (0, 0, 0))
def base(fr, ex="normal", z=0.0):
    key(raiz, "location", fr, (pos.x, pos.y, z)); key(raiz, "rotation_euler", fr, (0, 0, yaw))
    key(cuerpo, "scale", fr, (1, 1, 1)); key(cab, "rotation_euler", fr, (0, 0, 0))
    for p in patas_del + patas_tras: key(p, "rotation_euler", fr, (0, 0, 0))
    for o in orejas: key(o, "rotation_euler", fr, (0, 0, 0))
    key(lengua, "scale", fr, (0.08, 0.04, 0.08)); expresion(fr, ex)
def aplasta(fr, fuerza=0.82):
    for d, sz in [(0, 1.0), (3, fuerza), (8, 1.06), (13, 1.0)]:
        xy = 1 + (1 - sz) * 0.5 if sz < 1 else 1.0
        key(cuerpo, "scale", fr + d, (xy, xy, sz))
CAM = []      # (frame, offset de cámara)
SFX = []      # (segundo, tipo)
def S(fr, tipo): SFX.append(((fr - 1) / FPS, tipo))

for i, (e, (f0, n)) in enumerate(zip(escenas, inicios)):
    a = e["accion"]; f1 = f0 + n; ex = e.get("expresion", EXPR_DEF.get(a, "normal"))
    lado = 1 if i % 2 == 0 else -1
    CAM.append((f0, (0.9 * lado, -4.4, 1.7)))
    if a == "sale_regalo":
        caja = vacio("caja", (pos.x, pos.y + 1.9, 0)); B, HB = 1.9, 1.15
        for nm, lc, es in [("fr", (0, -B / 2, HB / 2), (B, 0.08, HB)), ("at", (0, B / 2, HB / 2), (B, 0.08, HB)),
                           ("iz", (-B / 2, 0, HB / 2), (0.08, B, HB)), ("de", (B / 2, 0, HB / 2), (0.08, B, HB))]:
            bloque("caja_" + nm, Vector(lc) + caja.location, es, ROJO, padre=caja)
        bloque("cinta_v", Vector((0, -B / 2 - 0.045, HB / 2)) + caja.location, (0.28, 0.02, HB), DORADO, bisel=0, padre=caja)
        tapa = vacio("tapa", caja.location + Vector((0, 0, HB + 0.06)))
        bloque("tapa_c", tapa.location, (B + 0.14, B + 0.14, 0.14), ROJO, padre=tapa)
        bloque("tapa_cx", tapa.location + Vector((0, 0, 0.01)), (0.3, B + 0.16, 0.15), DORADO, bisel=0, padre=tapa)
        for s in (-1, 1): bloque(f"mono{s}", tapa.location + Vector((s * 0.22, 0, 0.2)), (0.3, 0.12, 0.2), DORADO, rot=(0, s * 0.4, 0), padre=tapa)
        fp = f0 + int(n * 0.25)
        for k in range(f0, fp, 2):
            key(caja, "rotation_euler", k, 0.06 * (1 if (k // 2) % 2 else -1), 2); key(tapa, "rotation_euler", k, 0.08 * (1 if (k // 2) % 2 else -1), 2)
        key(caja, "rotation_euler", fp, 0.0, 2)
        key(tapa, "location", fp, tapa.location.copy()); key(tapa, "location", fp + 22, tapa.location + Vector((4.5, 2.0, 8.0)))
        key(tapa, "rotation_euler", fp, (0, 0, 0)); key(tapa, "rotation_euler", fp + 22, (2.4, 1.2, 1.5))
        base(f0, ex, -1.4); key(raiz, "location", f0, (pos.x, pos.y + 1.9, -1.4)); key(raiz, "location", fp, (pos.x, pos.y + 1.9, -1.4))
        key(raiz, "location", fp + 12, (pos.x, pos.y + 1.1, 1.6)); key(raiz, "location", fp + 24, (pos.x, pos.y, 0))
        key(raiz, "rotation_euler", fp + 12, (-0.25, 0, yaw)); key(raiz, "rotation_euler", fp + 24, (0, 0, yaw))
        aplasta(fp + 23); confeti(caja.location + Vector((0, 0, HB)), fp + 1)
        S(f0 + 2, "pop"); S(f0 + 6, "pop"); S(fp, "whoosh"); S(fp, "boing"); S(fp + 1, "sparkle"); S(fp + 24, "boing")
        base(f1, ex)
    elif a == "cae_del_cielo":
        base(f0, ex, 4.0); key(raiz, "location", f0 + 14, (pos.x, pos.y, 0)); aplasta(f0 + 13); S(f0, "whoosh"); S(f0 + 14, "boing")
        base(f1, ex)
    elif a == "entra_caminando":
        ini = Vector((pos.x - 3.4, pos.y, 0)); key(raiz, "location", f0, ini); key(raiz, "rotation_euler", f0, (0, 0, yaw - 1.2))
        base(f1, ex); key(raiz, "rotation_euler", f1 - 8, (0, 0, yaw - 0.6))
        for k in range(f0, f1 - 4, 6):
            s = 1 if (k // 6) % 2 else -1
            for j, p in enumerate(patas_del): key(p, "rotation_euler", k, (0.5 * s * (1 if j else -1), 0, 0))
            for j, p in enumerate(patas_tras): key(p, "rotation_euler", k, (-0.5 * s * (1 if j else -1), 0, 0))
            key(cuerpo, "scale", k, (1, 1, 1.0 if s > 0 else 0.96))
        for k in range(f0, f1, 8): S(k, "pop")
    elif a == "curioso":
        base(f0, ex); signo = texto3d("?", Vector((pos.x + 0.75, pos.y - 0.4, 2.15)), AMARILLO, 0.55)
        flotante(signo, f0 + 6, f1, signo.location.copy(), signo.location + Vector((0, 0, 0.3)))
        q = n // 4
        for k, ry in [(f0 + q, 0.32), (f0 + 2 * q, 0.32), (f0 + 3 * q, -0.32), (f1 - 3, -0.1)]: key(cab, "rotation_euler", k, ry, 1)
        for o_i, o in enumerate(orejas): key(o, "rotation_euler", f0 + q, (0, (0.25 if o_i else -0.25), 0))
        S(f0 + 6, "silbido"); base(f1, ex)
    elif a == "baila":
        base(f0, ex); nb = n // 12
        for b in range(nb):
            k = f0 + b * 12; s = 1 if b % 2 else -1
            key(raiz, "location", k, (pos.x, pos.y, 0)); key(raiz, "location", k + 6, (pos.x, pos.y, 0.22))
            key(raiz, "rotation_euler", k, (0, s * 0.14, yaw + s * 0.2))
            key(cab, "rotation_euler", k, (0, -s * 0.18, 0)); key(cab, "rotation_euler", k + 6, (0.12, 0, 0))
            up, dn = patas_del if b % 2 else patas_del[::-1]
            key(up, "rotation_euler", k, (0, 0, 0)); key(up, "rotation_euler", k + 5, (-1.2, 0, 0)); key(up, "rotation_euler", k + 11, (0, 0, 0))
            key(lengua, "scale", k + 6, (0.08, 0.04, 0.14)); S(k, "pop")
        base(f1, ex)
    elif a == "brinca_feliz":
        base(f0, ex); nb = max(2, n // 14)
        for b in range(nb):
            k = f0 + b * (n // nb); h = n // nb
            key(raiz, "location", k, (pos.x, pos.y, 0)); key(raiz, "location", k + h // 2, (pos.x, pos.y, 0.6))
            key(raiz, "location", k + h - 1, (pos.x, pos.y, 0)); aplasta(k + h - 2, 0.88); S(k, "boing")
            for p in patas_del: key(p, "rotation_euler", k + h // 2, (-0.7, 0, 0))
        base(f1, ex)
    elif a == "gira":
        base(f0, ex); key(raiz, "location", f0 + n // 2, (pos.x, pos.y, 1.0)); key(raiz, "location", f1 - 2, (pos.x, pos.y, 0))
        yaw += 2 * math.pi; key(raiz, "rotation_euler", f1 - 2, (0, 0, yaw)); aplasta(f1 - 3, 0.85)
        confeti(pos + Vector((0, 0, 1.6)), f0 + n // 2, 80, 4.5); S(f0, "whoosh"); S(f0 + n // 2, "sparkle"); S(f1 - 2, "boing")
        base(f1, ex)
    elif a == "sorprendido":
        base(f0, "normal"); expresion(f0 + 3, ex)
        key(raiz, "location", f0 + 5, (pos.x, pos.y + 0.35, 0.45)); key(raiz, "location", f0 + 12, (pos.x, pos.y + 0.35, 0))
        pos = pos + Vector((0, 0.35, 0))
        for o_i, o in enumerate(orejas): key(o, "rotation_euler", f0 + 5, (0, (0.7 if o_i else -0.7), 0))
        for p in patas_del: key(p, "rotation_euler", f0 + 5, (-0.9, 0, 0))
        CAM.append((f0 + 4, (0.4 * lado, -3.3, 1.55)))
        signo = texto3d("!", Vector((pos.x + 0.8, pos.y - 0.4, 2.1)), AMARILLO, 0.6)
        flotante(signo, f0 + 4, f1, signo.location.copy(), signo.location + Vector((0, 0, 0.2)))
        S(f0 + 3, "silbido"); S(f0 + 5, "pop"); base(f1, ex)
    elif a == "enojado":
        base(f0, ex)
        for k in range(f0, f1 - 4, 4):
            s = 1 if (k // 4) % 2 else -1; key(cab, "rotation_euler", k, (0, 0, s * 0.15))
        for b, k in enumerate(range(f0 + 4, f1 - 6, 10)):
            p = patas_del[b % 2]; key(p, "rotation_euler", k, (0, 0, 0)); key(p, "rotation_euler", k + 4, (-0.8, 0, 0)); key(p, "rotation_euler", k + 8, (0, 0, 0))
        for j in range(6):
            v = bloque(f"vapor{f0}_{j}", (0, 0, 0), (0.12, 0.12, 0.12), BLANCO, bisel=0.02)
            s = -1 if j % 2 else 1; st = f0 + j * (n // 7)
            flotante(v, st, min(f1, st + 14), pos + Vector((s * 0.4, -0.3, 2.0)), pos + Vector((s * 0.75, -0.3, 2.7)), 1.0)
        S(f0 + 4, "grr"); base(f1, ex)
    elif a == "triste":
        base(f0, ex); key(cab, "rotation_euler", f0 + 10, (0.3, 0, 0)); key(cab, "rotation_euler", f1 - 4, (0.3, 0.1, 0))
        for o_i, o in enumerate(orejas): key(o, "rotation_euler", f0 + 10, (0, (-0.25 if o_i else 0.25), 0))
        key(colap, "rotation_euler", f0 + 10, (0.6, 0, 0)); key(colap, "rotation_euler", f1, (0, 0, 0))
        lag = bloque(f"lagrima{f0}", (0, 0, 0), (0.06, 0.03, 0.1), CIELO_AZ, bisel=0.01)
        flotante(lag, f0 + 12, f1 - 2, pos + Vector((0.24, -0.82, 1.72)), pos + Vector((0.24, -0.9, 1.1)), 1.0)
        CAM.append((f0 + 6, (0.3 * lado, -3.5, 1.6))); S(f0 + 8, "ronquido"); base(f1, ex)
    elif a == "duerme":
        base(f0, ex); key(cuerpo, "scale", f0 + 10, (1.04, 1.04, 0.86)); key(cab, "rotation_euler", f0 + 10, (0.25, 0, 0.2))
        for p in patas_del: key(p, "rotation_euler", f0 + 10, (-1.3, 0, 0))
        for k in range(f0 + 10, f1, 24):
            key(cuerpo, "scale", k, (1.04, 1.04, 0.86)); key(cuerpo, "scale", k + 12, (1.06, 1.06, 0.9))
        for j, ch in enumerate("zZz"):
            z = texto3d(ch, pos + Vector((0.7, -0.4, 1.9)), AZUL, 0.3 + 0.1 * j); st = f0 + 8 + j * (n // 4)
            flotante(z, st, min(f1, st + 24), pos + Vector((0.6, -0.4, 1.9)), pos + Vector((1.0, -0.4, 2.8)))
        S(f0 + 10, "ronquido"); S(f0 + 10 + n // 2, "ronquido"); base(f1, ex)
    elif a == "come":
        obj = e.get("objeto", "croquetas")
        plato = vacio(f"plato{f0}", pos + Vector((0, -0.85, 0)))
        bloque("plato_b", plato.location + Vector((0, 0, 0.06)), (0.7, 0.55, 0.12), mat("plato", (0.3, 0.6, 1.0)), padre=plato)
        comida = {"tamal": ((0.45, 0.3, 0.18), mat("hoja", (0.85, 0.75, 0.35)), mat("masa", (1, 0.85, 0.5))),
                  "pastel": ((0.4, 0.35, 0.3), mat("pan2", (0.95, 0.6, 0.75)), BLANCO),
                  "pan": ((0.42, 0.3, 0.2), mat("concha", (0.95, 0.75, 0.45)), mat("azucar", (1, 0.9, 0.95))),
                  "pizza": ((0.5, 0.4, 0.06), mat("pizza", (1, 0.7, 0.2)), ROJO)}.get(obj)
        if comida:
            bloque("comida", plato.location + Vector((0, 0, 0.22)), comida[0], comida[1], padre=plato)
            bloque("comida_top", plato.location + Vector((0, 0, 0.22 + comida[0][2] / 2)), (comida[0][0] * 0.7, comida[0][1] * 0.7, 0.04), comida[2], bisel=0.01, padre=plato)
        else:
            for j in range(9):
                bloque(f"croq{j}", plato.location + Vector(((j % 3 - 1) * 0.15, (j // 3 - 1) * 0.11, 0.17)), (0.1, 0.1, 0.07), CAFE, bisel=0.015, padre=plato)
        aparece(plato, f0, f1); base(f0, ex)
        for k in range(f0 + 6, f1 - 8, 10):
            key(cab, "rotation_euler", k, (0, 0, 0)); key(cab, "rotation_euler", k + 5, (0.55, 0, 0)); key(cab, "rotation_euler", k + 9, (0.1, 0, 0)); S(k + 5, "pop")
        key(colap, "rotation_euler", f0, (0, 0, 0))
        base(f1, "feliz")
    elif a == "tiembla_frio":
        base(f0, ex)
        for k in range(f0, f1 - 2, 2):
            key(raiz, "location", k, (pos.x + (0.04 if (k // 2) % 2 else -0.04), pos.y, 0))
        key(cuerpo, "scale", f0 + 6, (0.95, 0.95, 0.92)); key(cuerpo, "scale", f1 - 3, (0.95, 0.95, 0.92))
        t = texto3d("Brrr", pos + Vector((0, -0.4, 2.6)), AZUL, 0.35); flotante(t, f0 + 4, f1, t.location.copy(), t.location + Vector((0, 0, 0.15)))
        S(f0 + 2, "grr"); base(f1, ex)
    elif a == "saluda":
        base(f0, ex); p = patas_del[1]; key(p, "rotation_euler", f0 + 6, (-1.5, 0, 0))
        for k in range(f0 + 6, f1 - 6, 6):
            key(p, "rotation_euler", k, (-1.5, 0.35 if (k // 6) % 2 else -0.35, 0))
        key(cab, "rotation_euler", f0 + 8, (0, 0.2, 0)); S(f0 + 6, "ding"); base(f1, ex)
    elif a == "enamorado":
        base(f0, ex); key(cab, "rotation_euler", f0 + 8, (0, 0.2, 0))
        for k in range(f0, f1, 12): key(colap, "rotation_euler", k, (0, 0.6 if (k // 12) % 2 else -0.6, 0))
        for j in range(5):
            c = pixel_corazon(f"cor{f0}_{j}", (0, 0, 0), 0.06, mat(f"corm{j}", (1, 0.15, 0.35), 0.3, emit=1.0))
            st = f0 + j * (n // 6); s = (j % 3 - 1)
            flotante(c, st, min(f1, st + 20), pos + Vector((s * 0.7, -0.5, 1.8)), pos + Vector((s * 0.9, -0.5, 2.9)))
        S(f0 + 4, "corazon"); S(f0 + n // 2, "corazon"); base(f1, ex)
    elif a == "pinata":
        pin = vacio(f"pinata{f0}", pos + Vector((0, -0.25, 2.75)))
        bloque("pin_c", pin.location, (0.5, 0.5, 0.5), mat("pin", (1, 0.4, 0.7), 0.4), padre=pin)
        for j, d in enumerate([(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 1, 0), (0, -1, 0), (0, 0, -1)]):
            bloque(f"pico{j}", pin.location + Vector(d) * 0.42, (0.22, 0.22, 0.22), CONF[j], padre=pin)
        golpe = f0 + int(n * 0.45)
        base(f0, ex); key(raiz, "location", golpe - 8, (pos.x, pos.y, 0)); key(raiz, "location", golpe, (pos.x, pos.y, 0.75))
        key(raiz, "location", golpe + 8, (pos.x, pos.y, 0)); aplasta(golpe + 7)
        for p in patas_del: key(p, "rotation_euler", golpe, (-1.4, 0, 0))
        key(pin, "scale", f0 - 1, (0, 0, 0)); key(pin, "scale", f0, (1, 1, 1))
        for k in range(f0, golpe - 2, 6): key(pin, "rotation_euler", k, (0, 0.15 if (k // 6) % 2 else -0.15, 0))
        key(pin, "scale", golpe, (1, 1, 1)); key(pin, "scale", golpe + 2, (0, 0, 0))
        confeti(pin.location, golpe + 1, 110, 4.0); S(golpe - 6, "whoosh"); S(golpe, "pop"); S(golpe + 1, "sparkle")
        CAM.append((f0, (0.6 * lado, -4.8, 1.9))); base(f1, "feliz")
    elif a == "guino":
        base(f0, ex); CAM.append((f0 + 4, (-0.2, -3.0, 1.55)))
        key(cab, "rotation_euler", f0 + 8, (0, 0.22, -0.1)); o = ojos[1]
        key(o, "scale", f0 + 10, (1, 1, 1)); key(o, "scale", f0 + 12, (1, 1, 0.08)); key(o, "scale", f1 - 2, (1, 1, 0.08))
        key(lengua, "scale", f0 + 12, (0.08, 0.04, 0.14)); S(f0 + 11, "corazon"); base(f1, ex); key(o, "scale", f1, (1, 1, 0.08))
        key(cab, "rotation_euler", f1, (0, 0.22, -0.1))
    elif a == "pose":
        base(f0, ex); key(cab, "rotation_euler", f0 + 6, (0, 0.18, 0)); key(raiz, "location", f0 + 6, (pos.x, pos.y, 0.15))
        S(f0 + 3, "sparkle"); base(f1, ex)
    if e.get("confeti") and a not in ("gira", "pinata", "sale_regalo"):
        confeti(pos + Vector((0, 0, 2.0)), f0 + 2, 70, 4.0)

# cola siempre moviéndose (salvo triste) y focos al ritmo
prefs.keyframe_new_interpolation_type = "LINEAR"
for k in range(1, NF + 1, 3):
    key(colap, "rotation_euler", k, 0.5 * (1 if (k // 3) % 2 else -1), 1)
for kk, m in enumerate(focos):
    sock = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for k in range(1, NF + 1, 6):
        sock.default_value = 7.0 if ((k // 6) + kk) % 2 == 0 else 1.0; sock.keyframe_insert("default_value", frame=k)
if GUION.get("nieve"):
    for i in range(90):
        o = bloque(f"nieve{i}", (0, 0, 0), (0.07,) * 3, NIEVE_M, bisel=0)
        x = rng.uniform(-3.5, 3.5); y = rng.uniform(-4.2, 3.5); z = rng.uniform(0, 5.5); sp = rng.uniform(0.5, 0.9); ph = rng.uniform(0, 6)
        for k in range(1, NF + 1, 4):
            nz = (z - sp * (k - 1) / FPS) % 5.5; prev = (z - sp * max(0, k - 5) / FPS) % 5.5
            if k > 1 and nz > prev: key(o, "location", k - 0.01, (x + 0.15 * math.sin(ph + (k - 1) / 20), y, 0.0))
            key(o, "location", k, (x + 0.15 * math.sin(ph + k / 20), y, nz))
prefs.keyframe_new_interpolation_type = "BEZIER"
# cámara
CAM.sort()
for fr, off in CAM: key(cam, "location", fr, off)
key(cam, "location", NF, CAM[-1][1] if escenas[-1]["accion"] == "guino" else (0.3, -3.8, 1.6))

# ============================== render de cuadros ==============================
r = sc.render; r.engine = "CYCLES"
sc.cycles.device = "CPU"; sc.cycles.samples = MUESTRAS; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 0; sc.cycles.transparent_max_bounces = 2
r.resolution_x, r.resolution_y, r.resolution_percentage = 540, 960, 100
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Punchy"; sc.view_settings.exposure = -0.1
r.image_settings.file_format = "JPEG"; r.image_settings.quality = 92

f0p, n0p = inicios[0]
PORTADA = f0p + int(n0p * (0.62 if escenas[0]["accion"] == "sale_regalo" else 0.6))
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
W, H = 1080, 1920; ROSA_T = (150, 40, 90)
GANCHO = GUION.get("gancho", ""); CIERRE = GUION.get("cierre", "")
DUR = NF / FPS
BADGE_COL = [(235, 60, 120), (120, 80, 220), (255, 140, 0), (40, 170, 110), (210, 40, 50)]

def capas(img, t):
    for i, (e, (f0, n)) in enumerate(zip(escenas, inicios)):
        a0 = (f0 - 1) / FPS; a1 = (f0 - 1 + n) / FPS
        if not (a0 <= t < a1): continue
        txt = e.get("texto") or (GANCHO if i == 0 else "")
        if txt and not (CIERRE and t >= DUR - 1.6):
            al = min(1, (t - a0) / 0.2, (a1 - t) / 0.2) if i else min(1, (a1 - t) / 0.2)
            S2.card(img, 1420, [txt], alpha=max(0, al), ink=ROSA_T)
        if e.get("badge"): S2.badge(img, e["badge"], t - a0 - 0.1, BADGE_COL[i % len(BADGE_COL)], y=150)
    if CIERRE and t >= DUR - 1.6:
        tt = t - (DUR - 1.6); al = min(1, tt / 0.25); sl = int(40 * (1 - S2.ease_out(tt / 0.35)))
        S2.card(img, 1420, [CIERRE], alpha=al, slide=sl, ink=ROSA_T)

def cargar(fr): return Image.open(f"{tmp}/f{fr:04d}.jpg").convert("RGBA").resize((W, H), Image.LANCZOS)
portada = cargar(PORTADA)
if GANCHO: S2.card(portada, 1420, [GANCHO], ink=ROSA_T)
if VISTA:
    portada.convert("RGB").save(os.path.join(VISTA, "portada.jpg"), quality=92)
    for f0, n in inicios:
        fr = f0 + int(n * 0.6); im = cargar(fr); capas(im, (fr - 1) / FPS); im.convert("RGB").save(f"{VISTA}/escena_{fr:04d}.jpg", quality=90)
    print("vista lista en", VISTA, "| duración", round(DUR, 1), "s |", NF, "cuadros"); sys.exit(0)

portada.convert("RGB").save(os.path.splitext(SALIDA)[0] + ".jpg", quality=92)
semilla = int(GUION.get("semilla", 1))
S2.make_music(SALIDA + ".m.wav", DUR, semilla=semilla, tempo=120)
mus = S2._read_wav(SALIDA + ".m.wav"); n_a = int((DUR + 0.3) * S2.SR); mix = np.zeros(n_a); m_ = mus[:n_a]; mix[:len(m_)] += m_ * 0.5
for i, (t, k) in enumerate(SFX):
    s_ = S2.sfx(k, i) * 1.4; st = int(t * S2.SR)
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
    if i == 0: img = portada.copy()       # primer cuadro = portada (se ve en todas las redes)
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
