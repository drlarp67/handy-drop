"""Handy-Drop: Fotos/Videos ins Fenster ziehen -> per USB-Kabel aufs iPhone 16.

Ablauf: Datei -> (falls noetig) iPhone-taugliches Format -> Ordner der Handy-Drop-App
auf dem iPhone. Die App (ios/App.swift) legt alles in Fotos und leert den Ordner.
"""
import asyncio
import atexit
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path

APP = "de.handydrop.app"
REMOTE_DIR = "/Documents/Handy-Drop"
CHUNK, IN_FLIGHT = 4 * 1024 * 1024, 3  # gemessen: 3 Stuecke unterwegs statt auf jede Antwort warten
SENDERS, BIG = 4, 16 * 1024 * 1024  # kleine Dateien gleichzeitig, grosse nacheinander: das iPhone antwortet traege
CONVERTERS = 3  # ein langes Video haelt die Fotos dahinter nicht auf
REMOTE_PART = "/Documents/handydrop.part"  # ausserhalb des Ordners: halbe Dateien werden nie importiert
CONFIG = Path(__file__).with_name("config.json")
IPA = Path(__file__).with_name("Handy-Drop.ipa")
# Die UDID beginnt mit der Chip-Nummer; 8140 = A18 (iPhone-16-Reihe).
# So wird jedes andere Handy aussortiert, ohne es anzusprechen.
A18_PREFIX = "00008140"
IPHONE16 = {"iPhone17,1", "iPhone17,2", "iPhone17,3", "iPhone17,4", "iPhone17,5"}

VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".ts", ".mts", ".m2ts", ".mpg", ".mpeg", ".3gp", ".ogv"}
IMAGE_OK = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".dng"}
IMAGE_CONVERT = {".webp", ".avif", ".bmp", ".tif", ".tiff", ".jfif"}
SUPPORTED = VIDEO | IMAGE_OK | IMAGE_CONVERT
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------- Format ----------

