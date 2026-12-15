"""Multicram's OBS plugin ("multicram-obs").

The installer puts the plugin next to Multicram (obs-plugin/multicram-obs); this module copies it into
OBS's plugin folder and keeps it up to date. Multicram talks to it through obs-websocket vendor
requests, on an ordinary OBS connection.

Everything here is optional: without the plugin, Multicram works the way it always has.
"""
import asyncio
import ctypes
import hashlib
import os
import shutil
import sys
import time

from common.obsws import OBSClient, SUB_ALL_LOW, read_local_obs_ws_config

VENDOR = "multicram"
PLUGIN = "multicram-obs"
PROTOCOL = 1
MIN_OBS = (31, 0)


# ------------------------------------------------------------------ talking to it
async def vendor_call(obs, request, data=None, timeout=5.0):
    r = await obs.call("CallVendorRequest", {"vendorName": VENDOR, "requestType": request,
                                             "requestData": data or {}}, timeout=timeout)
    return (r or {}).get("responseData") or {}


async def probe(obs):
    """The plugin's version info, or None when it isn't loaded in this OBS."""
    try:
        v = await vendor_call(obs, "version", timeout=3.0)
    except Exception:
        return None
    return v if v.get("protocol") == PROTOCOL else None


def obs_version_ok(text):
    try:
        parts = tuple(int(x) for x in str(text).split(".")[:2])
    except ValueError:
        return True
    return parts >= MIN_OBS


# ------------------------------------------------------------------ installing it
def bundled_dir():
    if getattr(sys, "frozen", False):
        d = os.path.join(os.path.dirname(sys.executable), "obs-plugin", PLUGIN)
        return d if os.path.isdir(d) else None
    return None


def target_dir():
    base = os.environ.get("PROGRAMDATA")
    return os.path.join(base, "obs-studio", "plugins", PLUGIN) if base else None


