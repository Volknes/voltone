"""Pruebas sin internet: la interfaz carga y lo principal funciona.   python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="voltone-test-")
os.environ.update(HOME=HOME, LOCALAPPDATA=HOME, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", VOLTONE_QML="force")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QT_LOG = []
qInstallMessageHandler(lambda _t, _c, msg: QT_LOG.append(msg))
APP = QApplication.instance() or QApplication([])

import mp3  # noqa: E402
import net  # noqa: E402
import player  # noqa: E402
import qmlui  # noqa: E402
import stream  # noqa: E402
import updates  # noqa: E402

# nada sale a internet durante las pruebas
stream.warmup = lambda: None
stream.prefetch = lambda *a, **k: None
stream.resolve_async = lambda vid, callback: None
updates.Updater.check = lambda self: None
player.Player._request_thumb = lambda self, vid: None


def wait(condition, seconds=10):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        APP.processEvents()
        time.sleep(0.02)
    return condition()


def tracks(prefix, n=5):
    return [{"id": f"{prefix}{k:09d}", "title": f"Artista - {prefix} {k}", "channel": "Canal", "duration": 100} for k in range(n)]


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctl = player.Player()
        cls.ui = qmlui.QmlApp(cls.ctl)
        cls.ui.show()
        cls.ui.timer.stop()

    def search_results(self, prefix):
        self.ctl.playlists["search_temp"] = {"id": "search_temp", "title": "B", "url": "", "entries": tracks(prefix)}
        self.ctl.search_mode = "search"
        self.ui.refresh_models()
        return [r["id"] for r in self.ui.ui._v["results"]]

    def test_interface_loads(self):
        APP.processEvents()
        self.assertTrue(self.ui.ok)
        bad = [m for m in QT_LOG if "is not a type" in m or "non-existent property" in m or "ReferenceError" in m]
        self.assertEqual(bad, [])

    def test_second_search_replaces_first(self):
        self.assertTrue(self.search_results("aa")[0].startswith("aa"))
        self.assertTrue(self.search_results("bb")[0].startswith("bb"))

    def test_queue(self):
        before = len(self.ctl.user_queue)
        self.ctl.queue_add(tracks("qq", 1)[0])
        self.assertEqual(len(self.ctl.user_queue), before + 1)

    def test_offline_keeps_song_and_resumes(self):
        ctl, real = self.ctl, net.online
        ctl.create_local_playlist("Prueba", open_=False)
        pid = next(p for p, v in ctl.playlists.items() if v["title"] == "Prueba")
        ctl.add_entries_to_playlist(pid, tracks("off"))
        ctl.set_queue(pid)
        ctl.play_entry(0)
        song = ctl.current_idx
        try:
            net.online = lambda timeout=4: False
            ctl._pending_stream = None
            ctl.on_track_ended("error")
            self.assertTrue(wait(lambda: bool(ctl._offline)))
            self.assertEqual(ctl.current_idx, song)        # no salta
            self.assertEqual(ctl.errors, 0)
            net.online = lambda timeout=4: True
            ctl._poll_net()
            self.assertTrue(wait(lambda: not ctl._offline))
            self.assertEqual(ctl.current_idx, song)
        finally:
            net.online = real

    def test_error_messages(self):
        self.assertEqual(net.explain("ERROR: Video unavailable")[0], "unavailable")
        self.assertEqual(net.explain("<urlopen error [Errno 11001] getaddrinfo failed>")[0], "network")
        self.assertEqual(net.explain("HTTP Error 403: Forbidden")[0], "youtube")
        self.assertEqual(net.explain("algo raro"), ("other", "algo raro"))

    def test_versions(self):
        self.assertGreater(updates._num("v1.10.0"), updates._num("1.9.9"))
        self.assertLessEqual(updates._num("v1.1.0"), updates._num("1.2.0"))

    def test_mp3(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "in.wav"
            with wave.open(str(source), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(44100)
                w.writeframes(b"\x00\x10" * 44100 * 3)
            target = Path(tmp) / "canción.mp3"
            old = stream.local, mp3._cover
            stream.local, mp3._cover = (lambda vid: str(source)), (lambda vid: b"")
            try:
                mp3.save("abcdefghijk", "Título", "Artista", target)
            finally:
                stream.local, mp3._cover = old
            data = target.read_bytes()
            self.assertEqual(data[:3], b"ID3")
            self.assertGreater(len(data), 30_000)


if __name__ == "__main__":
    unittest.main()