def probe(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if r.returncode:
        raise ValueError("Datei ist kaputt oder kein Video")
    return json.loads(r.stdout)


def plan_video(path, info):
    """Gibt (video_kopierbar, audio_kopierbar, original_reicht) zurueck."""
    streams = info["streams"]
    v = next((s for s in streams if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if v is None:
        raise ValueError("Kein Bild in der Datei")
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    pix = v.get("pix_fmt")
    if v["codec_name"] == "h264":
        v_ok = pix in ("yuv420p", "yuvj420p") and v["width"] <= 4096 and v["height"] <= 4096
    elif v["codec_name"] == "hevc":
        v_ok = pix in ("yuv420p", "yuvj420p", "yuv420p10le")
    else:
        v_ok = False
    a_ok = a is None or a["codec_name"] == "aac"
    tag_ok = v["codec_name"] != "hevc" or v.get("codec_tag_string") == "hvc1"
    container_ok = path.suffix.lower() in (".mp4", ".mov", ".m4v") and "mp4" in info["format"]["format_name"]
    return v_ok, a_ok, v_ok and a_ok and tag_ok and container_ok


HW_ENCODERS = {
    "hevc_nvenc": ["-preset", "p4", "-rc", "vbr", "-cq", "20", "-b:v", "0"],
    "hevc_qsv": ["-global_quality", "20"],
    "hevc_amf": ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20"],
}


@lru_cache(maxsize=1)
def hw_encoder():
    for name in HW_ENCODERS:
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=0.2",
             "-c:v", name, "-f", "null", "-"],
            capture_output=True, creationflags=NO_WINDOW)
        if r.returncode == 0:
            return name
    return None


def encoder_args(encoder, ten_bit):
    if encoder:
        return ["-c:v", encoder, *HW_ENCODERS[encoder], "-pix_fmt", "p010le" if ten_bit else "yuv420p", "-tag:v", "hvc1"]
    return ["-c:v", "libx265", "-crf", "20", "-preset", "fast", "-x265-params", "log-level=error",
            "-pix_fmt", "yuv420p10le" if ten_bit else "yuv420p", "-tag:v", "hvc1"]


def run_ffmpeg(args, duration, progress):
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-nostdin", "-progress", "pipe:1", *args],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    message = ""
    with p:
        for line in p.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.isdigit() and duration:
                progress(min(int(value) / 1e6 / duration, 1.0))
            elif line.startswith(("Error", "[")):
                message = line.strip()
    if p.returncode:
        raise ValueError(f"Umwandeln fehlgeschlagen: {message or 'ffmpeg-Fehler'}")


def rate(video):
    top, _, bottom = video.get("avg_frame_rate", "0/1").partition("/")
    return float(top) / float(bottom or 1) if float(bottom or 1) else 0.0


def turbo_pays(video, duration, size):
    """Nur verkleinern, wenn Grafikkarte + Rest senden klar schneller ist als das Original durchs Kabel.
    Gemessen: Kabel 31 MB/s, RTX 4060 Ti etwa 700 Bilder/s (Full HD) bzw. 400 (4K), 1 s Anlauf."""
    frames = duration * (rate(video) or 30)
    encode = 1 + frames / (400 if video["width"] * video["height"] > 4_000_000 else 700)
    return encode + duration * 0.55e6 / 31e6 < 0.8 * size / 31e6


def turbo_video(path, out, video, duration, audio, ten_bit, progress):
    """720p mit 30 Bildern, komplett auf der NVIDIA-Karte."""
    raw = out.with_name("turbo.mp4")
    side = min(1280, max(video["width"], video["height"]))
    steps = ["fps=30"] if rate(video) > 31 else []
    steps.append(f"scale_cuda={side}:{side}:force_original_aspect_ratio=decrease:force_divisible_by=2"
                 f":format={'p010le' if ten_bit else 'yuv420p'}")
    run_ffmpeg(["-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-noautorotate", "-i", str(path),
                "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "0", "-vf", ",".join(steps),
                "-c:v", "hevc_nvenc", "-preset", "p1", "-rc", "vbr", "-cq", "32", "-b:v", "0", "-maxrate", "4M",
                "-bufsize", "8M", "-tag:v", "hvc1", *audio, str(raw)], duration, progress)
    # Die Drehung (hochkant gefilmt) geht auf der Karte verloren und kommt hier ohne Neuberechnung wieder dran.
    turn = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    run_ffmpeg([*(["-display_rotation:v:0", str(turn)] if turn else []), "-i", str(raw), "-map", "0", "-c", "copy",
                "-movflags", "+faststart", str(out)], 0, progress)
    raw.unlink()
    if abs(float(probe(out)["format"].get("duration") or 0) - duration) > 1:
        raise ValueError("Turbo-Ergebnis ist unvollstaendig")


def prepare_video(path, out_dir, progress, turbo=False):
    info = probe(path)
    v_ok, a_ok, original_ok = plan_video(path, info)
    if original_ok and not turbo:
        return path
    out = out_dir / (path.stem + ".mp4")
    v = next(s for s in info["streams"] if s["codec_type"] == "video"
             and not s.get("disposition", {}).get("attached_pic"))
    duration = float(info["format"].get("duration") or 0)
    audio = ["-c:a", "copy"] if a_ok else ["-c:a", "aac", "-b:a", "256k"]

    def convert(video):
        run_ffmpeg(["-i", str(path), "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "0",
                    *video, *audio, "-movflags", "+faststart", str(out)], duration, progress)

    ten_bit = "10" in (v.get("pix_fmt") or "") or "12" in (v.get("pix_fmt") or "")
    if turbo and hw_encoder() == "hevc_nvenc" and (not v_ok or turbo_pays(v, duration, path.stat().st_size)):
        try:
            turbo_video(path, out, v, duration, audio, ten_bit, progress)
            return out
        except ValueError:
            pass  # die Karte kann das Format nicht: normaler Weg
    if original_ok:
        return path
    if v_ok:  # nur umpacken: verlustfrei und schnell
        convert(["-c:v", "copy", *(["-tag:v", "hvc1"] if v["codec_name"] == "hevc" else [])])
        return out
    even = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    encoder = hw_encoder()
    try:
        convert([*even, *encoder_args(encoder, ten_bit)])
    except ValueError:
        if encoder is None:
            raise
        convert([*even, *encoder_args(None, ten_bit)])
    return out


def prepare_image(path, out_dir):
    if path.suffix.lower() in IMAGE_OK:
        return path
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        if getattr(im, "is_animated", False) and path.suffix.lower() == ".webp":
            out = out_dir / (path.stem + ".gif")
            im.save(out, save_all=True)
            return out
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
        if im.has_transparency_data:
            out = out_dir / (path.stem + ".png")
            im.convert("RGBA").save(out, icc_profile=icc)
        else:
            out = out_dir / (path.stem + ".jpg")
            im.convert("RGB").save(out, quality=95, exif=im.getexif(), icc_profile=icc)
    return out


def prepare(path, out_dir, progress=lambda f: None, turbo=False):
    """Gibt eine Datei zurueck, die die Fotos-App nimmt (das Original, wenn es schon passt)."""
    ext = path.suffix.lower()
    if ext in VIDEO:
        return prepare_video(path, out_dir, progress, turbo)
    if ext in SUPPORTED:
        return prepare_image(path, out_dir)
    raise ValueError("Kein Foto oder Video")


def expand(paths):
    """Ordner aufloesen; einzelne unpassende Dateien bleiben drin, damit man den Fehler sieht."""
    for p in map(Path, paths):
        if p.is_dir():
            yield from sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED)
        else:
            yield p


