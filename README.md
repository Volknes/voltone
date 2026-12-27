<p align="center"><img src="assets/voltone-logo-512.png" width="128" alt="VOLTONE"></p>

# VOLTONE.

**ES** · Reproductor de música de escritorio, minimalista y vivo: busca en YouTube, importa tus playlists de Spotify (por nombre, sin API), muestra la letra sincronizada y reacciona a la música con luces y partículas.
**EN** · A minimalist, lively desktop music player: search YouTube, import your Spotify playlists (by name, no API key), synced lyrics, and visuals that react to the music.

<!-- TODO: añade aquí una captura de pantalla / add a screenshot here -->

## Descargar / Download

Ve a **[Releases](../../releases)** y baja el archivo de tu sistema / grab the file for your system:

| Sistema / System | Archivo / File | Cómo abrirlo / How to run |
|---|---|---|
| Windows 10/11 | `VOLTONE-windows-x86_64.zip` | Descomprime y abre `VOLTONE.exe` / unzip and run `VOLTONE.exe` |
| Linux | `VOLTONE-linux-x86_64.tar.gz` | `tar xzf ...` y `./VOLTONE/VOLTONE` (necesita `libmpv`: `sudo apt install libmpv2`; Debian/Ubuntu) |

## Qué puede hacer / Features

- Búsqueda en YouTube y playlists de YouTube / YouTube search and playlists
- Importar playlists de Spotify (enlace) o desde un CSV (Exportify) / Spotify import via link or CSV
- Letra sincronizada tipo karaoke (LRCLIB) / karaoke-style synced lyrics
- Pantalla completa "Ahora suena" / fullscreen "Now playing" (`F`)
- Cola, historial, ecualizador, tono, velocidad, temporizador de sueño / queue, history, EQ, pitch, speed, sleep timer
- Colores que cambian con la portada / dynamic colors from the album art
- Todo dibujado en la GPU (Qt Quick) / GPU-rendered UI
- Arrastra y suelta un `.csv` o un enlace en la ventana / drag & drop a `.csv` or a link onto the window
- Estado en Discord («Escuchando VOLTONE») y panel multimedia de Windows / Discord Rich Presence and the Windows media panel
- Carga rápida: precarga y descarga de la siguiente canción / fast loading with next-track prefetch

## Atajos / Shortcuts

| Tecla / Key | Acción / Action |
|---|---|
| `Espacio` | Pausa / Pause |
| `V` | Barra de volumen (`↑ ↓` ajustan) / Volume bar |
| `F1`–`F5`, `F8` | Pausa, anterior, siguiente, aleatorio, repetir, silencio |
| `F` | Pantalla completa / Fullscreen |
| `← →` | ±5 s |
| `Ctrl + ← →` | Anterior / siguiente · Previous / next |
| `1`–`7` | Cambiar de página / Switch page |
| `F12` | Diagnóstico (CPU, GPU) / Diagnostics |

## Ejecutar desde el código / Run from source

```bash
git clone https://github.com/Volknes/voltone.git
cd voltone
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Requisitos / Requirements: Python 3.10+, [mpv](https://mpv.io) (`libmpv`), [yt-dlp](https://github.com/yt-dlp/yt-dlp) y [Deno](https://deno.com) o Node.js (YouTube los necesita), y en Linux `pulseaudio-utils` (visualizador / visualizer). Los ejecutables de Releases ya traen yt-dlp y Deno.

Para usar la interfaz clásica de widgets / classic widgets UI: `python main.py --classic`.

## Construir el ejecutable / Build the executable

```bash
pip install pyinstaller
pyinstaller voltone.spec
```

Los ejecutables de Releases se generan solos con GitHub Actions al subir una etiqueta (`git tag v1.0.0 && git push --tags`).

## Problemas frecuentes / Troubleshooting

- **Aviso de Windows SmartScreen**: el `.exe` no está firmado; pulsa «Más información → Ejecutar de todas formas» · the `.exe` is unsigned; click “More info → Run anyway”.
- **No suena / no sound**: comprueba que `libmpv` esté instalado (Linux) · make sure `libmpv` is installed.
- **Va lento / slow**: pulsa `F12` y revisa la API gráfica; debe decir `OpenGL` · press `F12`, it should say `OpenGL`.
- **YouTube falla / YouTube fails**: actualiza `yt-dlp` (`pip install -U yt-dlp`).

## Aviso legal / Disclaimer

VOLTONE no aloja ni distribuye música: reproduce contenido accesible públicamente en YouTube y usa Spotify solo para leer nombres de canciones. Úsalo respetando los términos de esos servicios y las leyes de tu país.
VOLTONE does not host or distribute music. Use it in line with the terms of the services involved and your local laws.

## Privacidad y condiciones / Privacy & terms

[Política de privacidad / Privacy policy](PRIVACY.md) · [Condiciones del servicio / Terms of service](TERMS.md)

## Licencia / License

[MIT](LICENSE)
