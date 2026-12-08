#!/usr/bin/env python3
"""Shitxuia: convierte un guion JSON en un video vertical animado (1080x1920, 30 fps) con música original.

Uso:  python3 render/shitxuia.py guion.json salida.mp4 [--voz narracion.mp3]
      Además del video escribe salida.jpg: la portada (primer cuadro), para usarla como miniatura.
      El primer cuadro ya muestra la escena 1 completa (sin fundido a blanco), así la portada se ve en todas las redes.
      Efectos de sonido automáticos según la escena y la expresión (whoosh, pop, ding, boing, gruñido, ronquido...).
      Para quitarlos: "efectos": false en el guion. --voz mezcla una narración y baja la música mientras habla.

Formato del guion (ver render/ejemplo.json):
{
  "paleta": "rosa" | "naranja" | "morado" | "menta" | "amarillo" | "rojo" | "azul" | "noche",
  "musica": {"semilla": 7, "tempo": 118},
  "escenas": [
    {"tipo": "titulo",   "lineas": ["3 DATOS", "CURIOSOS"], "subtitulo": "de los Shih Tzu", "disfraz": "ninguno", "expresion": "feliz", "duracion": 3},
    {"tipo": "tarjeta",  "etiqueta": "DATO #1", "lineas": ["Texto del dato"], "disfraz": "melena", "duracion": 4},
    {"tipo": "opciones", "pregunta": ["¿Cuál prefieres?"], "opciones": ["A) Tamal", "B) Pozole", "C) Buñuelo"], "duracion": 5},
    {"tipo": "pov",      "lineas": ["POV: suena la alarma"], "expresion": "dormido", "disfraz": "bufanda", "duracion": 4},
    {"tipo": "cierre",   "lineas": ["Sigue a", "@shitxuia"], "subtitulo": "para más aventuras", "duracion": 3}
  ]
}
Disfraces: ninguno, melena, corona, pelo_largo, gorro_santa, gorro_chef, lentes, bufanda, audifonos, sombrero.
Expresiones: feliz, sorprendido, dormido, enojado, enamorado.
Duración total recomendada: 10 a 18 s. Cada escena: 2 a 6 s.
"""
import json, math, os, random, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
def _font_path(name):
    p = os.path.join(FONT_DIR, name)
    if os.path.exists(p): return p
    return "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FB = _font_path("Poppins-Bold.ttf"); FM = _font_path("Poppins-Medium.ttf")
_FC = {}
def font(p, s):
    k = (p, s)
    if k not in _FC: _FC[k] = ImageFont.truetype(p, s)
    return _FC[k]

PALETAS = {
    "rosa":     ((255, 214, 232), (255, 240, 200), (235, 70, 130), (255, 150, 190)),
    "naranja":  ((255, 236, 200), (255, 205, 150), (235, 125, 30), (245, 150, 70)),
    "morado":   ((235, 220, 255), (210, 225, 255), (140, 80, 215), (170, 120, 230)),
    "menta":    ((210, 250, 240), (200, 235, 255), (30, 160, 150), (80, 200, 185)),
    "amarillo": ((255, 240, 170), (255, 205, 120), (215, 120, 0), (255, 200, 80)),
    "rojo":     ((255, 215, 210), (255, 240, 225), (205, 40, 50), (240, 110, 110)),
    "azul":     ((205, 230, 255), (230, 245, 255), (30, 100, 200), (110, 160, 235)),
    "noche":    ((40, 40, 90), (90, 60, 130), (255, 200, 60), (150, 140, 220)),
}

def ease_out(t): t = max(0, min(1, t)); return 1 - (1 - t) ** 3
def ease_back(t):
    t = max(0, min(1, t)); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

