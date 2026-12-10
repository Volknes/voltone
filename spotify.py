"""Importación de playlists de Spotify SIN API: se lee la página pública (versión incrustada), se anotan
título y artista de cada canción y se buscan en YouTube. No se descarga nada de Spotify."""
import csv
import json
import os
import re
import threading
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import yt_dlp

from config import CACHE_DIR

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
CACHE_FILE = CACHE_DIR / "spotify_matches.json"
DEBUG_FILE = CACHE_DIR / "spotify_debug.html"

LINK_RE = re.compile(
    r"(?:open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?(?:embed/)?|spotify:)(playlist|album|track)[/:]([A-Za-z0-9]{22})")
SHORT_RE = re.compile(r"https?://(?:spotify\.link|spotify\.app\.link)/\S+")


# ---------------------------------------------------------------- enlaces
def is_spotify_link(text):
    t = text or ""
    return bool(LINK_RE.search(t) or SHORT_RE.search(t))


def _get(url, timeout=14):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "es,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.geturl(), r.read().decode("utf-8", errors="replace")


def resolve_link(text):
    """Devuelve (tipo, id) a partir de cualquier forma de enlace; sigue los enlaces cortos de spotify.link."""
    t = (text or "").strip()
    m = LINK_RE.search(t)
    if not m:
        s = SHORT_RE.search(t)
        if s:
            try:
                final, _ = _get(s.group(0))
                m = LINK_RE.search(final)
            except Exception:
                m = None
    if not m:
        raise ValueError("No reconozco ese enlace de Spotify.")
    return m.group(1), m.group(2)


# ---------------------------------------------------------------- lectura de la página pública
def _walk(obj):
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            yield o
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)


def _json_blobs(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            yield json.loads(m.group(1))
        except Exception:
            pass
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", html, re.S):
        body = m.group(1).strip()
        if body.startswith(("{", "[")) and ("trackList" in body or "\"artists\"" in body):
            try:
                yield json.loads(body)
            except Exception:
                continue


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\xa0", " ")).strip()


def _tracks_from(entity):
    out = []
    for t in entity.get("trackList") or []:
        if not isinstance(t, dict):
            continue
        title, artist = _clean(t.get("title")), _clean(t.get("subtitle"))
        if not title:
            continue
        try:
            dur = float(t.get("duration") or 0) / 1000.0
        except (TypeError, ValueError):
            dur = 0.0
        out.append({"title": title, "artist": artist, "duration": dur})
    return out


def parse_embed(html):
    """(nombre, [pistas]) desde el HTML de la versión incrustada. Tolerante a cambios de estructura."""
    for data in _json_blobs(html):
        entity = next((d for d in _walk(data) if isinstance(d.get("trackList"), list) and d["trackList"]), None)
        if entity is not None:
            tracks = _tracks_from(entity)
            if tracks:
                return _clean(entity.get("name") or entity.get("title")) or "Playlist de Spotify", tracks
        # pista suelta
        single = next((d for d in _walk(data) if str(d.get("uri", "")).startswith("spotify:track")
                       and (d.get("name") or d.get("title"))), None)
        if single is not None:
            ttl = _clean(single.get("name") or single.get("title"))
            arts = single.get("artists")
            artist = _clean((arts[0] or {}).get("name")) if isinstance(arts, list) and arts and isinstance(arts[0], dict) \
                else _clean(single.get("subtitle"))
            try:
                dur = float(single.get("duration") or single.get("duration_ms") or 0) / 1000.0
            except (TypeError, ValueError):
                dur = 0.0
            return ttl, [{"title": ttl, "artist": artist, "duration": dur}]
        # último recurso: cualquier lista de {title, subtitle}
        for d in _walk(data):
            for v in d.values():
                if isinstance(v, list) and v and all(isinstance(x, dict) and "title" in x and "subtitle" in x for x in v):
                    tracks = [{"title": _clean(x["title"]), "artist": _clean(x["subtitle"]),
                               "duration": float(x.get("duration") or 0) / 1000.0} for x in v if _clean(x.get("title"))]
                    if tracks:
                        return _clean(d.get("name") or d.get("title")) or "Playlist de Spotify", tracks
    return None, []


def fetch_spotify(text):
    kind, sid = resolve_link(text)
    try:
        _, html = _get(f"https://open.spotify.com/embed/{kind}/{sid}")
    except urllib.error.HTTPError as ex:
        if ex.code in (403, 404):
            raise ValueError("Spotify no deja leer esa playlist (¿es privada o fue eliminada?).")
        raise ValueError(f"Spotify respondió con error {ex.code}.")
    except Exception as ex:
        raise ValueError(f"No se pudo conectar con Spotify: {ex}")
    name, tracks = parse_embed(html)
    if not tracks:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            DEBUG_FILE.write_text(html, encoding="utf-8")
        except Exception:
            pass
        raise ValueError("No pude leer las canciones (¿es privada, o Spotify cambió su página?). "
                         f"Guardé la página en {DEBUG_FILE} para revisarla.")
    return name, tracks, kind, sid


# ---------------------------------------------------------------- muchas canciones pegadas (sin tope de 100)
def track_ids(text):
    """IDs de canción (sin repetir, en orden) de todos los enlaces de canción que haya en el texto."""
    out = []
    for m in LINK_RE.finditer(text or ""):
        if m.group(1) == "track" and m.group(2) not in out:
            out.append(m.group(2))
    return out


def _is_multi(text):
    kinds = [m.group(1) for m in LINK_RE.finditer(text or "")]
    return len(set(track_ids(text))) >= 2 and all(k == "track" for k in kinds)


def fetch_many(ids, progress=None, workers=6):
    """Lee título y artista de cada canción por separado (páginas incrustadas de una pista)."""
    total = len(ids); out = [None] * total; n = [0]; lock = threading.Lock()

    def one(i):
        try:
            _, html = _get(f"https://open.spotify.com/embed/track/{ids[i]}")
            _, tr = parse_embed(html)
            if tr:
                out[i] = tr[0]
        except Exception:
            pass
        with lock:
            n[0] += 1; k = n[0]
        if progress:
            progress(f"Leyendo canciones de Spotify… {k}/{total}")

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(one, range(total)))
    return [t for t in out if t]