def _digest(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def bundled_version(src=None):
    src = src or bundled_dir()
    try:
        with open(os.path.join(src, "version.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except (OSError, TypeError):
        return ""


def install_state(src=None, dst=None):
    src, dst = src or bundled_dir(), dst or target_dir()
    if not src or not dst:
        return {"bundled": bool(src), "installed": False, "up_to_date": False}
    dll = f"{PLUGIN}.dll"
    installed = os.path.exists(os.path.join(dst, dll)) or os.path.exists(os.path.join(dst, "bin", "64bit", dll))
    same = all(_digest(os.path.join(src, rel)) == _digest(os.path.join(dst, rel))
               for rel in (dll, os.path.join("bin", "64bit", dll)) if os.path.exists(os.path.join(src, rel)))
    return {"bundled": True, "installed": installed, "up_to_date": installed and same}


def install(src=None, dst=None):
    """Copy the plugin into OBS's plugin folder. A DLL that OBS has loaded can't be overwritten,
    but it can be renamed, so the old one is moved aside and the new one takes effect when OBS restarts.
    Raises PermissionError when the folder needs administrator rights."""
    src, dst = src or bundled_dir(), dst or target_dir()
    if not src or not dst:
        raise FileNotFoundError("the plugin isn't bundled with this copy of Multicram")
    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        out = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out, exist_ok=True)
        for name in files:
            s, t = os.path.join(root, name), os.path.join(out, name)
            if os.path.exists(t) and _digest(s) == _digest(t):
                continue
            try:
                shutil.copy2(s, t)
            except PermissionError:
                if not (name.lower().endswith(".dll") and os.path.exists(t)):
                    raise
                os.replace(t, f"{t}.old{int(time.time())}")   # in use by OBS: move it aside
                shutil.copy2(s, t)
    for root, _dirs, files in os.walk(dst):   # tidy old copies that OBS has let go of
        for name in files:
            if ".dll.old" in name:
                try:
                    os.remove(os.path.join(root, name))
                except OSError:
                    pass


def install_elevated(src=None, dst=None):
    """Ask Windows for administrator rights (one prompt) and copy the plugin. Returns True if the prompt opened."""
    src, dst = src or bundled_dir(), dst or target_dir()
    if os.name != "nt" or not src or not dst:
        return False
    cmd = (f"New-Item -ItemType Directory -Force -Path '{dst}' | Out-Null; "
           f"Copy-Item -Path '{src}\\*' -Destination '{dst}' -Recurse -Force")
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe",
                                             f'-NoProfile -WindowStyle Hidden -Command "{cmd}"', None, 0)
    return rc > 32


# ------------------------------------------------------------------ the app's link to it
class PluginLink:
    """Keeps the plugin installed, notices when OBS has it loaded, feeds the OBS dock once a second,
    and turns OBS hotkeys and dock buttons into Multicram actions.

    status_fn() -> dict for the dock; action_fn(name) runs a hotkey/dock action;
    mono_inputs() -> input names that should be mono."""

    def __init__(self, cfg, status_fn, action_fn, mono_inputs, note=lambda m: None):
        self.cfg, self.status_fn, self.action_fn, self.mono_inputs, self.note = cfg, status_fn, action_fn, mono_inputs, note
        self.obs = None
        self.info = None
        self.obs_version = ""
        self.error = ""
        self.needs_admin = False
        self._mono_done = set()
        self._task = None

    def state(self):
        st = install_state()
        loaded = self.info is not None
        bundled_v = bundled_version()
        too_old = bool(self.obs_version) and not obs_version_ok(self.obs_version)
        stale = loaded and bundled_v and self.info.get("plugin_version") != bundled_v
        return {**st, "loaded": loaded, "plugin_version": (self.info or {}).get("plugin_version", ""),
                "bundled_version": bundled_v, "obs_version": self.obs_version, "obs_too_old": too_old,
                "obs_connected": bool(self.obs and self.obs.is_connected),
                "restart_obs": bool(self.obs and self.obs.is_connected and st["up_to_date"] and (not loaded or stale)
                                    and not too_old),
                "needs_admin": self.needs_admin and not st["up_to_date"], "error": self.error}

    def start(self):
        if not self._task:
            self._task = asyncio.create_task(self._run())

    def try_install(self):
        if not bundled_dir():
            return
        try:
            if not install_state()["up_to_date"]:
                install()
                self.note("Installed Multicram's OBS plugin; restart OBS to turn it on")
            self.needs_admin, self.error = False, ""
        except PermissionError:
            self.needs_admin = True
        except Exception as e:
            self.error = f"Couldn't install the OBS plugin: {e}"

    def install_with_prompt(self):
        if install_elevated():
            self.note("Installing the OBS plugin (approve the Windows prompt)")
            return True
        return False

    async def _connect(self):
        if self.obs and self.obs.is_connected:
            return True
        local = read_local_obs_ws_config() or {}
        port = self.cfg.get("obs_port") or local.get("port") or 4455
        pw = self.cfg.get("obs_password")
        pw = local.get("password", "") if pw is None else pw
        obs = OBSClient("127.0.0.1", port, pw or "", subs=SUB_ALL_LOW, name="plugin-link")
        try:
            await obs.connect()
        except Exception:
            await obs.close()
            return False
        self.obs = obs
        obs.on("VendorEvent", self._vendor_event)
        obs.on("__disconnected__", self._lost)
        v = await obs.try_call("GetVersion") or {}
        self.obs_version = v.get("obsVersion", "")
        self._mono_done.clear()
        return True

    async def _lost(self, _data=None):
        self.info = None

    async def _vendor_event(self, d):
        if (d or {}).get("vendorName") != VENDOR:
            return
        ev, data = d.get("eventType"), d.get("eventData") or {}
        name = data.get("action") if ev == "hotkey" else data.get("id") if ev == "action" else None
        if name:
            try:
                await self.action_fn(name)
            except Exception as e:
                self.note(f"OBS {ev} '{name}' didn't work: {e}")

    async def _run(self):
        self.try_install()
        last_probe = 0.0
        while True:
            try:
                if await self._connect():
                    if self.info is None and time.time() - last_probe > 5:
                        last_probe = time.time()
                        self.info = await probe(self.obs)
                        if self.info:
                            self.note(f"OBS plugin connected (v{self.info.get('plugin_version')})")
                    if self.info:
                        await vendor_call(self.obs, "set_status", self.status_fn())
                        for name in [n for n in self.mono_inputs() if n and n not in self._mono_done]:
                            r = await vendor_call(self.obs, "set_mono", {"inputName": name, "mono": True})
                            if r.get("ok"):
                                self._mono_done.add(name)
                                self.note(f"Set “{name}” to mono")
            except Exception:
                self.info = None
            await asyncio.sleep(1.0)
