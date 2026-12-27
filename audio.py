"""Captura de audio del sistema (Linux: parec; Windows: loopback WASAPI), FFT por bandas y detector de kicks."""
import math
import subprocess
import sys
import threading
import time
import warnings

import numpy as np

from config import BARS, FFT_SIZE, SAMPLE_RATE


class _ParecSource:
    """Linux: monitor de PulseAudio/PipeWire vía parec."""
    def __init__(self):
        cmd = ["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={SAMPLE_RATE}", "--channels=1", "--latency-msec=20"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self, hop):
        data = self.proc.stdout.read(hop * 2)
        if len(data) < hop * 2:
            return None
        return np.frombuffer(data, dtype=np.int16).astype(np.float64) / 32768.0

    def terminate(self):
        self.proc.terminate()

    def close(self):
        for fn in (self.proc.terminate, self.proc.stdout.close):
            try: fn()
            except Exception: pass
        try: self.proc.wait(timeout=1)
        except Exception:
            try: self.proc.kill()
            except Exception: pass


class _LoopbackSource:
    """Windows (y otros): captura lo que suena por los altavoces con la librería `soundcard`."""
    def __init__(self):
        import soundcard as sc
        warnings.filterwarnings("ignore", category=sc.SoundcardRuntimeWarning)   # «data discontinuity»: inofensivo
        spk = sc.default_speaker()
        mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
        self.rec = mic.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=FFT_SIZE // 2)
        self.rec.__enter__()
        self._open = True

    def read(self, hop):
        if not self._open:
            return None
        try:
            return np.asarray(self.rec.record(numframes=hop), dtype=np.float64).reshape(-1)[:hop]
        except Exception:
            return None

    def terminate(self):
        self._open = False

    def close(self):
        self._open = False
        try: self.rec.__exit__(None, None, None)
        except Exception: pass


def _open_source():
    if sys.platform.startswith("linux"):
        try: return _ParecSource()
        except FileNotFoundError: pass
    try: return _LoopbackSource()
    except Exception: return None