# ---------- iPhone ----------

class NotReady(Exception):
    """iPhone fehlt oder ist noch nicht bereit; spaeter nochmal versuchen."""


def load():
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}


def save(**new):
    CONFIG.write_text(json.dumps(load() | new))


def find_app(ids):
    """iloader haengt beim Aufspielen die Team-ID an die Kennung an."""
    return next((i for i in sorted(ids) if i == APP or i.startswith(APP + ".")), None)


def pick_serial(devices, saved, declined=()):
    """Waehlt nur das gemerkte iPhone 16 bzw. beim ersten Mal den einzigen A18-Kandidaten."""
    usb = [d.serial for d in devices if d.is_usb]
    if saved:
        return next((s for s in usb if s == saved), None)
    found = [s for s in usb if s.replace("-", "").startswith(A18_PREFIX) and s not in declined]
    if len(found) > 1:
        raise NotReady("Mehrere iPhones dieser Reihe dran. Steck beim ersten Mal nur deins an.")
    return found[0] if found else None


async def connect_iphone(confirm, declined):
    """Verbindet nur mit dem iPhone 16 und fragt beim ersten Mal nach."""
    from pymobiledevice3 import exceptions as ex
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.usbmux import list_devices

    saved = load().get("udid")
    serial = pick_serial(await list_devices(), saved, declined)
    if serial is None:
        raise NotReady("Warte auf dein iPhone 16: Kabel anstecken")
    if not saved and not await asyncio.to_thread(confirm, serial):
        declined.add(serial)
        raise NotReady("Warte auf dein iPhone 16: Kabel anstecken")
    try:
        lockdown = await create_using_usbmux(serial=serial, connection_type="USB", pair_timeout=60)
    except ex.PasswordRequiredError:
        raise NotReady("iPhone bitte entsperren")
    except (ex.UserDeniedPairingError, ex.PairingDialogResponsePendingError, ex.NotPairedError):
        raise NotReady("Tippe auf dem iPhone auf „Vertrauen“")
    if lockdown.product_type not in IPHONE16:
        await lockdown.close()
        declined.add(serial)
        raise NotReady("Das ist kein iPhone 16, ich ignoriere es")
    save(udid=serial)
    return lockdown


async def installed_app(lockdown):
    from pymobiledevice3.services.installation_proxy import InstallationProxyService
    proxy = InstallationProxyService(lockdown)
    try:
        return find_app(await proxy.get_apps("User"))
    finally:
        await proxy.close()


async def open_iphone(confirm, declined):
    from pymobiledevice3.services.house_arrest import HouseArrestService
    lockdown = await connect_iphone(confirm, declined)
    try:
        app = await installed_app(lockdown)
        if app is None:
            raise NotReady("Die App fehlt auf dem iPhone. Klick oben auf „iPhone einrichten“.")
        afc = await HouseArrestService.create(lockdown, app, documents_only=True)
        if not await afc.exists(REMOTE_DIR):
            await afc.makedirs(REMOTE_DIR)
        return lockdown, afc
    except BaseException:
        await lockdown.close()
        raise


async def push(afc, path, progress, part=REMOTE_PART, naming=None):
    """naming: Sperre, damit zwei gleichnamige Dateien nicht gleichzeitig denselben Namen bekommen."""
    size = path.stat().st_size
    handle = await afc.fopen(part, "w")
    flying, sent = [], 0  # die Stuecke gehen in Startreihenfolge raus

    async def landed():
        nonlocal sent
        task, length = flying[0]
        await task
        del flying[0]
        sent += length
        progress(sent / size)
    try:
        with open(path, "rb") as f:
            while chunk := await asyncio.to_thread(f.read, CHUNK):
                flying.append((asyncio.create_task(afc.fwrite(handle, chunk)), len(chunk)))
                if len(flying) == IN_FLIGHT:
                    await landed()
        while flying:
            await landed()
    finally:
        # nie mitten im Stueck abbrechen, sonst passt der Rest der Leitung nicht mehr
        await asyncio.gather(*(task for task, _ in flying), return_exceptions=True)
        await afc.fclose(handle)
    if int((await afc.stat(part))["st_size"]) != size:
        raise OSError("Datei kam unvollstaendig an")
    async with naming or nullcontext():
        target, n = f"{REMOTE_DIR}/{path.name}", 1
        while await afc.exists(target):
            target, n = f"{REMOTE_DIR}/{path.stem} ({n}){path.suffix}", n + 1
        await afc.rename(part, target)
    return target