# ---------------- perrito (personaje original), dibujado a 2x ----------------
def make_dog(blink=False, disfraz="ninguno", expresion="feliz"):
    S = 2; w, h = 760 * S, 860 * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cx, cy = w // 2, int(h * 0.53)
    cream = (250, 236, 210); tan = (196, 146, 92); dark = (120, 82, 50)
    ink = (40, 25, 20)
    if disfraz == "melena":
        for i in range(18):
            a = i / 18 * 2 * math.pi
            x = cx + math.cos(a) * 300 * S; y = cy + math.sin(a) * 300 * S
            d.ellipse([x - 95 * S, y - 95 * S, x + 95 * S, y + 95 * S], fill=(232, 160, 60))
    earlen = 470 if disfraz == "pelo_largo" else 300
    for sx in (-1, 1):
        ex = cx + sx * 230 * S
        d.rounded_rectangle([ex - 85 * S, cy - 120 * S, ex + 85 * S, cy + earlen * S], radius=85 * S, fill=tan)
        d.rounded_rectangle([ex - 55 * S, cy - 60 * S, ex + 55 * S, cy + (earlen - 40) * S], radius=55 * S, fill=dark)
    d.ellipse([cx - 250 * S, cy - 250 * S, cx + 250 * S, cy + 230 * S], fill=cream)
    for sx in (-1, 1):
        ex = cx + sx * 105 * S
        d.ellipse([ex - 85 * S, cy - 110 * S, ex + 85 * S, cy + 40 * S], fill=(232, 196, 150))
    beard = 330 if disfraz == "pelo_largo" else 200
    d.ellipse([cx - 175 * S, cy + 30 * S, cx + 175 * S, cy + beard * S + 40 * S], fill=(255, 248, 236))
    if disfraz == "bufanda":
        sc = (210, 60, 70)
        d.rounded_rectangle([cx - 230 * S, cy + 200 * S, cx + 230 * S, cy + 280 * S], radius=40 * S, fill=sc)
        d.rounded_rectangle([cx + 80 * S, cy + 240 * S, cx + 160 * S, cy + 420 * S], radius=30 * S, fill=sc)
        for k in range(5):
            x = cx - 200 * S + k * 95 * S
            d.rectangle([x, cy + 225 * S, x + 40 * S, cy + 255 * S], fill=(255, 255, 255))
    # copete + moño (se oculta con gorros grandes)
    hat_big = disfraz in ("gorro_santa", "gorro_chef", "sombrero", "corona")
    d.ellipse([cx - 80 * S, cy - 330 * S, cx + 80 * S, cy - 190 * S], fill=cream)
    pink = (255, 120, 170)
    if not hat_big:
        d.polygon([(cx, cy - 300 * S), (cx - 110 * S, cy - 360 * S), (cx - 110 * S, cy - 240 * S)], fill=pink)
        d.polygon([(cx, cy - 300 * S), (cx + 110 * S, cy - 360 * S), (cx + 110 * S, cy - 240 * S)], fill=pink)
        d.ellipse([cx - 32 * S, cy - 332 * S, cx + 32 * S, cy - 268 * S], fill=(235, 80, 140))
    else:
        # moño pequeño al costado para conservar la marca
        bx, by = cx + 190 * S, cy - 170 * S
        d.polygon([(bx, by), (bx - 55 * S, by - 35 * S), (bx - 55 * S, by + 35 * S)], fill=pink)
        d.polygon([(bx, by), (bx + 55 * S, by - 35 * S), (bx + 55 * S, by + 35 * S)], fill=pink)
        d.ellipse([bx - 18 * S, by - 18 * S, bx + 18 * S, by + 18 * S], fill=(235, 80, 140))
    if disfraz == "corona":
        gy = cy - 400 * S; gold = (255, 200, 40)
        d.polygon([(cx - 150 * S, gy + 110 * S), (cx - 150 * S, gy), (cx - 75 * S, gy + 60 * S), (cx, gy - 30 * S),
                   (cx + 75 * S, gy + 60 * S), (cx + 150 * S, gy), (cx + 150 * S, gy + 110 * S)], fill=gold)
        for x in (-150, 0, 150):
            d.ellipse([cx + (x - 22) * S, gy + (-50 if x == 0 else -20) * S, cx + (x + 22) * S, gy + (-6 if x == 0 else 24) * S], fill=(255, 90, 90))
    if disfraz == "gorro_santa":
        red = (215, 40, 50)
        d.polygon([(cx - 220 * S, cy - 190 * S), (cx + 200 * S, cy - 190 * S), (cx + 260 * S, cy - 470 * S)], fill=red)
        d.ellipse([cx + 220 * S, cy - 520 * S, cx + 310 * S, cy - 430 * S], fill="white")
        d.rounded_rectangle([cx - 250 * S, cy - 240 * S, cx + 240 * S, cy - 160 * S], radius=40 * S, fill="white")
    if disfraz == "gorro_chef":
        for x, r in ((-110, 110), (0, 130), (110, 110)):
            d.ellipse([cx + (x - r) * S, cy - 470 * S, cx + (x + r) * S, cy - (470 - 2 * r) * S], fill="white")
        d.rounded_rectangle([cx - 190 * S, cy - 330 * S, cx + 190 * S, cy - 190 * S], radius=20 * S, fill="white")
    if disfraz == "sombrero":
        straw = (225, 185, 95)
        d.ellipse([cx - 330 * S, cy - 260 * S, cx + 330 * S, cy - 150 * S], fill=straw)
        d.rounded_rectangle([cx - 150 * S, cy - 400 * S, cx + 150 * S, cy - 200 * S], radius=60 * S, fill=straw)
        d.rectangle([cx - 150 * S, cy - 260 * S, cx + 150 * S, cy - 220 * S], fill=(200, 60, 60))
    if disfraz == "audifonos":
        d.arc([cx - 280 * S, cy - 330 * S, cx + 280 * S, cy + 150 * S], 190, 350, fill=(50, 50, 60), width=34 * S)
        for sx in (-1, 1):
            x = cx + sx * 255 * S
            d.rounded_rectangle([x - 55 * S, cy - 120 * S, x + 55 * S, cy + 40 * S], radius=40 * S, fill=(60, 60, 75))
            d.rounded_rectangle([x - 35 * S, cy - 95 * S, x + 35 * S, cy + 15 * S], radius=25 * S, fill=(255, 90, 150))
    # ojos según expresión
    for sx in (-1, 1):
        ex, ey = cx + sx * 105 * S, cy - 30 * S
        if blink or expresion == "dormido":
            d.arc([ex - 55 * S, ey - 30 * S, ex + 55 * S, ey + 40 * S], 20, 160, fill=ink, width=14 * S)
        elif expresion == "enamorado":
            r = 50 * S
            d.ellipse([ex - r, ey - r * 0.8, ex, ey + r * 0.2], fill=(235, 60, 110))
            d.ellipse([ex, ey - r * 0.8, ex + r, ey + r * 0.2], fill=(235, 60, 110))
            d.polygon([(ex - r * 0.95, ey - r * 0.1), (ex + r * 0.95, ey - r * 0.1), (ex, ey + r * 0.95)], fill=(235, 60, 110))
        else:
            rr = 72 if expresion == "sorprendido" else 58
            d.ellipse([ex - rr * S, ey - (rr + 4) * S, ex + rr * S, ey + (rr + 4) * S], fill=ink)
            d.ellipse([ex - 28 * S, ey - 42 * S, ex + 4 * S, ey - 10 * S], fill="white")
            d.ellipse([ex + 14 * S, ey + 10 * S, ex + 30 * S, ey + 26 * S], fill="white")
        if expresion == "enojado":
            d.line([ex - sx * 70 * S, ey - 75 * S, ex + sx * 50 * S, ey - 115 * S], fill=ink, width=16 * S)
    if disfraz == "lentes":
        for sx in (-1, 1):
            ex, ey = cx + sx * 105 * S, cy - 30 * S
            d.rounded_rectangle([ex - 85 * S, ey - 60 * S, ex + 85 * S, ey + 60 * S], radius=40 * S, fill=(25, 25, 35))
            d.line([ex - 50 * S, ey - 35 * S, ex - 10 * S, ey - 35 * S], fill=(120, 120, 150), width=10 * S)
        d.line([cx - 25 * S, cy - 50 * S, cx + 25 * S, cy - 50 * S], fill=(25, 25, 35), width=14 * S)
    # nariz y boca
    d.ellipse([cx - 52 * S, cy + 40 * S, cx + 52 * S, cy + 110 * S], fill=(30, 20, 20))
    d.ellipse([cx - 26 * S, cy + 50 * S, cx - 4 * S, cy + 66 * S], fill=(110, 100, 100))
    if expresion == "sorprendido":
        d.ellipse([cx - 32 * S, cy + 125 * S, cx + 32 * S, cy + 205 * S], fill=(90, 30, 40))
    elif expresion == "enojado":
        d.arc([cx - 60 * S, cy + 130 * S, cx + 60 * S, cy + 200 * S], 200, 340, fill=(30, 20, 20), width=8 * S)
    else:
        if expresion != "dormido":
            d.ellipse([cx - 40 * S, cy + 130 * S, cx + 40 * S, cy + 220 * S], fill=(255, 110, 130))
        d.line([cx, cy + 110 * S, cx, cy + 140 * S], fill=(30, 20, 20), width=8 * S)
        d.arc([cx - 80 * S, cy + 90 * S, cx, cy + 150 * S], 20, 170, fill=(30, 20, 20), width=8 * S)
        d.arc([cx, cy + 90 * S, cx + 80 * S, cy + 150 * S], 10, 160, fill=(30, 20, 20), width=8 * S)
    for sx in (-1, 1):
        x = cx + sx * 175 * S
        d.ellipse([x - 40 * S, cy + 50 * S, x + 40 * S, cy + 90 * S], fill=(255, 170, 180))
    return im.resize((w // S, h // S), Image.LANCZOS)

_SPR = {}
def dog(blink, disfraz, expresion):
    k = (blink, disfraz, expresion)
    if k not in _SPR: _SPR[k] = make_dog(blink, disfraz, expresion)
    return _SPR[k]

# ---------------- fondo y elementos ----------------
_GR = {}
def gradient(c1, c2):
    k = (c1, c2)
    if k not in _GR:
        a = np.linspace(0, 1, H)[:, None, None]
        g = (np.array(c1) * (1 - a) + np.array(c2) * a).astype(np.uint8)
        _GR[k] = Image.fromarray(np.repeat(g, W, axis=1), "RGB").convert("RGBA")
    return _GR[k].copy()

def paws(img, t, color):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    for i in range(10):
        x = (i * 211 + 90) % W
        y = (H + 200 - ((t * 120 + i * 260) % (H + 400)))
        r = 34 + (i % 3) * 10; c = tuple(color) + (50,)
        d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=c)
        for dx, dy in [(-1.0, -1.3), (-0.35, -1.75), (0.35, -1.75), (1.0, -1.3)]:
            rr = r * 0.38
            d.ellipse([x + dx * r - rr, y + dy * r - rr, x + dx * r + rr, y + dy * r + rr], fill=c)
    img.alpha_composite(layer)

def zzz(img, t, bx=780, by=780):
    d = ImageDraw.Draw(img)
    for i in range(3):
        ph = (t * 0.8 + i / 3) % 1
        f = font(FB, int(60 + 40 * ph))
        d.text((bx + ph * 120 + i * 10, by - ph * 260), "z", font=f, fill=(90, 80, 140, int(255 * (1 - ph))))

def wrap(d, lines, f, maxw):
    out = []
    for s in lines:
        words = s.split(" "); cur = ""
        for wd in words:
            test = (cur + " " + wd).strip()
            if d.textlength(test, font=f) <= maxw or not cur: cur = test
            else: out.append(cur); cur = wd
        if cur: out.append(cur)
    return out

def fit_font(d, lines, path, size, maxw, maxlines):
    while size > 40:
        f = font(path, size); ls = wrap(d, lines, f, maxw)
        if len(ls) <= maxlines and all(d.textlength(l, font=f) <= maxw for l in ls): return f, ls
        size -= 4
    f = font(path, size); return f, wrap(d, lines, f, maxw)

def text_center(d, y, s, f, fill, shadow=None):
    tw = d.textlength(s, font=f); x = (W - tw) / 2
    if shadow: d.text((x + 6, y + 8), s, font=f, fill=shadow)
    d.text((x, y), s, font=f, fill=fill)

def card(img, top, lines, alpha=1.0, slide=0, ink=(60, 40, 70)):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    f, ls = fit_font(d, lines, FB, 74, W - 260, 4)
    lh = int(f.size * 1.32); pad = 60
    hgt = pad * 2 + lh * len(ls); y0 = top + slide
    d.rounded_rectangle([70, y0 + 14, W - 70, y0 + hgt + 14], 56, fill=(0, 0, 0, int(60 * alpha)))
    d.rounded_rectangle([70, y0, W - 70, y0 + hgt], 56, fill=(255, 255, 255, int(245 * alpha)))
    for i, s in enumerate(ls):
        tw = d.textlength(s, font=f)
        d.text(((W - tw) / 2, y0 + pad + i * lh), s, font=f, fill=ink + (int(255 * alpha),))
    img.alpha_composite(layer)
    return hgt

def badge(img, label, t, color, y=150):
    s = ease_back(t / 0.5)
    if s <= 0: return
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    f, _ = fit_font(tmp, [label], FB, 64, 800, 1)
    bw = int(tmp.textlength(label, font=f) + 140)
    layer = Image.new("RGBA", (bw, 170), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    d.rounded_rectangle([10, 10, bw - 10, 160], 75, fill=tuple(color) + (255,))
    tw = d.textlength(label, font=f); d.text(((bw - tw) / 2, 85 - f.size * 0.62), label, font=f, fill="white")
    w2 = max(1, int(bw * s)); h2 = max(1, int(170 * s))
    layer = layer.resize((w2, h2), Image.LANCZOS)
    img.alpha_composite(layer, ((W - w2) // 2, y + (170 - h2) // 2))

def place_dog(img, spr, cx, cy, scale, rot=0):
    s = spr
    if scale != 1: s = s.resize((max(1, int(s.width * scale)), max(1, int(s.height * scale))), Image.LANCZOS)
    if rot: s = s.rotate(rot, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(s, (int(cx - s.width / 2), int(cy - s.height / 2)))

# ---------------- escenas ----------------
def draw_scene(sc, t, pal, scene_index):
    c1, c2, accent, pawc = pal
    img = gradient(c1, c2); paws(img, t + scene_index * 3, pawc)
    d = ImageDraw.Draw(img)
    tipo = sc.get("tipo", "tarjeta")
    disfraz = sc.get("disfraz", "ninguno"); expresion = sc.get("expresion", "feliz")
    blink = expresion not in ("dormido",) and (t % 2.3) > 2.15
    dark_bg = sum(c1) < 300
    ink_title = accent; ink_body = (245, 240, 255) if dark_bg else (90, 60, 100)

    if tipo == "titulo":
        a = ease_out(t / 0.6); y = 210 - (1 - a) * 300
        f, ls = fit_font(d, sc.get("lineas", []), FB, 120, W - 140, 3)
        for i, s in enumerate(ls):
            text_center(d, y + i * int(f.size * 1.15), s, f, ink_title, shadow=(255, 255, 255) if not dark_bg else (20, 20, 40))
        if sc.get("subtitulo") and ease_out((t - 0.35) / 0.6) > 0:
            f2, l2 = fit_font(d, [sc["subtitulo"]], FB, 88, W - 160, 2)
            for j, s in enumerate(l2):
                text_center(d, y + len(ls) * int(f.size * 1.15) + 20 + j * int(f2.size * 1.2), s, f2, ink_body)
        sc_ = ease_back((t - 0.2) / 0.7) * 1.0
        if sc_ > 0.02: place_dog(img, dog(blink, disfraz, expresion), W / 2, 1300 + math.sin(t * 6) * 18, sc_, rot=math.sin(t * 3) * 4)
    elif tipo in ("tarjeta", "pov"):
        top = 400
        if tipo == "tarjeta":
            badge(img, sc.get("etiqueta", ""), t, accent)
        else:
            top = 170
        a = ease_out((t - 0.3) / 0.6)
        hgt = 0
        if a > 0: hgt = card(img, top, sc.get("lineas", []), alpha=a, slide=(1 - a) * 120)
        sc_ = ease_back((t - 0.15) / 0.7) * 0.95
        if sc_ > 0.02:
            shake = math.sin(t * 40) * 6 if expresion in ("enojado", "sorprendido") and t < 1.2 else 0
            cy = 1380 if tipo == "tarjeta" else min(1380, top + max(hgt, 260) + 620)
            k = 1.0 if tipo == "tarjeta" else 1.12
            place_dog(img, dog(blink, disfraz, expresion), W / 2 + shake, cy + math.sin(t * 5) * 14, sc_ * k, rot=math.sin(t * 2.5) * 3)
            if expresion == "dormido": zzz(img, t, 790, cy - 330)
    elif tipo == "opciones":
        a = ease_out(t / 0.5)
        f, ls = fit_font(d, sc.get("pregunta", []), FB, 92, W - 160, 3)
        for i, s in enumerate(ls):
            text_center(d, 140 - (1 - a) * 200 + i * int(f.size * 1.2), s, f, ink_title, shadow=(255, 255, 255) if not dark_bg else None)
        y = 160 + len(ls) * int(f.size * 1.2) + 40
        for k, op in enumerate(sc.get("opciones", [])):
            b = ease_back((t - 0.5 - k * 0.45) / 0.5)
            if b <= 0: continue
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); dl = ImageDraw.Draw(layer)
            fo, lo = fit_font(dl, [op], FB, 66, W - 430, 1)
            x0 = 110 + (1 - b) * -600
            dl.rounded_rectangle([x0, y, x0 + W - 220, y + 130], 65, fill=(255, 255, 255, 240))
            dl.rounded_rectangle([x0 + 14, y + 14, x0 + 116, y + 116], 51, fill=tuple(accent) + (255,))
            dl.text((x0 + 150, y + 65 - fo.size * 0.62), lo[0], font=fo, fill=(60, 40, 70))
            img.alpha_composite(layer); y += 160
        sc_ = ease_back((t - 0.3) / 0.7) * 0.72
        if sc_ > 0.02: place_dog(img, dog(blink, disfraz, sc.get("expresion", "sorprendido")), W / 2, max(y + 330, 1480) + math.sin(t * 5) * 12, sc_)
        if t > 1.8:
            fc = font(FB, 64); pul = 1 + 0.05 * math.sin(t * 8)
            txt = sc.get("llamado", "¡Comenta tu respuesta!")
            fc = font(FB, int(64 * pul)); text_center(d, H - 170, txt, fc, ink_title, shadow=(255, 255, 255) if not dark_bg else None)
    elif tipo == "cierre":
        sc_ = ease_back(t / 0.7)
        if sc_ > 0.02: place_dog(img, dog(blink, disfraz, expresion), W / 2, 760 + math.sin(t * 6) * 16, sc_)
        a = ease_out((t - 0.4) / 0.6)
        if a > 0:
            ls = sc.get("lineas", ["Sigue a", "@shitxuia"])
            y = 1300 + (1 - a) * 200
            for i, s in enumerate(ls):
                f = font(FB, 120 if "@" in s else 96)
                text_center(d, y, s, f, ink_title if "@" in s else ink_body, shadow=(255, 255, 255) if ("@" in s and not dark_bg) else None)
                y += int(f.size * 1.2)
            if sc.get("subtitulo"): text_center(d, y + 20, sc["subtitulo"], font(FM, 60), ink_body)
    # fundido de entrada/salida de la escena
    return img

# ---------------- música original ----------------
def make_music(path, dur, semilla=1, tempo=118):
    rng = random.Random(semilla); sr = 44100
    beat = 60 / tempo; t_len = int(sr * (dur + 0.5)); out = np.zeros(t_len)
    def note(f, start, length, amp, kind):
        i0 = int(start * sr); n = int(length * sr)
        if i0 >= t_len: return
        n = min(n, t_len - i0); tt = np.arange(n) / sr
        env = np.exp(-tt * 6) if kind == "pluck" else np.minimum(1, tt * 40) * np.exp(-tt * 2.5)
        w = np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt) + 0.1 * np.sin(6 * np.pi * f * tt)
        out[i0:i0 + n] += amp * env * w
    m = lambda k: 440 * 2 ** ((k - 69) / 12)
    key = rng.choice([0, 2, 3, 5, 7, -2, -3])
    progs = [[[0, 4, 7], [-3, 0, 4], [-7, -3, 0], [-5, -1, 2]], [[0, 4, 7], [5, 9, 12], [-3, 0, 4], [7, 11, 14]],
             [[0, 4, 7], [-5, -1, 2], [-3, 0, 4], [5, 9, 12]]]
    prog = rng.choice(progs); scale = [0, 2, 4, 5, 7, 9, 11, 12, 14, 16]
    mel = [72 + rng.choice(scale) for _ in range(16)]
    step = beat / 2; k = 0
    for bar in range(int(dur / (4 * beat)) + 2):
        c = [60 + key + x for x in prog[bar % 4]]; b0 = bar * 4 * beat
        note(m(c[0] - 12), b0, beat * 2, 0.22, "pad"); note(m(c[0] - 12), b0 + 2 * beat, beat * 2, 0.22, "pad")
        for j in range(8): note(m(c[j % 3]), b0 + j * step, step, 0.07, "pluck")
        for j in range(8):
            if rng.random() < 0.85: note(m(mel[k % 16] + key), b0 + j * step, step * 1.2, 0.12, "pluck")
            k += 1
        for j in range(4):
            i = int((b0 + j * beat) * sr); n = 800
            if i + n < t_len: out[i:i + n] += 0.08 * np.random.RandomState(semilla + bar * 4 + j).randn(n) * np.exp(-np.arange(n) / 120)
    fl = int(1.5 * sr); out[-fl:] *= np.linspace(1, 0, fl)
    out /= np.abs(out).max() * 1.25
    st = np.repeat((out * 32767).astype(np.int16)[:, None], 2, axis=1)
    with wave.open(path, "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(st.tobytes())


# ---------------- efectos de sonido (sintetizados aquí, sin derechos) ----------------
PORTADA_ADELANTO = 1.4
SR = 44100

def _env(n, attack=0.005, decay=6.0):
    tt = np.arange(n) / SR
    return np.minimum(1, tt / max(attack, 1e-4)) * np.exp(-tt * decay)

def sfx(kind, seed=0):
    rng = np.random.RandomState(seed)
    if kind == "whoosh":
        n = int(0.35 * SR); tt = np.arange(n) / SR
        noise = rng.randn(n); k = np.exp(-((tt - 0.17) / 0.09) ** 2)
        sm = np.convolve(noise, np.ones(18) / 18, mode="same")
        return 0.55 * sm * k
    if kind == "pop":
        n = int(0.09 * SR); tt = np.arange(n) / SR
        f = 900 * np.exp(-tt * 30) + 300
        return 0.6 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 40)
    if kind == "ding":
        n = int(0.7 * SR); tt = np.arange(n) / SR
        return 0.35 * (np.sin(2 * np.pi * 1320 * tt) + 0.5 * np.sin(2 * np.pi * 2640 * tt)) * _env(n, 0.002, 5)
    if kind == "boing":
        n = int(0.45 * SR); tt = np.arange(n) / SR
        f = 220 + 140 * np.sin(2 * np.pi * 9 * tt) * np.exp(-tt * 4)
        return 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.004, 5)
    if kind == "sparkle":
        out = np.zeros(int(0.8 * SR))
        for i, fr in enumerate([1568, 1976, 2349, 3136]):
            n = int(0.35 * SR); tt = np.arange(n) / SR; st = int(i * 0.07 * SR)
            out[st:st + n] += 0.22 * np.sin(2 * np.pi * fr * tt) * _env(n, 0.002, 9)
        return out
    if kind == "silbido":  # sorpresa: silbido que sube
        n = int(0.45 * SR); tt = np.arange(n) / SR
        f = 600 + 1400 * tt / 0.45
        return 0.3 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / 0.45)
    if kind == "grr":  # enojo: gruñido grave
        n = int(0.6 * SR); tt = np.arange(n) / SR
        saw = 2 * ((90 * tt) % 1) - 1
        mod = 0.6 + 0.4 * np.sin(2 * np.pi * 23 * tt)
        return 0.35 * saw * mod * np.sin(np.pi * tt / 0.6)
    if kind == "ronquido":
        n = int(1.4 * SR); tt = np.arange(n) / SR
        sm = np.convolve(rng.randn(n), np.ones(60) / 60, mode="same") * 3
        return 0.5 * sm * np.clip(np.sin(2 * np.pi * 0.7 * tt), 0, 1) ** 2
    if kind == "corazon":
        return np.concatenate([0.5 * sfx("pop", seed) , np.zeros(int(0.08 * SR)), 0.5 * sfx("pop", seed + 1)])
    return np.zeros(1)

def sfx_events(scenes):
    ev = []; t0 = 0.0
    for si, sc in enumerate(scenes):
        dur = float(sc.get("duracion", 4)); tipo = sc.get("tipo", "tarjeta"); ex = sc.get("expresion", "feliz")
        first = si == 0
        if first: ev.append((0.05, "sparkle"))
        else: ev.append((t0, "whoosh"))
        if tipo == "titulo" and not first: ev += [(t0 + 0.3, "boing"), (t0 + 0.45, "pop")]
        if tipo == "tarjeta" and not first: ev += [(t0 + 0.12, "pop"), (t0 + 0.4, "pop")]
        if tipo == "pov" and not first: ev.append((t0 + 0.35, "pop"))
        if tipo == "opciones":
            for k in range(len(sc.get("opciones", []))): ev.append((t0 + (0.6 if first else 0.55) + k * 0.45, "pop"))
            ev.append((t0 + 1.85, "ding"))
        if tipo == "cierre": ev.append((t0 + 0.45, "sparkle"))
        if ex == "sorprendido": ev.append((t0 + 0.5, "silbido"))
        elif ex == "enojado": ev.append((t0 + 0.4, "grr"))
        elif ex == "enamorado": ev.append((t0 + 0.6, "corazon"))
        elif ex == "dormido":
            k = 0.6
            while k < dur - 0.5: ev.append((t0 + k, "ronquido")); k += 1.6
        t0 += dur
    return ev

def _read_wav(path):
    with wave.open(path, "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32767
        return a.reshape(-1, w.getnchannels()).mean(axis=1)

def build_audio(music_wav, out_wav, scenes, total, efectos=True, voz=None):
    mus = _read_wav(music_wav)
    n = int((total + 0.5) * SR); mix = np.zeros(n)
    m = mus[:n]; mix[:len(m)] += m * (0.55 if efectos else 1.0)
    if efectos:
        for i, (t, kind) in enumerate(sfx_events(scenes)):
            snd = sfx(kind, i) * 1.5; st = int(t * SR)
            if st >= n: continue
            e = min(n, st + len(snd)); mix[st:e] += snd[:e - st]
    if voz:
        # voz opcional (mp3/wav): se baja la música mientras se oye
        tmpv = out_wav + ".voz.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", voz, "-ac", "1", "-ar", str(SR), tmpv], check=True)
        v = _read_wav(tmpv); v = v[:n]
        env = np.convolve(np.abs(v), np.ones(4410) / 4410, mode="same") > 0.01
        duck = np.ones(n); duck[:len(env)] = np.where(env, 0.35, 1.0)
        mix *= duck; mix[:len(v)] += v * 1.1
    peak = np.abs(mix).max() or 1
    mix = mix / peak * 0.9
    st = np.repeat((mix * 32767).astype(np.int16)[:, None], 2, axis=1)
    with wave.open(out_wav, "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())

# ---------------- render ----------------
def render(spec, out_path, preview_dir=None, voz=None):
    pal = PALETAS.get(spec.get("paleta", "rosa"), PALETAS["rosa"])
    scenes = spec["escenas"]
    tmpdir = tempfile.mkdtemp(prefix="shx_")
    parts = []
    for si, sc in enumerate(scenes):
        dur = float(sc.get("duracion", 4)); n = int(round(dur * FPS))
        if preview_dir:
            draw_scene(sc, dur - 0.3, pal, si).convert("RGB").save(os.path.join(preview_dir, f"escena{si + 1}.jpg"), quality=88)
            if si == 0:
                draw_scene(sc, PORTADA_ADELANTO, pal, 0).convert("RGB").save(os.path.join(preview_dir, "portada.jpg"), quality=90)
            continue
        part = os.path.join(tmpdir, f"p{si}.mp4"); tmp = part + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                              "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for fr in range(n):
            t = fr / FPS
            # La primera escena arranca ya armada para que la portada (primer cuadro) muestre el video.
            img = draw_scene(sc, t + PORTADA_ADELANTO if si == 0 else t, pal, si)
            fade_in = 1 if si == 0 else t / 0.15
            fade = min(1, fade_in, (dur - t) / 0.15) if si < len(scenes) - 1 else min(1, fade_in)
            if fade < 1:
                img = Image.blend(Image.new("RGBA", img.size, (255, 255, 255, 255)), img, max(0, fade))
            p.stdin.write(img.convert("RGB").tobytes())
        p.stdin.close()
        if p.wait() != 0: sys.exit(f"falló la escena {si + 1}")
        os.replace(tmp, part); parts.append(part)
    if preview_dir: return
    lst = os.path.join(tmpdir, "lista.txt")
    with open(lst, "w") as fh:
        for pth in parts: fh.write(f"file '{pth}'\n")
    video = os.path.join(tmpdir, "video.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video], check=True)
    total = sum(float(s.get("duracion", 4)) for s in scenes)
    mus = spec.get("musica", {}); wav = os.path.join(tmpdir, "musica.wav")
    make_music(wav, total, int(mus.get("semilla", 1)), int(mus.get("tempo", 118)))
    final_wav = os.path.join(tmpdir, "audio.wav")
    build_audio(wav, final_wav, scenes, total, spec.get("efectos", True), voz)
    wav = final_wav
    # portada: el primer cuadro del video, también como JPG para la miniatura de YouTube
    draw_scene(scenes[0], PORTADA_ADELANTO, pal, 0).convert("RGB").save(os.path.splitext(out_path)[0] + ".jpg", quality=90)
    tmp_out = out_path + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp_out], check=True)
    os.replace(tmp_out, out_path)

if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    if sys.argv[2] == "--vista":
        d = sys.argv[3] if len(sys.argv) > 3 else "."
        os.makedirs(d, exist_ok=True); render(spec, None, preview_dir=d)
    else:
        voz = sys.argv[sys.argv.index("--voz") + 1] if "--voz" in sys.argv else None
        render(spec, sys.argv[2], voz=voz)
    print("ok")
