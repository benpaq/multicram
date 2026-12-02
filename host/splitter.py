"""Host-side audio-layer splitter.

The guest's OBS sends one SRT stream with video + track 1 (mic) + track 2 (game).
OBS's Media Source only ever plays the first audio track, so FFmpeg receives the
stream here and re-sends it on this PC as separate local streams:

  udp 47101: video + mic (mono) -> "Multicram Guest Feed"       (lip sync stays exact)
  udp 47102: game audio        -> "Multicram Guest Game Audio"
  udp 47103: everything        -> host-side recording of the guest (all tracks)

No re-encoding (-c copy), so it costs almost no CPU.
"""
import asyncio
import io
import os
import shutil
import sys
import time
import zipfile

import aiohttp

PORT_FEED, PORT_GAME, PORT_ALL = 47101, 47102, 47103
FFMPEG_URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def local_udp(port, reader=True):
    if reader:  # OBS / recorder side: be tolerant of bursts
        return f"udp://127.0.0.1:{port}?overrun_nonfatal=1&fifo_size=1000000"
    return f"udp://127.0.0.1:{port}?pkt_size=1316"


def recordings_dir():
    base = os.path.join(os.path.expanduser("~"), "Videos")
    if not os.path.isdir(base):
        base = os.path.expanduser("~")
    d = os.path.join(base, "Multicram")
    os.makedirs(d, exist_ok=True)
    return d


class Splitter:
    def __init__(self, app_dir, note=print):
        self.app_dir = app_dir
        self.note = note
        self.ffmpeg = None
        self.status = "off"           # off | missing | downloading | waiting | receiving | error
        self.download_pct = 0
        self.recording_path = None
        self._proc = None
        self._rec = None
        self._task = None
        self._srt_url = None
        self._last_bytes = 0.0

    # ---------------------------------------------------------------- ffmpeg
    def find_ffmpeg(self):
        exe = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
        for cand in (os.path.join(self.app_dir, "ffmpeg", exe), os.path.join(self.app_dir, exe)):
            if os.path.isfile(cand):
                return cand
        return shutil.which("ffmpeg")

    async def has_srt(self, path):
        try:
            p = await asyncio.create_subprocess_exec(path, "-hide_banner", "-protocols",
                                                     stdout=asyncio.subprocess.PIPE,
                                                     stderr=asyncio.subprocess.DEVNULL, creationflags=NO_WINDOW)
            out, _ = await asyncio.wait_for(p.communicate(), 15)
            return b"srt" in out.split(b"Output:")[0]
        except Exception:
            return False

    async def ensure_ffmpeg(self):
        path = self.find_ffmpeg()
        if path and await self.has_srt(path):
            self.ffmpeg = path
            return True
        self.ffmpeg = None
        self.status = "missing"
        return False

    async def download_ffmpeg(self):
        """One-time download of FFmpeg (Windows build with SRT support) next to Multicram."""
        if sys.platform != "win32":
            self.note("Install ffmpeg with SRT support (e.g. your package manager), then try again")
            return False
        self.status, self.download_pct = "downloading", 0
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=900)) as s:
                async with s.get(FFMPEG_URL) as r:
                    r.raise_for_status()
                    total = int(r.headers.get("Content-Length", 0)) or 1
                    buf = io.BytesIO()
                    async for chunk in r.content.iter_chunked(1 << 16):
                        buf.write(chunk)
                        self.download_pct = min(99, int(buf.tell() * 100 / total))
            target = os.path.join(self.app_dir, "ffmpeg")
            os.makedirs(target, exist_ok=True)
            with zipfile.ZipFile(buf) as z:
                member = next(n for n in z.namelist() if n.endswith("/bin/ffmpeg.exe"))
                with z.open(member) as src, open(os.path.join(target, "ffmpeg.exe"), "wb") as dst:
                    shutil.copyfileobj(src, dst)
            self.download_pct = 100
            self.note("FFmpeg downloaded")
            return await self.ensure_ffmpeg()
        except Exception as e:
            self.status = "error"
            self.note(f"FFmpeg download failed: {e}")
            return False

    # ---------------------------------------------------------------- run
    def start(self, srt_listen_url):
        self._srt_url = srt_listen_url
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._supervise())

    async def stop(self):
        if self._task:
            self._task.cancel()
            self._task = None
        await self._kill(self._proc)
        self._proc = None
        await self.record(False)
        self.status = "off"

    async def _kill(self, proc):
        if proc and proc.returncode is None:
            try:
                proc.kill()
                await asyncio.wait_for(proc.wait(), 5)
            except Exception:
                pass

    def _cmd(self):
        return [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-fflags", "+genpts+discardcorrupt", "-i", self._srt_url,
                # video copied untouched; the guest's mic is downmixed to MONO (centred, both ears)
                "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ac", "1",
                "-f", "mpegts", local_udp(PORT_FEED, False),
                "-map", "0:a:1?", "-c", "copy", "-f", "mpegts", local_udp(PORT_GAME, False),
                "-map", "0", "-c", "copy", "-f", "mpegts", local_udp(PORT_ALL, False)]

    async def _supervise(self):
        while True:
            if not self.ffmpeg and not await self.ensure_ffmpeg():
                await asyncio.sleep(3)
                continue
            self.status = "waiting"
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *self._cmd(), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE, creationflags=NO_WINDOW)
                started = time.monotonic()
                watch = asyncio.create_task(self._watch_stderr(self._proc))
                await self._proc.wait()
                watch.cancel()
                if time.monotonic() - started > 3:
                    self.note("Guest audio-layer link ended, waiting for the guest again")
            except asyncio.CancelledError:
                await self._kill(self._proc)
                raise
            except Exception as e:
                self.status = "error"
                self.note(f"Splitter error: {e}")
            await asyncio.sleep(1)

    async def _watch_stderr(self, proc):
        # ffmpeg only prints at -loglevel error; any output while connected is worth surfacing once
        try:
            while True:
                line = await proc.stderr.readline()
                if not line:
                    return
                msg = line.decode(errors="replace").strip()
                if msg and "Connection" not in msg:
                    self.note("FFmpeg: " + msg[:140])
        except asyncio.CancelledError:
            pass

    def mark_receiving(self, playing):
        if self.status in ("waiting", "receiving"):
            self.status = "receiving" if playing else "waiting"

    # ---------------------------------------------------------------- host-side recording of the guest
    async def record(self, on):
        if on and (self._rec is None or self._rec.returncode is not None):
            if not self.ffmpeg:
                return False
            self.recording_path = os.path.join(recordings_dir(), time.strftime("guest-%Y-%m-%d_%H-%M-%S.mkv"))
            self._rec = await asyncio.create_subprocess_exec(
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-analyzeduration", "2000000",
                "-probesize", "5000000", "-i", local_udp(PORT_ALL), "-map", "0",
                "-c", "copy", self.recording_path, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, creationflags=NO_WINDOW)
            self.note(f"Recording the guest to {self.recording_path}")
            return True
        if not on and self._rec is not None and self._rec.returncode is None:
            try:
                self._rec.stdin.write(b"q")  # lets ffmpeg finish the file cleanly
                await self._rec.stdin.drain()
                await asyncio.wait_for(self._rec.wait(), 8)
            except Exception:
                await self._kill(self._rec)
            self.note("Guest recording saved")
        if not on:
            self._rec = None
        return True

    @property
    def recording(self):
        return self._rec is not None and self._rec.returncode is None