async def close(session):
    for part in reversed(session):
        try:
            await getattr(part, "aclose", part.close)()
        except Exception:
            pass


# ---------- Ablauf im Hintergrund ----------

@dataclass(eq=False)
class Job:
    source: Path
    turbo: bool = False
    ready: Path | None = None
    original: int = 0  # Groesse vorher
    size: int = 0  # Groesse, die durchs Kabel geht


class Worker:
    """Wandelt um und sendet gleichzeitig. report(job, text, anteil|None, fertig)."""

    def __init__(self, report, status, confirm, connect=open_iphone, retry=3):
        self.report, self.status, self.confirm = report, status, confirm
        self.connect, self.retry = connect, retry
        self.todo, self.outbox = queue.Queue(), queue.Queue()
        self.tmp = Path(tempfile.mkdtemp(prefix="handydrop-"))
        atexit.register(shutil.rmtree, self.tmp, ignore_errors=True)

    def start(self):
        for _ in range(CONVERTERS):
            threading.Thread(target=self._convert, daemon=True).start()
        threading.Thread(target=lambda: asyncio.run(self._send()), daemon=True).start()

    def _convert(self):
        while True:
            job = self.todo.get()
            try:
                self.report(job, "Prüfe Format", 0, False)
                folder = Path(tempfile.mkdtemp(dir=self.tmp))
                job.ready = prepare(job.source, folder, lambda f: self.report(job, "Turbo" if job.turbo else "Wandle um", f, False), job.turbo)
                job.original, job.size = job.source.stat().st_size, job.ready.stat().st_size
                self.report(job, "Wartet aufs Senden", 0, False)
                self.outbox.put(job)
            except Exception as e:
                self.report(job, str(e) or type(e).__name__, None, True)

    async def _imported(self, afc, sent):
        """Die App leert den Ordner: was dort weg ist, liegt in Fotos."""
        known = list(sent)  # vor dem Nachsehen merken, sonst gilt gerade Angekommenes als schon gesichert
        left = set(await afc.listdir(REMOTE_DIR))
        for target in [t for t in known if t.rpartition("/")[2] not in left]:
            self.report(sent.pop(target), "In Fotos", 1, True)

    async def _connected(self):
        async with self.connecting:
            if self.session is None:
                self.session = await self.connect(self.confirm, self.declined)
                self.status("iPhone 16 verbunden")
            return self.session

    async def _drop(self, session):
        """Leitung aufgeben. True fuer den, der es zuerst merkt."""
        if session is None or self.session is not session:
            return False
        self.session = None
        self.sent.clear()  # einmal gesendet bleibt gesendet
        await close(session)
        return True

    async def _deliver(self, job, part, big, naming):
        failures = 0
        while True:
            session = None
            try:
                async with big if job.size > BIG else nullcontext():
                    session = await self._connected()
                    target = await push(session[1], job.ready, lambda f: self.report(job, "Sende", f, False), part, naming)
                self.sent[target] = job
                self.report(job, "Fertig", 1, True)
                break
            except NotReady as e:
                self.status(str(e))
            except Exception as e:
                # Reisst eine Datei die Leitung ab, zaehlt das nur fuer sie, nicht fuer die daneben
                failures += await self._drop(session)
                self.status("Verbindung weg, ich versuch's gleich nochmal")
                if failures >= 3:
                    self.report(job, f"Senden fehlgeschlagen: {e or type(e).__name__}", None, True)
                    break
            await asyncio.sleep(self.retry)
        if job.ready != job.source:
            job.ready.unlink(missing_ok=True)

    async def _send(self):
        self.session, self.declined, self.sent, self.connecting = None, set(), {}, asyncio.Lock()
        big, naming, checked, active = asyncio.Lock(), asyncio.Lock(), 0.0, {}
        while True:
            for part in [p for p, task in active.items() if task.done()]:
                del active[part]
                if not active and self.outbox.empty() and self.todo.empty() and self.session:
                    self.status("Alles drüben.")
            for part in [REMOTE_PART + str(i) for i in range(SENDERS)]:
                if part not in active:
                    try:
                        job = self.outbox.get_nowait()
                    except queue.Empty:
                        break
                    active[part] = asyncio.create_task(self._deliver(job, part, big, naming))
            session = self.session
            if session and self.sent and time.monotonic() - checked > min(1, self.retry):
                try:
                    await self._imported(session[1], self.sent)
                except Exception:
                    await self._drop(session)
                checked = time.monotonic()
            await asyncio.sleep(0.02 if active else 0.1)  # abfragen statt blockieren, sonst haengt das Beenden
