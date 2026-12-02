"""Multicram - GUEST app. Opens one window; your buddy pastes the invite once, then clicks Connect."""
import asyncio
import json
import os
import socket
import sys
import time

import aiohttp
from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from guest_core import GuestCore, load_config, save_config, QUALITY, ENCODERS  # noqa: E402
from guest_ui import GUEST_HTML  # noqa: E402
from common.obsws import AUDIO_ONLY_KINDS, DESKTOP_AUDIO_KINDS  # noqa: E402
from common.proto import parse_invite, PROTO_VERSION, GUEST_PROFILE  # noqa: E402
from common import obs_sources as OS  # noqa: E402

GUEST_SCENE = "Multicram Guest"               # gameplay + mic + game audio (built by the guide)
GUEST_CAM_SCENE = "Multicram Guest - Facecam"  # only if he adds a cam
SRC = {"game": "Multicram Gameplay", "cam": "Multicram Facecam", "mic": "Multicram Mic",
       "audio": "Multicram Game Audio"}

KIND_LABELS = {"wasapi_input_capture": "mic or line in", "wasapi_output_capture": "desktop audio (includes Discord)",
               "wasapi_process_output_capture": "application audio", "game_capture": "game capture",
               "dshow_input": "video device", "ffmpeg_source": "media", "browser_source": "browser"}
SETUP_KEYS = ("invite", "name", "game_scene", "cam_scene", "mic_input", "game_inputs", "quality", "encoder",
              "guided", "src_game_mode", "src_cam_mode", "src_audio_mode",
              "mute_desktop_audio", "auto_connect")