# ---------------------------------------------------------------- búsqueda en YouTube
_PENAL = ("live", "en vivo", "cover", "remix", "karaoke", "instrumental", "reaction", "slowed", "sped up",
          "nightcore", "8d", "reverb", "tutorial", "mashup")


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def _tokens(s):
    return [t for t in _norm(s).split() if t]


def _first_artist(artist):
    return re.split(r"\s*(?:,|&|\bfeat\.?\b|\bft\.?\b|\bx\b)\s*", artist, maxsplit=1, flags=re.I)[0].strip() or artist


def _core_title(title):
    return re.split(r"\s[-–(\[]", title)[0].strip() or title


def score_candidate(c, idx, artist, title, dur):
    """Puntúa un resultado de YouTube frente a la canción de Spotify (mayor = mejor)."""
    ytitle = _norm(c.get("title")); chan = _norm(c.get("channel"))
    s = -0.4 * idx
    ctoks = _tokens(_core_title(title))
    if ctoks:
        have = set(_tokens(c.get("title")))
        frac = sum(1 for t in ctoks if t in have) / len(ctoks)
        s += 3.0 if frac >= 0.999 else -5.0 * (1.0 - frac)
    fa = _norm(_first_artist(artist)).strip()
    if fa and (fa in ytitle or fa in chan):
        s += 2.0
    if chan.strip().endswith("topic"):
        s += 3.0
    elif "vevo" in chan:
        s += 1.0
    cd = c.get("duration") or 0
    if dur and cd:
        diff = abs(cd - dur)
        s += 6.0 if diff <= 3 else 4.0 if diff <= 7 else 1.0 if diff <= 15 else -3.0 if diff <= 30 else -7.0
    orig = _norm(title + " " + artist)
    for w in _PENAL:
        if _norm(w).strip() in ytitle and _norm(w).strip() not in orig:
            s -= 4.0
    return s


def search_youtube(artist, title, dur):
    """Mejor coincidencia en YouTube como entrada {id,title,channel,duration}, o None."""
    q = f"ytsearch6:{_first_artist(artist)} - {title}".strip()
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 12}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(q, download=False)
    cands = [e for e in (info or {}).get("entries") or [] if e and e.get("id")]
    cands = [{"id": e["id"], "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
              "duration": e.get("duration") or 0} for e in cands]
    if not cands:
        return None
    ranked = sorted(((score_candidate(c, i, artist, title, dur), i, c) for i, c in enumerate(cands)), key=lambda x: (-x[0], x[1]))
    best_s, _, best = ranked[0]
    if best_s < -2.0:
        return None
    return {"id": best["id"], "title": f"{_first_artist(artist)} - {title}" if artist else title,
            "channel": _first_artist(artist), "duration": best["duration"] or dur}


# ---------------------------------------------------------------- caché de coincidencias
_cache_lock = threading.Lock()


def _load_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _key(t):
    return f"{_norm(t['artist']).strip()}|{_norm(t['title']).strip()}|{int(t['duration'] // 5)}"