class AudioCapture(threading.Thread):
    """Captura el monitor de PulseAudio/PipeWire con parec. En pausa (ventana sin foco) se mata parec y el
    hilo duerme sobre un Event: 0 % de CPU. En silencio digital se omiten la FFT y el cálculo de bandas."""
    def __init__(self, bars=BARS):
        super().__init__(daemon=True)
        self.bars = bars; self.levels = np.zeros(bars); self._running = True; self._proc = None; self._paused = False
        self.beat = BeatTracker()
        freqs = np.fft.rfftfreq(FFT_SIZE, 1.0 / SAMPLE_RATE)
        edges = np.geomspace(40, 16000, bars + 1)
        idx = np.searchsorted(freqs, edges)
        self._ranges = [(int(idx[i]), max(int(idx[i + 1]), int(idx[i]) + 1)) for i in range(bars)]
        # Media por banda vectorizada con suma acumulada (antes: un bucle de `bars` llamadas a mean() por bloque).
        self._lo = np.array([a for a, _ in self._ranges]); self._hi = np.array([b for _, b in self._ranges])
        self._cnt = (self._hi - self._lo).astype(np.float64)
        self._window = np.hanning(FFT_SIZE); self._tilt = np.linspace(0, 18, bars)
        self._zero_mag = np.zeros(FFT_SIZE // 2 + 1)
        self._go = threading.Event(); self._go.set()      # clear() = en pausa
        self._dead = None                                 # proceso parec que matamos nosotros a propósito

    def run(self):
        hop = FFT_SIZE // 2; failures = 0
        while self._running:
            if self._paused:
                self._go.wait(); continue
            proc = _open_source()
            if proc is None: return              # sin captura disponible: la app funciona sin visualizador
            self._proc = proc; started = time.monotonic()
            buf = np.zeros(FFT_SIZE); self.beat.prev = None; self.levels = np.zeros(self.bars)
            while self._running and not self._paused:
                new = proc.read(hop)
                if new is None or len(new) < hop: break
                buf = np.concatenate((buf[hop:], new))
                now = time.monotonic()
                if not buf.any():
                    # Silencio digital: mismo resultado que el camino con FFT (norm = 0), sin calcularla.
                    self.levels = self.levels * 0.82
                    self.beat.update(self._zero_mag, now, 0.0)
                    continue
                mag = np.abs(np.fft.rfft(buf * self._window)) / (FFT_SIZE / 4)
                cs = np.empty(mag.size + 1); cs[0] = 0.0; np.cumsum(mag, out=cs[1:])
                vals = (cs[self._hi] - cs[self._lo]) / self._cnt
                db = 20 * np.log10(vals + 1e-9) + self._tilt
                norm = np.clip((db + 75) / 65, 0, 1); old = self.levels
                self.levels = np.where(norm > old, norm, old * 0.82)
                self.beat.update(mag, now, float(np.mean(norm)))
            expected = self._dead is proc
            proc.close()
            if self._proc is proc: self._proc = None
            if not self._running: return
            if self._paused or expected: continue
            # parec terminó por su cuenta (p. ej. PipeWire reiniciado): reintenta con espera creciente.
            failures = failures + 1 if time.monotonic() - started < 3.0 else 0
            if failures > 6: return
            time.sleep(min(30.0, 1.0 * 2 ** failures))

    def _kill(self):
        proc = self._proc
        if proc is not None:
            self._dead = proc
            try: proc.terminate()
            except Exception: pass

    def pause(self, on=True):
        on = bool(on)
        if on == self._paused: return
        self._paused = on
        if on:
            self._go.clear()
            self.beat.pulse = 0.0; self.beat.energy = 0.0; self.beat.kick = 0.0
            self.levels = np.zeros(self.bars)
            self._kill()
        else:
            self._go.set()

    def resume(self):
        self.pause(False)

    def stop(self):
        self._running = False; self._go.set(); self._kill()

class BeatTracker:
    """Detección de onsets por spectral flux (banda baja) con umbral adaptativo
    (media + desviación) y estimación de tempo por histograma de intervalos con
    plegado de octavas. Expone `bpm` y `pulse` (0..1) enganchado a la fase del
    tempo (PLL): el rebote sigue el ritmo de forma continua y estable aunque se
    pierdan beats aislados."""

    MIN_BPM, MAX_BPM = 50.0, 200.0
    MIN_IOI, MAX_IOI = 60.0 / MAX_BPM, 60.0 / MIN_BPM   # 0.30 .. 1.20 s
    RESOLUTION = 0.5                                    # BPM por bin del histograma

    def __init__(self):
        self.prev = None
        self._t = 0.0
        self.flux_avg = 0.0
        self.flux_var = 0.0
        self.last_onset = 0.0
        self.iois = []
        self.votes = np.zeros(int(round((self.MAX_BPM - self.MIN_BPM) / self.RESOLUTION)) + 1)
        self.bpm = 0.0
        self.phase = 0.0
        self.pulse = 0.0
        self.energy = 0.0
        # Detección de kick: impulso puntual que sube al golpe de bombo y decae.
        self.kick = 0.0
        self._kick_avg = 0.0
        self._kick_var = 0.0
        self._last_kick = 0.0

    def _preference(self, bpm):
        # Curva log-normal centrada en 120 BPM: favorece tempos musicales
        # habituales y desalienta octavas extremas.
        return math.exp(-0.5 * (math.log2(bpm / 120.0) / 0.85) ** 2)

    def _vote(self, base):
        for mult, w in ((1.0, 1.0), (2.0, 0.45), (0.5, 0.55), (3.0, 0.16), (1.0 / 3.0, 0.20)):
            bpm = base * mult
            if self.MIN_BPM <= bpm <= self.MAX_BPM:
                i = int(round((bpm - self.MIN_BPM) / self.RESOLUTION))
                self.votes[i] += w * self._preference(bpm)

    def _estimate_bpm(self):
        v = self.votes
        if v.sum() < 2.0: return 0.0
        i = int(np.argmax(v))
        y0 = float(v[i - 1]) if i > 0 else float(v[i])
        y1 = float(v[i])
        y2 = float(v[i + 1]) if i < len(v) - 1 else float(v[i])
        denom = y0 - 2.0 * y1 + y2
        delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-9 else 0.0
        return self.MIN_BPM + (i + max(-0.5, min(0.5, delta))) * self.RESOLUTION

    def update(self, mag, now, energy=None):
        if energy is not None:
            self.energy = self.energy * 0.85 + float(energy) * 0.15
        if mag is None or mag.size == 0: return False
        if self.prev is None:
            self.prev = mag.copy(); self._t = now; return False
        dt = now - self._t
        if dt <= 0.0: dt = 1.0 / 43.0
        self._t = now

        diff = mag - self.prev; np.maximum(diff, 0.0, out=diff)
        band = diff[:max(1, mag.size // 4)]
        flux = float(band.mean()) + 0.5 * float(band.max())
        self.prev = mag.copy()

        # Estadísticas adaptativas (media y varianza por media exponencial).
        a = 0.90
        d = flux - self.flux_avg
        self.flux_avg += (1.0 - a) * d
        self.flux_var = a * self.flux_var + (1.0 - a) * d * d
        threshold = self.flux_avg + 1.7 * math.sqrt(max(0.0, self.flux_var)) + 1e-4

        onset = (flux > threshold and flux > 3e-4
                 and (self.last_onset == 0.0 or now - self.last_onset >= 0.18))

        if onset:
            if self.last_onset > 0.0:
                ioi = now - self.last_onset
                if self.MIN_IOI <= ioi <= self.MAX_IOI:
                    self.iois.append(ioi)
                    if len(self.iois) > 24: self.iois.pop(0)
                    self.votes *= 0.975                        # olvido para adaptarse
                    base = 60.0 / float(np.median(self.iois[-8:]))
                    self._vote(base)
                    est = self._estimate_bpm()
                    if est > 0.0:
                        self.bpm = est if self.bpm <= 0.0 else self.bpm * 0.7 + est * 0.3
            self.last_onset = now
            self.phase = 0.0

        # Kick: se mira sólo la banda más grave con estadísticas rápidas para
        # captar el golpe de bombo. Es un impulso separado del tempo: sube de
        # golpe y decae en ~140 ms, ideal para escalar las formas del fondo.
        kb = diff[:max(1, mag.size // 6)]
        kflux = float(kb.mean()) + 0.6 * float(kb.max())
        ka = 0.82
        kd = kflux - self._kick_avg
        self._kick_avg += (1.0 - ka) * kd
        self._kick_var = ka * self._kick_var + (1.0 - ka) * kd * kd
        kthr = self._kick_avg + 1.3 * math.sqrt(max(0.0, self._kick_var)) + 1e-4
        self.kick *= math.exp(-dt / 0.14)
        if (kflux > kthr and kflux > 5e-4
                and (self._last_kick == 0.0 or now - self._last_kick >= 0.09)):
            self.kick = min(1.0, 0.6 + 4.0 * (kflux - kthr))
            self._last_kick = now
        if self.kick < 0.001: self.kick = 0.0

        # Rebote: con tempo y sonido, la fase avanza sola y el pulso es un golpe
        # por beat; sin tempo o en silencio (canción detenida/pausada) decae.
        active = self.energy >= 0.02
        if self.bpm > 0.0 and active:
            self.pulse = math.exp(-self.phase * 6.5)
            self.phase = (self.phase + dt * self.bpm / 60.0) % 1.0
        else:
            self.pulse *= math.exp(-dt / 0.30)
        if self.pulse < 0.001: self.pulse = 0.0
        return onset

# ---------------------------------------------------------------- vigilante de escritorio (i3)