class GuestServer:
    def __init__(self):
        self.cfg = load_config()
        self.cfg.setdefault("theme", "system")
        self.core = GuestCore(self.cfg)
        self.clients = set()
        self.port = None
        self.shared = None                # app-wide settings (theme) when running inside Multicram
        self.hosting_busy = lambda: False  # set by the app: True while this PC is hosting
        self.probe = {"state": "idle", "msg": ""}  # invite check: idle | checking | ok | fail
        self.core.chat_listeners.append(self._chat_event)

    def setup_ok(self):
        c = self.cfg
        try:
            parse_invite(c["invite"])
        except Exception:
            return False
        if not (c["game_scene"] or c["cam_scene"]):
            return False
        return not (c["game_scene"] and c["game_scene"] == c["cam_scene"])

    def state(self):
        core, c = self.core, self.cfg
        return {
            "theme": (self.shared or c).get("theme", "system"),
            "active": core.active, "busy": core.busy, "error": core.error, "warnings": core.warnings,
            "obs_ok": bool(core.obs and core.obs.is_connected), "obs_status": core.obs_status,
            "obs_fixable": "turned off" in core.obs_status,
            "host_status": core.host_status, "stream_status": core.stream_status, "recording": core.recording,
            "tally": core.tally, "net": core.net,
            "level_db": round(core.det.level_db, 1), "talking": core.det.talking, "threshold_db": core.det.threshold_db,
            "scenes": core.scenes,
            "inputs": [{"name": i["name"], "label": KIND_LABELS.get(i["kind"], i["kind"]),
                        "audio": i["kind"] in AUDIO_ONLY_KINDS or i["kind"] in ("game_capture", "ffmpeg_source")}
                       for i in core.inputs],
            "qualities": list(QUALITY), "encoders": list(ENCODERS),
            "cfg": {k: c[k] for k in SETUP_KEYS}, "setup_ok": self.setup_ok(),
            "hosting": bool(self.hosting_busy()), "multitrack": core.session_multitrack,
            "probe": self.probe, "mic_side": core.mono.state,
            "host_frame_age": round(time.monotonic() - core.host_frame_at, 1) if core.host_frame else None,
            "host_preview_off": core.preview_off,
            "uptime": core.live_uptime(), "host_name": core.host_name, "chat_status": core.chat_status,
            "countdown": max(0, round(core.countdown_until - time.time())) if core.countdown_until else None,
        }

    async def host_frame(self, request):
        f = self.core.host_frame
        if not f:
            return web.Response(status=204)
        return web.Response(body=f, content_type="image/jpeg", headers={"Cache-Control": "no-store"})

    def _chat_event(self, ev):
        for ws in list(self.clients):
            asyncio.create_task(self._send_ws(ws, ev))

    async def _send_ws(self, ws, obj):
        try:
            await ws.send_json(obj)
        except Exception:
            self.clients.discard(ws)

    async def index(self, request):
        return web.Response(text=GUEST_HTML, content_type="text/html")

    async def ws(self, request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        self.clients.add(ws)
        try:
            await ws.send_str(json.dumps(self.state()))
            await ws.send_json({"type": "chat_history", "msgs": self.core.chat[-150:]})
            await ws.send_json({"type": "vchat_history", "msgs": self.core.vchat[-150:]})
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        await self.command(ws, json.loads(msg.data))
                    except Exception as e:
                        self.core.error = f"Something went wrong: {e}"
        finally:
            self.clients.discard(ws)
        return ws

    async def command(self, ws, m):
        cmd, core = m.get("cmd"), self.core
        if cmd == "save":
            ok, msg = self.save(m.get("cfg", {}))
            await ws.send_json({"type": "saved", "ok": ok, "msg": msg})
        elif cmd == "connect":
            if self.hosting_busy():
                core.error = "This PC is hosting right now. Turn hosting off on the Host tab to join someone else's show."
            elif not self.setup_ok():
                core.error = "Finish the Setup tab first: paste the invite code and pick at least one scene."
            else:
                asyncio.create_task(core.connect())
        elif cmd == "disconnect":
            asyncio.create_task(core.disconnect())
        elif cmd == "reload":
            if await core.ensure_obs():
                await core.refresh_lists()
        elif cmd == "chat":
            if not await self.core.send_chat(m.get("text", "")):
                await ws.send_json({"type": "chat_error", "msg": "Connect to the host first to chat."})
        elif cmd == "host_preview":
            await self.core.watch_host(bool(m.get("on")), m.get("fps", 8), m.get("w", 640))
        elif cmd == "guide_source":
            await ws.send_json(await self.guide_source(m.get("role"), m.get("mode", ""), m.get("value")))
        elif cmd == "guide_probe":
            asyncio.create_task(self.probe_host(m.get("invite")))
        elif cmd == "guide_use_own_scenes":
            self.cfg["guided"] = bool(not m.get("on"))
            save_config(self.cfg)
        elif cmd == "fix_obs":
            core.warnings = [core.fix_obs_connection()]
        elif cmd == "theme" and m.get("value") in ("system", "light", "dark"):
            if self.shared is not None:
                self.shared.set("theme", m["value"])
            else:
                self.cfg["theme"] = m["value"]
                save_config(self.cfg)

    # ------------------------------------------------------------ setup guide
    async def canvas(self):
        obs, c = self.core.obs, self.cfg
        cur = (await obs.call("GetProfileList"))["currentProfileName"]
        if cur == GUEST_PROFILE and c.get("base_w"):
            return c["base_w"], c["base_h"]
        vs = await obs.call("GetVideoSettings")
        return vs["baseWidth"], vs["baseHeight"]

    async def guide_source(self, role, mode, value=None):
        """Builds his stuff inside Multicram's own scenes. His existing scenes are never touched."""
        core, c = self.core, self.cfg
        reply = {"type": "guide_items", "role": role, "mode": mode, "items": [], "value": None, "error": ""}
        if self.core.active:
            reply["error"] = "Disconnect first to change your setup."
            return reply
        if not await core.ensure_obs():
            reply["error"] = "Open OBS first."
            return reply
        obs = core.obs
        name = SRC.get(role)
        try:
            if mode in ("none", ""):
                if name:
                    await OS.remove_input(obs, name)
                if role == "cam":
                    if GUEST_CAM_SCENE in await obs.scene_names():
                        await obs.call("RemoveScene", {"sceneName": GUEST_CAM_SCENE})
                    c["cam_scene"] = ""
                elif role == "game":
                    c["game_scene"] = ""
                elif role == "audio":
                    c["game_inputs"] = []
                elif role == "mic":
                    c["mic_input"] = ""
                c[f"src_{role}_mode"] = "none" if role in ("game", "cam", "audio") else ""
            else:
                w, h = await self.canvas()
                scene = GUEST_CAM_SCENE if role == "cam" else GUEST_SCENE
                res = await OS.setup_role(obs, scene, name, mode, value, canvas=(w, h))
                reply.update(items=res["items"], value=res["value"])
                if role == "game":
                    c["game_scene"] = GUEST_SCENE
                elif role == "cam":
                    c["cam_scene"] = GUEST_CAM_SCENE
                elif role == "mic":
                    c["mic_input"] = name
                elif role == "audio":
                    c["game_inputs"] = [name]
                if role in ("game", "cam", "audio"):
                    c[f"src_{role}_mode"] = mode
            c["guided"] = True
            await self.sync_audio_items()
            save_config(c)
            await core.refresh_lists()
        except Exception as e:
            reply["error"] = f"OBS said no: {e}"
        return reply

    async def sync_audio_items(self):
        """Mic and game audio must sit in whichever Multicram scene is actually sent."""
        obs = self.core.obs
        names = [i["inputName"] for i in await obs.input_list()]
        scenes = await obs.scene_names()
        for role in ("mic", "audio"):
            if SRC[role] not in names:
                continue
            for sc in (GUEST_SCENE, GUEST_CAM_SCENE):
                if sc in scenes:
                    await obs.ensure_scene_item(sc, SRC[role])

    async def probe_host(self, invite=None):
        """Checks the invite: can we reach the host's Multicram and does it accept this code?"""
        self.probe = {"state": "checking", "msg": ""}
        try:
            inv = parse_invite(invite or self.cfg["invite"])
        except Exception as e:
            self.probe = {"state": "fail", "msg": str(e)}
            return
        url = f"ws://{inv['host']}:{inv['control_port']}/multicram"
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
                async with s.ws_connect(url) as ws:
                    await ws.send_json({"type": "hello", "probe": True, "token": inv["token"],
                                        "version": PROTO_VERSION, "name": self.cfg["name"]})
                    msg = await ws.receive_json(timeout=6)
            if msg.get("type") == "welcome":
                self.probe = {"state": "ok", "msg": f"Found the host at {inv['host']}."}
            else:
                self.probe = {"state": "fail", "msg": msg.get("message", "The host refused this code.")}
        except Exception:
            self.probe = {"state": "fail", "msg": (f"Can't reach the host at {inv['host']} yet. They need Multicram "
                                                   f"open with hosting started, and TCP port {inv['control_port']} "
                                                   "forwarded to their PC.")}

    def save(self, new):
        c = self.cfg
        inv = str(new.get("invite", "")).strip()
        if inv:
            try:
                parse_invite(inv)
            except Exception as e:
                return False, str(e)
        if new.get("game_scene") and new.get("game_scene") == new.get("cam_scene"):
            return False, "Gameplay and facecam need to be two different scenes (or set one to None)."
        for k in SETUP_KEYS:
            if k in new:
                c[k] = new[k]
        c["invite"] = inv
        if not c["name"]:
            c["name"] = socket.gethostname()
        save_config(c)
        desk = [n for n in c["game_inputs"]
                if any(i["name"] == n and i["kind"] in DESKTOP_AUDIO_KINDS for i in self.core.inputs)]
        if desk:
            return True, (f"Saved. Heads up: '{desk[0]}' captures Discord too, so the host will hear an echo of "
                          "themselves. Application Audio Capture of the game is better.")
        return True, "Saved." if self.setup_ok() else "Saved. Still needed: the invite code and at least one scene."

    async def push_loop(self):
        while True:
            await asyncio.sleep(0.1)
            if not self.clients:
                continue
            payload = json.dumps(self.state())
            for ws in list(self.clients):
                try:
                    await ws.send_str(payload)
                except Exception:
                    self.clients.discard(ws)

    async def auto_connect(self):
        if not (self.cfg.get("auto_connect") and self.setup_ok()):
            return
        for _ in range(600):  # wait up to 30 min for OBS to open
            if self.hosting_busy():
                return
            if self.core.obs and self.core.obs.is_connected:
                await asyncio.sleep(1)
                await self.core.connect()
                return
            await asyncio.sleep(3)

    def add_routes(self, app, prefix="/guest"):
        app.router.add_get(prefix, lambda r: web.HTTPFound(prefix + "/"))
        app.router.add_get(prefix + "/", self.index)
        app.router.add_get(prefix + "/ws", self.ws)
        app.router.add_get(prefix + "/host_frame", self.host_frame)

    def start_background(self):
        asyncio.create_task(self.push_loop())
        asyncio.create_task(self.core.recover_if_needed())
        asyncio.create_task(self.core.watch_obs())
        asyncio.create_task(self.auto_connect())

    async def start(self, port=0):
        """Standalone guest server (used by dev screenshots)."""
        app = web.Application()
        self.add_routes(app, "/guest")
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", port)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]
        self.start_background()
        return f"http://127.0.0.1:{self.port}/guest/"
