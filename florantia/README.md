# Florantia: videos 3D de flores

Videos verticales 1080x1920 de flores 3D animadas para la florería **Florantia** (sin personaje).
Sale uno diario: lunes, jueves y domingo dato curioso; martes y viernes cuidados; miércoles y sábado conoce la flor. Listo a las 11:00 am (hora de Ciudad de México) para aprobación.

- Motor: `render3d/flores3d.py` (lee su encabezado: flores, acciones y formato del guion).
- Temas: `florantia/temas.json` (primer tema `pendiente` del tipo del día; al terminar se marca `hecho` con la fecha).
- Guiones: `florantia/guiones/AAAA-MM-DD-flor.json`.
- Videos: `florantia/videos/AAAA-MM-DD/flor.mp4` + `flor.jpg` (portada) + `flor.txt` (descripción y hashtags propuestos).

## Hacer un video
1. `pip install bpy pillow numpy --break-system-packages` (Blender como módulo) y ffmpeg.
2. Guion: cierre siempre "Síguenos para ver más flores" (sin mencionar días). 4-6 escenas, 10-12 s, primera escena fuerte (`florece` o `brota`), dato o giro antes del segundo 9, textos cortos (máx. ~9 palabras por tarjeta), gancho de máx. 8 palabras. La última escena dura 3 s o más porque su último 1.6 s lo ocupa la tarjeta de cierre.
3. Revisión rápida: `python3 render3d/flores3d.py guion.json --vista carpeta` (~1 min). Mira que la flor se vea y que los textos no la tapen.
4. Video: `python3 render3d/flores3d.py guion.json florantia/videos/AAAA-MM-DD/flor.mp4` (~25-30 min en segundo plano; si se cae, vuelve a lanzarlo: reaprovecha cuadros).
5. Revisa 3 cuadros del MP4 con ffmpeg y que tenga audio.

## Reglas
- Datos verdaderos: si un dato no es seguro, se verifica en fuentes confiables o no se usa. Nada médico (no decir que una flor "cura").
- No se publica nada sin aprobación explícita.

## Redes de Florantia
- Instagram: @florantia_slp (https://www.instagram.com/florantia_slp/) — CONECTADO en Windsor.ai (conector instagram, cuenta 17841459765584454). Publicar con instagram_create_video_post solo con aprobación.
- Facebook: florantia.slp (https://www.facebook.com/florantia.slp) es un PERFIL personal, no una página: ninguna app puede publicar ahí. En el Centro de cuentas de Meta ya está activado compartir automáticamente historias y publicaciones de florantia_slp en ese Facebook (confirmar tras la primera publicación si también pasa con lo publicado por Windsor.ai).
- Nunca publicar contenido de Florantia en las cuentas de Shitxuia.
- Música: solo la original del motor; la canción de tendencia se elige en la app al publicar.
