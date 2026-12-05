# Shitxuia videos

Videos animados del canal **Shitxuia**, hechos con código y publicados en YouTube, Instagram, Facebook y TikTok.

- `render/shitxuia.py`: convierte un guion JSON en un video vertical 1080x1920 con música original. Uso: `python3 render/shitxuia.py guion.json salida.mp4` (o `--vista carpeta` para ver un cuadro por escena).
- `render/ejemplo.json`: guion de ejemplo con el formato completo.
- `videos/AAAA-MM-DD/`: videos del día. vidIQ los descarga desde aquí para programarlos; se borran después de 7 días.

Requisitos: Python 3 con Pillow y NumPy, ffmpeg y la fuente Poppins.
