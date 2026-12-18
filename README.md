# Shitxuia videos

Videos animados del canal **Shitxuia**, hechos con código y publicados en YouTube, Instagram, Facebook y TikTok.

- `render/shitxuia.py`: convierte un guion JSON en un video vertical 1080x1920 con música original. Uso: `python3 render/shitxuia.py guion.json salida.mp4` (o `--vista carpeta` para ver un cuadro por escena).
- `render/ejemplo.json`: guion de ejemplo con el formato completo.
- `videos/AAAA-MM-DD/`: videos del día. vidIQ los descarga desde aquí para programarlos; se borran después de 7 días.

Requisitos: Python 3 con Pillow y NumPy, ffmpeg y la fuente Poppins.

## Videos 3D estilo bloques (serie aparte)
`render3d/shitxuia3d.py` convierte un guion JSON en un video vertical 3D (Blender/Cycles en CPU, sin GPU).
- Requisitos: `pip install bpy pillow numpy --break-system-packages` (Blender como módulo de Python) y ffmpeg.
- Revisión rápida: `python3 render3d/shitxuia3d.py guion.json --vista carpeta` (un cuadro por escena + portada).
- Video: `python3 render3d/shitxuia3d.py guion.json videos3d/AAAA-MM-DD/slug.mp4` (crea también slug.jpg, la portada). Tarda ~20-30 min por video de 11-12 s.
- Acciones, escenarios, disfraces y formato del guion: ver el encabezado del archivo. Ejemplo: `render3d/ejemplo.json`.