# ---------------------------------------------------------------- importación completa
def import_spotify(text, progress=None, workers=4, search=search_youtube):
    """Lee la playlist de Spotify y la convierte en entradas de YouTube.
    Devuelve (nombre, url_canónica, entradas, sin_coincidencia, total)."""
    if _is_multi(text):
        ids = track_ids(text)
        tracks = fetch_many(ids, progress)
        if not tracks:
            raise ValueError("No pude leer ninguna de esas canciones (¿Spotify cambió su página?).")
        name = f"Spotify · {len(tracks)} canciones"
        canon = " ".join(f"https://open.spotify.com/track/{i}" for i in ids)
    else:
        name, tracks, kind, sid = fetch_spotify(text)
        canon = f"https://open.spotify.com/{kind}/{sid}"
    entries, miss = _resolve(tracks, progress, workers, search)
    return name, canon, entries, miss, len(tracks)


def _resolve(tracks, progress, workers, search):
    """Busca cada pista en YouTube (en paralelo, con caché). Devuelve (entradas, sin_coincidencia)."""
    cache = _load_cache(); total = len(tracks); results = [None] * total; counter = [0]

    def work(i):
        t = tracks[i]; k = _key(t)
        with _cache_lock:
            hit = cache.get(k)
        if hit:
            results[i] = hit
        else:
            try:
                r = search(t["artist"], t["title"], t["duration"])
            except Exception:
                r = None
            if r:
                results[i] = r
                with _cache_lock:
                    cache[k] = r
        with _cache_lock:
            counter[0] += 1; n = counter[0]
        if progress:
            progress(f"Buscando en YouTube… {n}/{total}")

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(work, range(total)))
    _save_cache(cache)
    entries, seen = [], set()
    for r in results:
        if r and r["id"] not in seen:
            seen.add(r["id"]); entries.append(r)
    return entries, sum(1 for r in results if not r)


# ---------------------------------------------------------------- importar un CSV (Exportify y similares)
CSV_PREFIX = "csv:"
_TITLE_COLS = ("track name", "track", "title", "song", "song name", "name", "nombre de la pista", "cancion", "titulo")
_ARTIST_COLS = ("artist name(s)", "artist names", "artist name", "artists", "artist", "artista", "artistas", "interprete")
_DUR_COLS = ("duration (ms)", "duration_ms", "duration ms", "track duration (ms)", "duration", "duracion", "length")


def is_csv_source(text):
    return (text or "").strip().lower().startswith(CSV_PREFIX)


def _find_col(header, names):
    norm = [_norm(h).strip() for h in header]
    for n in names:
        n = _norm(n).strip()
        if n in norm:
            return norm.index(n)
    return -1


def _parse_duration(v):
    v = str(v or "").strip()
    if not v:
        return 0.0
    if ":" in v:
        try:
            secs = 0.0
            for part in v.split(":"):
                secs = secs * 60 + float(part)
            return secs
        except ValueError:
            return 0.0
    try:
        x = float(v)
    except ValueError:
        return 0.0
    return x / 1000.0 if x > 1000 else x


def read_csv(path):
    """(nombre, [pistas]) de un CSV con columnas de título y artista (Exportify, TuneMyMusic, etc.)."""
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            raw = f.read()
    except OSError as ex:
        raise ValueError(f"No pude abrir el archivo: {ex}")
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(raw.splitlines(), dialect))
    if len(rows) < 2:
        raise ValueError("El CSV está vacío.")
    header = rows[0]
    ti, ai, di = _find_col(header, _TITLE_COLS), _find_col(header, _ARTIST_COLS), _find_col(header, _DUR_COLS)
    if ti < 0:
        raise ValueError("No encuentro la columna del título (busco «Track Name», «Title», «Song»…).")
    tracks = []
    for r in rows[1:]:
        if ti >= len(r) or not r[ti].strip():
            continue
        artist = r[ai].strip() if 0 <= ai < len(r) else ""
        artist = artist.replace(";", ",")
        tracks.append({"title": _clean(r[ti]), "artist": _clean(artist),
                       "duration": _parse_duration(r[di]) if 0 <= di < len(r) else 0.0})
    if not tracks:
        raise ValueError("El CSV no tiene canciones.")
    name = re.sub(r"[_]+", " ", os.path.splitext(os.path.basename(path))[0]).strip() or "Playlist importada"
    return name, tracks


def import_csv(source, progress=None, workers=4, search=search_youtube):
    """Importa un CSV: «csv:/ruta/archivo.csv». Devuelve lo mismo que import_spotify."""
    path = source.strip()[len(CSV_PREFIX):]
    name, tracks = read_csv(path)
    entries, miss = _resolve(tracks, progress, workers, search)
    return name, CSV_PREFIX + path, entries, miss, len(tracks)
