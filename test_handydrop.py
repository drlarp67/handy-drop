"""Tests ohne Handy: python -m unittest -v test_handydrop"""
import asyncio
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from PIL import Image

import handydrop as h


class FakeAfc:
    """iPhone-Ersatz im Speicher; bricht auf Wunsch einmal mitten im Senden ab."""

    def __init__(self, break_once=False):
        self.files, self.break_once = {}, break_once

    async def fopen(self, name, mode): self.files[name] = b""; return name
    async def fclose(self, handle): pass
    async def close(self): pass
    async def exists(self, name): return name in self.files
    async def stat(self, name): return {"st_size": len(self.files[name])}
    async def rename(self, a, b): self.files[b] = self.files.pop(a)
    async def listdir(self, folder): return [n.rpartition("/")[2] for n in self.files if n.startswith(folder + "/")]

    async def fwrite(self, handle, data):
        if self.break_once:
            self.break_once = False
            raise ConnectionError("Kabel raus")
        self.files[handle] += data


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.out = self.dir / "out"
        self.out.mkdir()

    def video(self, name, *codec, size="640x360"):
        p = self.dir / name
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:d=1",
                        "-f", "lavfi", "-i", "sine=d=1", *codec, str(p)], check=True)
        return p

    def check_video(self, p):
        self.assertTrue(h.plan_video(p, h.probe(p))[2], "Ergebnis passt nicht fuers iPhone")
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(p), "-f", "null", "-"], check=True)


class Video(Base):
    def test_gute_mp4_bleibt_original(self):
        p = self.video("a.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
        self.assertEqual(h.prepare(p, self.out), p)

    def test_mkv_wird_nur_umgepackt(self):
        p = self.video("a.mkv", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "libopus")
        r = h.prepare(p, self.out)
        self.check_video(r)
        self.assertEqual(h.probe(r)["streams"][0]["codec_name"], "h264")

    def test_hevc_bekommt_apple_kennung(self):
        p = self.video("a.mp4", "-c:v", "libx265", "-x265-params", "log-level=error",
                       "-pix_fmt", "yuv420p", "-tag:v", "hev1", "-c:a", "aac")
        r = h.prepare(p, self.out)
        self.assertNotEqual(r, p)
        self.check_video(r)

    def test_webm_wird_umgewandelt(self):
        seen = []
        p = self.video("Ünï code.webm", "-c:v", "libvpx-vp9", "-c:a", "libopus")
        self.check_video(h.prepare(p, self.out, seen.append))
        self.assertTrue(seen)

    def test_ungerade_groesse_und_444(self):
        p = self.video("a.mkv", "-c:v", "libx264", "-pix_fmt", "yuv444p", "-c:a", "aac", size="641x361")
        self.check_video(h.prepare(p, self.out))

    def test_software_ersatz_10bit(self):
        p = self.video("a.mkv", "-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p10le", "-c:a", "aac")
        old, h.hw_encoder = h.hw_encoder, lambda: None
        try:
            r = h.prepare(p, self.out)
        finally:
            h.hw_encoder = old
        self.check_video(r)
        self.assertEqual(h.probe(r)["streams"][0]["pix_fmt"], "yuv420p10le")

    def test_turbo_nur_wenn_es_sich_lohnt(self):
        fhd = {"width": 1920, "height": 1080, "avg_frame_rate": "60/1"}
        self.assertTrue(h.turbo_pays(fhd, 60, 375_000_000), "50 Mbit/s: Kabel braucht laenger als die Karte")
        self.assertFalse(h.turbo_pays(fhd, 60, 150_000_000), "20 Mbit/s: Original ist schneller drueben")
        self.assertFalse(h.turbo_pays(fhd, 5, 12_000_000), "kurzer Clip")
        p = self.video("klein.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
        self.assertEqual(h.prepare(p, self.out, turbo=True), p)

    def test_turbo_verkleinert_und_behaelt_drehung_und_ton(self):
        if h.hw_encoder() != "hevc_nvenc":
            self.skipTest("keine NVIDIA-Karte")
        flat = self.video("flach.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-r", "60", size="1920x1080")
        p = self.dir / "hochkant.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-display_rotation", "90", "-i", str(flat), "-c", "copy", str(p)], check=True)
        self.addCleanup(setattr, h, "turbo_pays", h.turbo_pays)
        h.turbo_pays = lambda *_: True
        out = h.prepare(p, self.out, turbo=True)
        self.assertNotEqual(out, p)
        self.check_video(out)
        streams = h.probe(out)["streams"]
        v = next(s for s in streams if s["codec_type"] == "video")
        self.assertEqual((v["width"], v["height"], h.rate(v)), (1280, 720, 30))
        self.assertEqual([s["rotation"] for s in v["side_data_list"] if "rotation" in s], [90])
        self.assertEqual(sum(s["codec_type"] == "audio" for s in streams), 1)

    def test_kaputte_datei(self):
        p = self.dir / "a.mp4"
        p.write_bytes(b"quatsch")
        with self.assertRaises(ValueError):
            h.prepare(p, self.out)


class Bild(Base):
    def test_jpg_original(self):
        p = self.dir / "a.JPG"
        Image.new("RGB", (9, 9)).save(p)
        self.assertEqual(h.prepare(p, self.out), p)

    def test_webp(self):
        for mode, ext in (("RGB", ".jpg"), ("RGBA", ".png")):
            p = self.dir / f"{mode}.webp"
            Image.new(mode, (9, 9)).save(p)
            r = h.prepare(p, self.out)
            self.assertEqual(r.suffix, ext)
            Image.open(r).load()

    def test_unpassend(self):
        with self.assertRaises(ValueError):
            h.prepare(self.dir / "a.txt", self.out)


