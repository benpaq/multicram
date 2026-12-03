"""Check for updates: asks GitHub for the newest Multicram build and, in the exe, swaps itself for it.

Windows won't overwrite a running exe but will rename it, so the swap is:
Multicram.exe -> Multicram.exe.old, the new download -> Multicram.exe, start it, quit. The new one
deletes the .old file when it starts.
"""
import asyncio
import os
import sys
import time

import aiohttp

from common.version import BUILD

REPO = "benpaq/multicram"
ASSET = "Multicram.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = "https://downloads.armeniabot.com"
HEADERS = {"User-Agent": "Multicram-updater", "Accept": "application/vnd.github+json"}


def frozen():
    return bool(getattr(sys, "frozen", False))


def build_of(tag):
    try:
        return int(str(tag).rsplit("-", 1)[-1])
    except ValueError:
        return 0


def cleanup_old():
    """Run at startup: remove the exe left behind by the last update."""
    if frozen():
        try:
            os.remove(sys.executable + ".old")
        except OSError:
            pass


class Updater:
    def __init__(self, note=lambda m: None):
        self.note = note
        self.state = {"build": BUILD, "frozen": frozen(), "checking": False, "checked_at": None,
                      "latest": None, "latest_name": "", "notes": "", "available": False,
                      "installing": False, "restarting": False, "progress": None, "error": "", "page": PAGE}
        self._asset = None
        self._lock = asyncio.Lock()

    async def check(self, quiet=False):
        s = self.state
        if s["checking"] or s["installing"]:
            return s
        s.update(checking=True, error="")
        try:
            async with aiohttp.ClientSession(headers=HEADERS, timeout=aiohttp.ClientTimeout(total=15)) as http:
                async with http.get(API) as r:
                    if r.status != 200:
                        raise RuntimeError(f"GitHub answered {r.status}")
                    rel = await r.json()
            latest = build_of(rel.get("tag_name"))
            self._asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
            s.update(latest=latest, latest_name=rel.get("name") or rel.get("tag_name", ""),
                     notes=(rel.get("body") or "").strip(), checked_at=time.time(),
                     available=bool(self._asset) and latest > BUILD and BUILD > 0)
            if s["available"] and not quiet:
                self.note(f"Update available: {s['latest_name']}")
        except Exception as e:
            if not quiet:
                s["error"] = f"Couldn't check for updates ({e}). Try again, or get it from {PAGE}"
        finally:
            s["checking"] = False
        return s

    async def install(self):
        """Download the new exe next to this one and swap them. Returns the path to start."""
        s = self.state
        if not frozen():
            raise RuntimeError(f"You're running from source. Download the app from {PAGE}")
        if not s["available"] or not self._asset:
            await self.check()
            if not s["available"]:
                raise RuntimeError("You already have the newest build.")
        async with self._lock:
            s.update(installing=True, progress=0, error="")
            exe = sys.executable
            tmp, old = exe + ".download", exe + ".old"
            try:
                want = int(self._asset.get("size") or 0)
                got = 0
                async with aiohttp.ClientSession(headers={"User-Agent": HEADERS["User-Agent"]},
                                                 timeout=aiohttp.ClientTimeout(total=600, sock_read=60)) as http:
                    async with http.get(self._asset["browser_download_url"]) as r:
                        if r.status != 200:
                            raise RuntimeError(f"download failed ({r.status})")
                        with open(tmp, "wb") as f:
                            async for chunk in r.content.iter_chunked(1 << 16):
                                f.write(chunk)
                                got += len(chunk)
                                if want:
                                    s["progress"] = min(99, int(got * 100 / want))
                with open(tmp, "rb") as f:
                    head = f.read(2)
                if head != b"MZ" or (want and got != want):
                    raise RuntimeError("the download came out incomplete")
                try:
                    os.remove(old)
                except OSError:
                    pass
                os.replace(exe, old)
                try:
                    os.replace(tmp, exe)
                except Exception:
                    os.replace(old, exe)   # put the working one back
                    raise
                s.update(progress=100, restarting=True, available=False)
                self.note(f"Installed {s['latest_name']}; restarting")
                return exe
            except PermissionError:
                s["error"] = f"Windows won't let Multicram replace itself in this folder. Download it from {PAGE}"
                raise RuntimeError(s["error"])
            except Exception as e:
                s["error"] = f"Update failed: {e}. Your current version still works."
                raise RuntimeError(s["error"])
            finally:
                s["installing"] = False
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    async def background(self, first_delay=8, every=6 * 3600):
        await asyncio.sleep(first_delay)
        while True:
            await self.check(quiet=True)
            await asyncio.sleep(every)