class Geraet(unittest.TestCase):
    def test_nur_iphone16(self):
        other = NS(serial="00008120-0000AAAA", is_usb=True)
        mine = NS(serial="00008140-0000BBBB", is_usb=True)
        wifi = NS(serial="00008140-0000CCCC", is_usb=False)
        self.assertIsNone(h.pick_serial([other, wifi], None))
        self.assertEqual(h.pick_serial([other, mine, wifi], None), mine.serial)
        self.assertIsNone(h.pick_serial([mine], None, {mine.serial}))
        self.assertIsNone(h.pick_serial([other], mine.serial))
        with self.assertRaises(h.NotReady):
            h.pick_serial([mine, NS(serial="00008140-0000DDDD", is_usb=True)], None)


    def test_findet_app_auch_mit_team_kennung(self):
        self.assertEqual(h.find_app({"com.x", "de.handydrop.app"}), "de.handydrop.app")
        self.assertEqual(h.find_app({"com.x", "de.handydrop.app.AB12"}), "de.handydrop.app.AB12")
        self.assertIsNone(h.find_app({"de.handydrop.apps"}))


class Senden(Base):
    def run_worker(self, afc, files, connect_errors=0):
        events, left = [], [connect_errors]

        async def connect(confirm, declined):
            if left[0]:
                left[0] -= 1
                raise h.NotReady("warte")
            return NS(close=afc.close), afc

        w = h.Worker(lambda *a: events.append(a), lambda t: None, lambda s: True, connect, retry=0.05)
        for f in files:
            w.todo.put(h.Job(f))
        w.start()
        end = time.time() + 20
        while sum(e[3] for e in events) < len(files) and time.time() < end:
            time.sleep(0.02)
        return [e for e in events if e[3]]

    def test_warten_abbruch_und_doppelte_namen(self):
        a, b = self.dir / "x.png", self.dir / "sub" / "x.png"
        b.parent.mkdir()
        a.write_bytes(b"1" * 9_000_000)
        b.write_bytes(b"2" * 10)
        afc = FakeAfc(break_once=True)
        done = self.run_worker(afc, [a, b], connect_errors=2)
        self.assertEqual([e[1] for e in done], ["Fertig", "Fertig"])
        self.assertEqual(set(afc.files), {h.REMOTE_DIR + "/x.png", h.REMOTE_DIR + "/x (1).png"})
        self.assertEqual(set(afc.files.values()), {a.read_bytes(), b.read_bytes()})
        self.assertTrue(a.exists() and b.exists())

    def test_meldet_wenn_app_in_fotos_gesichert_hat(self):
        a, b = self.dir / "a.png", self.dir / "b.png"
        a.write_bytes(b"1")
        b.write_bytes(b"2")
        afc, events = FakeAfc(), []

        async def connect(confirm, declined): return NS(close=afc.close), afc
        w = h.Worker(lambda *e: events.append((e[0].source.name, e[1])), lambda t: None, None, connect, retry=0.05)
        w.todo.put(h.Job(a))
        w.todo.put(h.Job(b))
        w.start()

        def wait(event):
            end = time.time() + 10
            while event not in events and time.time() < end:
                time.sleep(0.02)
            self.assertIn(event, events)
        wait(("b.png", "Fertig"))
        del afc.files[h.REMOTE_DIR + "/a.png"]  # so sieht es aus, wenn die App a gesichert hat
        wait(("a.png", "In Fotos"))
        time.sleep(0.3)
        self.assertNotIn(("b.png", "In Fotos"), events)

    def test_langes_video_haelt_fotos_nicht_auf(self):
        slow, quick = self.dir / "a.png", self.dir / "b.png"
        slow.write_bytes(b"1")
        quick.write_bytes(b"2")
        afc = FakeAfc()

        def prepare(path, folder, progress, turbo):
            end = time.time() + 5
            while path == slow and h.REMOTE_DIR + "/b.png" not in afc.files and time.time() < end:
                time.sleep(0.02)
            return path
        self.addCleanup(setattr, h, "prepare", h.prepare)
        h.prepare = prepare
        done = self.run_worker(afc, [slow, quick])
        self.assertEqual([e[0].source for e in done], [quick, slow])

    def test_viele_gleichnamige_gleichzeitig(self):
        class Slow(FakeAfc):  # gibt an jeder Stelle ab wie das echte iPhone
            async def exists(self, name): await asyncio.sleep(0.002); return await super().exists(name)
            async def rename(self, a, b): await asyncio.sleep(0.002); await super().rename(a, b)
        files = []
        for i in range(12):
            files.append(self.dir / str(i) / "x.png")
            files[-1].parent.mkdir()
            files[-1].write_bytes(bytes([i]) * 1000)
        afc = Slow()
        self.run_worker(afc, files)
        self.assertEqual(sorted(afc.files.values()), sorted(f.read_bytes() for f in files))

    def test_schlechte_datei_blockiert_nicht(self):
        bad, good = self.dir / "a.txt", self.dir / "b.png"
        bad.write_text("x")
        good.write_bytes(b"ok")
        done = self.run_worker(FakeAfc(), [bad, good])
        self.assertEqual(sorted(e[1] for e in done), ["Fertig", "Kein Foto oder Video"])


if __name__ == "__main__":
    unittest.main()
