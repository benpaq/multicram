"""Multicram - HOST side.

Runs next to your OBS. Receives the guest's SRT feed, builds the multicam
scene, does speaker-based switching inside ONE scene, serves the control dock,
and talks to the guest app (tally, ISO record, remote volumes).
"""
import asyncio
import base64
import hmac
import json
import os
import sys
import time

import aiohttp
from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from common.obsws import (OBSClient, read_local_obs_ws_config, enable_local_obs_ws, SUB_ALL_LOW,
                          SUB_INPUT_VOLUME_METERS, AUDIO_ONLY_KINDS)
from common.proto import (DEFAULT_SRT_PORT, DEFAULT_CONTROL_PORT, DEFAULT_DOCK_PORT, PROTO_VERSION,
                          TalkDetector, MonoCheck, make_invite, new_secret, srt_url, peak_db_from_meter)
from common.switcher import Switcher
from host.host_ui import HOST_HTML
from host.splitter import Splitter, PORT_FEED, PORT_GAME, local_udp
from common import obs_sources as OS
from common.livechat import ChatHub

FEED_INPUT = "Multicram Guest Feed"
SCENE_GUEST_GAME = "Multicram Guest Gameplay"
SCENE_GUEST_CAM = "Multicram Guest Cam"
SCENE_MULTICAM = "Multicram Live"
DEFAULT_LAYOUTS = {
    "host": "Multicram Layout - Host",
    "guest": "Multicram Layout - Guest",
    "both": "Multicram Layout - Both",
    "idle": "Multicram Layout - Gameplay",
}
DELAY_FILTER = "Multicram Delay"
LAYOUT_STYLES = {  # style id: (label, [(who, box)]); box in canvas fractions x, y, w, h
    "me":         ("You, full screen", [("me", (0, 0, 1, 1))]),
    "guest":      ("Guest, full screen (cam, or gameplay if no cam)", [("guest", (0, 0, 1, 1))]),
    "guest_game": ("Guest gameplay, full screen", [("guest_game", (0, 0, 1, 1))]),
    "side":       ("Side by side: you | guest gameplay", [("me", (0, .25, .5, .5)), ("guest_game", (.5, .25, .5, .5))]),
    "side_cam":   ("Side by side: you | guest cam", [("me", (0, .25, .5, .5)), ("guest", (.5, .25, .5, .5))]),
    "me_big":     ("You big, guest in the corner", [("me", (0, 0, 1, 1)), ("guest", (.70, .68, .28, .28))]),
    "guest_big":  ("Guest big, you in the corner", [("guest_game", (0, 0, 1, 1)), ("me", (.70, .68, .28, .28))]),
    "custom":     ("Leave as is (I arrange it in OBS)", []),
}
DEFAULT_STYLES = {"host": "me", "guest": "guest", "both": "side", "idle": "side"}
BACKDROP = "Multicram Backdrop"            # solid black under every layout so stacked layouts never show through
GAME_INPUT = "Multicram Guest Game Audio"  # only used with separate audio layers
HOST_SCENE = "Multicram Host"              # built by the host setup guide: your gameplay (+ cam)
HOST_SRC = {"game": "Multicram Host Gameplay", "cam": "Multicram Host Facecam", "mic": "Multicram Host Mic",
            "audio": "Multicram Host Game Audio"}


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return HERE


CONFIG_PATH = os.path.join(app_dir(), "multicram_host.json")

DEFAULT_CONFIG = {
    "obs_host": "127.0.0.1", "obs_port": None, "obs_password": None,
    "public_host": "",
    "srt_port": DEFAULT_SRT_PORT, "control_port": DEFAULT_CONTROL_PORT, "dock_port": DEFAULT_DOCK_PORT,
    "token": "", "passphrase": "", "latency_ms": 300,
    "host_mic": "", "host_threshold_db": -38.0, "guest_threshold_db": -38.0,
    "hold_ms": 1500, "both_min_ms": 900, "idle_ms": 5000,
    "guest_av_delay_ms": 450, "host_switch_delay_ms": 0,
    "layouts": dict(DEFAULT_LAYOUTS),
    "guest_live_layouts": ["guest", "both"],
    "auto": True,
    "iso_with_stream": True, "record_host_too": False,
    "delay_sources": [], "host_delay_ms": 0,
    "theme": "system",
    "preview_fps": 8,
    "hosting_enabled": False,
    "audio_layers": True,
    "guide_done": False, "ports_ok": False, "invite_copied": False, "layouts_built": False,
    "src_game_mode": "", "src_cam_mode": "none", "src_audio_mode": "",
    "layout_styles": dict(DEFAULT_STYLES),
    "layout_sigs": {},            # what each layout looked like when Multicram last built it
    "share_preview": True,
    "host_name": "Host", "chat_youtube": "", "chat_twitch": "", "chat_sound": True,
    "countdown_secs": 10,
    "auto_delay": True,           # line both sides up from the measured ping
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        cfg.update({k: v for k, v in saved.items() if k in cfg})
        cfg["layouts"] = {**DEFAULT_LAYOUTS, **saved.get("layouts", {})}
        cfg["layout_styles"] = {**DEFAULT_STYLES, **saved.get("layout_styles", {})}
        cfg["layout_sigs"] = dict(saved.get("layout_sigs", {}))
    except (OSError, ValueError):
        pass
    if not cfg["token"]:
        cfg["token"] = new_secret(18)
    if not cfg["passphrase"]:
        cfg["passphrase"] = new_secret(18)
    return cfg


def save_config(cfg):
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_PATH)


def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


class HostApp:
    def __init__(self, cfg):
        self.cfg = cfg
        self.obs = None
        self.obs_status = "hosting is off"
        self.canvas = (1920, 1080)
        self.feed_size = None              # (w, h) reported by guest
        self.feed_layers = ["game", "cam"]  # which of his scenes he sends, left to right
        self.layout_items = {}             # key -> sceneItemId in SCENE_MULTICAM
        self.visible_layout = None
        self.program_scene = ""
        self.streaming = False
        self.recording = False
        self.inputs = []
        self.feed_state = "unknown"
        self.host_det = TalkDetector(cfg["host_threshold_db"])
        self.switcher = self._make_switcher()
        self.switcher.auto = cfg["auto"]
        self.guest_ws = None
        self.guest_info = {}
        self.guest_stats = {}
        self.guest_level = -100.0
        self.guest_talking = False
        self.rtt_ms = None
        self.dock_clients = set()
        self.messages = []
        self._switch_lock = asyncio.Lock()
        self._feed_bad_since = None
        self._last_tally = None
        self._preview_cache = {}
        self.enabled = False
        self.shared = None            # app-wide settings (theme) when running inside Multicram
        self.guest_busy = lambda: False  # set by the app: True while this PC is a connected guest
        self._tasks = []
        self._control_runner = None
        self.public_ensure = None      # set by the Multicram app (shared public port)
        self.splitter = Splitter(app_dir(), self.note)
        self.obs_seen = False
        self.host_mono = MonoCheck()
        self._guest_preview = None     # {"fps", "w"} while the guest's window wants to see the stream
        self.chat = []                 # private host <-> guest messages
        self.hub = ChatHub(on_message=self.on_viewer_message, note=self.note)
        self.stream_started = None     # wall clock, while live
        self.countdown_until = None
        self._countdown_task = None
        self.rtt_avg = None
        self.delay_pending = False
        self._preview_task = None

    def _make_switcher(self):
        c = self.cfg
        enabled = [k for k, v in c["layouts"].items() if v]
        return Switcher(c["hold_ms"], c["both_min_ms"], c["idle_ms"], c["guest_av_delay_ms"],
                        c["host_switch_delay_ms"], enabled)

    def note(self, msg):
        log(msg)
        self.messages = (self.messages + [time.strftime("%H:%M:%S ") + msg])[-8:]

    # ------------------------------------------------------------ invite
    def invite(self):
        c = self.cfg
        host = c["public_host"] or "YOUR-PUBLIC-IP"
        return make_invite(host, c["srt_port"], c["control_port"], c["token"], c["passphrase"], c["latency_ms"])

    async def detect_public_ip(self):
        if self.cfg["public_host"]:
            return
        for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
                    async with s.get(url) as r:
                        ip = (await r.text()).strip()
                        if ip and len(ip) < 64:
                            self.cfg["public_host"] = ip
                            save_config(self.cfg)
                            self.note(f"Public IP detected: {ip}")
                            return
            except Exception:
                continue
        self.note("Couldn't detect public IP - type it (or a DDNS name) in the dock")

    # ------------------------------------------------------------ OBS
    async def obs_loop(self):
        while True:
            c = self.cfg
            port, pw = c["obs_port"], c["obs_password"]
            if port is None or pw is None:
                local = read_local_obs_ws_config()
                if local:
                    port = port or local["port"]
                    pw = local["password"] if pw is None else pw
                    if not local["enabled"]:
                        self.obs_status = "OBS websocket is off: Tools > WebSocket Server Settings > Enable"
            obs = OBSClient(c["obs_host"], port or 4455, pw or "",
                            subs=SUB_ALL_LOW | SUB_INPUT_VOLUME_METERS, name="host-obs")
            try:
                await obs.connect()
            except Exception as e:
                if "websocket is off" not in self.obs_status:
                    self.obs_status = f"waiting for OBS ({type(e).__name__})"
                await obs.close()
                await asyncio.sleep(3)
                continue
            self.obs = obs
            self.obs_status = "connected"
            self.note("Connected to OBS")
            disconnected = asyncio.Event()
            obs.on("__disconnected__", lambda d: disconnected.set())
            obs.on("InputVolumeMeters", self.on_meters)
            obs.on("CurrentProgramSceneChanged", self.on_program_scene)
            obs.on("StreamStateChanged", self.on_stream_state)
            obs.on("RecordStateChanged", self.on_record_state)
            obs.on("SceneItemEnableStateChanged", self.on_item_enabled)
            obs.on("SceneItemListReindexed", self.on_reindexed)
            try:
                await self.setup_obs()
            except Exception as e:
                self.note(f"Setup error: {e}")
            await disconnected.wait()
            self.obs = None
            self.obs_status = "OBS closed - waiting"
            self.note("Lost OBS connection")
            await obs.close()
            await asyncio.sleep(2)

    async def setup_obs(self):
        """Idempotent: creates/repairs everything Multicram needs inside your OBS."""
        obs, c = self.obs, self.cfg
        vs = await obs.call("GetVideoSettings")
        self.canvas = (vs["baseWidth"], vs["baseHeight"])
        cw, ch = self.canvas

        if not c["host_mic"]:
            sp = await obs.call("GetSpecialInputs")
            c["host_mic"] = sp.get("mic1") or ""
            save_config(c)

        # 1. the guest feed media source. Single-mix mode: OBS listens for SRT itself.
        #    Audio-layers mode: the FFmpeg splitter listens and hands OBS video+mic on a local port.
        layers = c["audio_layers"]
        feed_url = (local_udp(PORT_FEED) if layers else
                    srt_url("0.0.0.0", c["srt_port"], "listener", c["passphrase"], c["latency_ms"], "timeout=5000000"))
        feed_settings = {
            "is_local_file": False,
            "input": feed_url,
            "input_format": "mpegts",
            "buffering_mb": 1,
            "hw_decode": True,
            "close_when_inactive": False,   # never drop the connection
            "restart_on_activate": False,   # never restart when shown -> no blank frame
            "clear_on_media_end": False,    # hold last frame instead of going transparent
            "reconnect_delay_sec": 1,
            "speed_percent": 100,
        }
        await obs.ensure_scene(SCENE_GUEST_GAME)
        await obs.ensure_scene(SCENE_GUEST_CAM)
        names = [i["inputName"] for i in await obs.input_list()]
        if FEED_INPUT not in names:
            await obs.call("CreateInput", {"sceneName": SCENE_GUEST_GAME, "inputName": FEED_INPUT,
                                           "inputKind": "ffmpeg_source", "inputSettings": feed_settings,
                                           "sceneItemEnabled": True})
            self.note("Created guest feed source")
        else:
            await obs.call("SetInputSettings", {"inputName": FEED_INPUT, "inputSettings": feed_settings,
                                                "overlay": True})
        await obs.try_call("SetInputAudioMonitorType", {"inputName": FEED_INPUT,
                                                         "monitorType": "OBS_MONITORING_TYPE_NONE"})
        await self.apply_crops()
        await obs.ensure_scene(SCENE_MULTICAM)
        game_settings = dict(feed_settings, input=local_udp(PORT_GAME) if layers else "", hw_decode=False)
        if GAME_INPUT not in names:
            if layers:
                await obs.call("CreateInput", {"sceneName": SCENE_MULTICAM, "inputName": GAME_INPUT,
                                               "inputKind": "ffmpeg_source", "inputSettings": game_settings,
                                               "sceneItemEnabled": True})
                self.note("Created the guest game audio source")
        else:
            await obs.call("SetInputSettings", {"inputName": GAME_INPUT, "inputSettings": game_settings,
                                                "overlay": True})

        # 2. layout scenes (created with sensible defaults only the first time)
        existing = await obs.scene_names()
        for key, scene in c["layouts"].items():
            if not scene or scene in existing:
                continue
            await obs.call("CreateScene", {"sceneName": scene})
            if key in ("guest", "idle"):
                src = SCENE_GUEST_CAM if key == "guest" else SCENE_GUEST_GAME
                sid = await obs.ensure_scene_item(scene, src)
                await obs.set_transform(scene, sid, positionX=0, positionY=0, alignment=5,
                                        boundsType="OBS_BOUNDS_SCALE_INNER", boundsWidth=cw,
                                        boundsHeight=ch, boundsAlignment=0)
            elif key == "both":
                sid = await obs.ensure_scene_item(scene, SCENE_GUEST_CAM)
                await obs.set_transform(scene, sid, positionX=cw // 2, positionY=0, alignment=5,
                                        boundsType="OBS_BOUNDS_SCALE_INNER", boundsWidth=cw // 2,
                                        boundsHeight=ch, boundsAlignment=0)
            self.note(f"Created layout scene '{scene}' - add your own cam/game to it")
            self._fresh_layouts = getattr(self, "_fresh_layouts", set()) | {key}

        for scene in [v for v in c["layouts"].values() if v]:
            await self.ensure_backdrop(scene)
        for key in getattr(self, "_fresh_layouts", set()):
            await self.remember_layout(key)
        self._fresh_layouts = set()

        # 3. the one multicam scene
        if GAME_INPUT in [i["inputName"] for i in await obs.input_list()]:
            gk = await obs.ensure_scene_item(SCENE_MULTICAM, GAME_INPUT)
            await obs.set_transform(SCENE_MULTICAM, gk, positionX=-4000, positionY=-4000, alignment=5)
            await obs.try_call("SetSceneItemLocked", {"sceneName": SCENE_MULTICAM, "sceneItemId": gk,
                                                      "sceneItemLocked": True})
            await obs.try_call("SetSceneItemEnabled", {"sceneName": SCENE_MULTICAM, "sceneItemId": gk,
                                                       "sceneItemEnabled": layers})
            await obs.try_call("SetInputAudioMonitorType", {"inputName": GAME_INPUT,
                                                             "monitorType": "OBS_MONITORING_TYPE_NONE"})
        keep = await obs.ensure_scene_item(SCENE_MULTICAM, FEED_INPUT)
        # off-canvas but enabled: keeps his feed decoding + his AUDIO in the stream
        await obs.set_transform(SCENE_MULTICAM, keep, positionX=-4000, positionY=-4000, alignment=5,
                                boundsType="OBS_BOUNDS_STRETCH", boundsWidth=16, boundsHeight=9,
                                cropLeft=0, cropRight=0)
        await obs.try_call("SetSceneItemLocked", {"sceneName": SCENE_MULTICAM, "sceneItemId": keep,
                                                  "sceneItemLocked": True})
        await obs.try_call("SetSceneItemEnabled", {"sceneName": SCENE_MULTICAM, "sceneItemId": keep,
                                                   "sceneItemEnabled": True})
        self.layout_items = {}
        for key, scene in c["layouts"].items():
            if not scene:
                continue
            sid = await obs.scene_item_id(SCENE_MULTICAM, scene)
            if sid is None:
                sid = (await obs.call("CreateSceneItem", {"sceneName": SCENE_MULTICAM, "sourceName": scene,
                                                          "sceneItemEnabled": True}))["sceneItemId"]
                await obs.set_transform(SCENE_MULTICAM, sid, positionX=0, positionY=0, alignment=5,
                                        boundsType="OBS_BOUNDS_NONE", scaleX=1.0, scaleY=1.0)
            self.layout_items[key] = sid
        await self.read_visible_layout()
        if self.visible_layout is None and "idle" in self.layout_items:
            await self.show_layout("idle")

        # 4. keep sources warm so nothing restarts when it becomes visible
        await self.keep_sources_warm()

        # 5. state
        self.program_scene = (await obs.call("GetCurrentProgramScene")).get("currentProgramSceneName", "")
        self.streaming = (await obs.call("GetStreamStatus")).get("outputActive", False)
        self.recording = (await obs.call("GetRecordStatus")).get("outputActive", False)
        await self.refresh_inputs()
        if self.cfg["host_delay_ms"] and self.cfg["delay_sources"]:
            await self.apply_host_delay()
        if self.program_scene != SCENE_MULTICAM:
            self.note(f"Tip: put '{SCENE_MULTICAM}' on Program - it's the only scene you go live with")
        self.note("OBS setup OK")

    async def apply_crops(self):
        """Split his feed into Guest Gameplay + Guest Cam. If he only sends one layer
        (no facecam, or no gameplay), both scenes show that layer so no layout goes blank."""
        if not self.obs:
            return
        cw, ch = self.canvas
        layers = self.feed_layers
        fw, fh = self.feed_size or (cw * len(layers), ch)
        if len(layers) == 2:
            half = fw // 2
            crops = {SCENE_GUEST_GAME: (0, fw - half), SCENE_GUEST_CAM: (half, 0)}
        else:
            crops = {SCENE_GUEST_GAME: (0, 0), SCENE_GUEST_CAM: (0, 0)}
        for scene, (crop_l, crop_r) in crops.items():
            sid = await self.obs.ensure_scene_item(scene, FEED_INPUT)
            await self.obs.set_transform(scene, sid, positionX=0, positionY=0, alignment=5,
                                         cropLeft=crop_l, cropRight=crop_r, cropTop=0, cropBottom=0,
                                         boundsType="OBS_BOUNDS_SCALE_INNER", boundsWidth=cw,
                                         boundsHeight=ch, boundsAlignment=0)

    async def keep_sources_warm(self):
        changed = []
        for inp in await self.obs.input_list():
            kind, name = inp.get("unversionedInputKind") or inp.get("inputKind", ""), inp["inputName"]
            patch = None
            if kind == "dshow_input":
                s = (await self.obs.call("GetInputSettings", {"inputName": name})).get("inputSettings", {})
                if s.get("deactivate_when_not_showing", False):
                    patch = {"deactivate_when_not_showing": False}
            elif kind == "browser_source":
                s = (await self.obs.call("GetInputSettings", {"inputName": name})).get("inputSettings", {})
                if s.get("shutdown", False) or s.get("restart_when_active", False):
                    patch = {"shutdown": False, "restart_when_active": False}
            elif kind == "ffmpeg_source" and name != FEED_INPUT:
                s = (await self.obs.call("GetInputSettings", {"inputName": name})).get("inputSettings", {})
                if not s.get("is_local_file", True) and s.get("close_when_inactive", False):
                    patch = {"close_when_inactive": False}
            if patch:
                await self.obs.try_call("SetInputSettings", {"inputName": name, "inputSettings": patch,
                                                             "overlay": True})
                changed.append(name)
        if changed:
            self.note("Kept warm (no restart on show): " + ", ".join(changed))

    async def refresh_inputs(self):
        if self.obs:
            self.inputs = [{"name": i["inputName"], "kind": i.get("unversionedInputKind") or i.get("inputKind")}
                           for i in await self.obs.input_list() if i["inputName"] != FEED_INPUT]

    async def read_visible_layout(self):
        """All layouts stay ON and stacked; the top one is what's on screen.
        Keeping them on means nothing ever (re)activates during a switch, so no black frames."""
        items = (await self.obs.call("GetSceneItemList", {"sceneName": SCENE_MULTICAM})).get("sceneItems", [])
        by_id = {it["sceneItemId"]: it for it in items}
        fixes = [("SetSceneItemEnabled", {"sceneName": SCENE_MULTICAM, "sceneItemId": sid, "sceneItemEnabled": True})
                 for sid in self.layout_items.values() if sid in by_id and not by_id[sid]["sceneItemEnabled"]]
        if fixes:
            self._expect_toggles = time.monotonic()
            await self.obs.call_batch(fixes)
        present = [k for k, sid in self.layout_items.items() if sid in by_id]
        top = max(present, key=lambda k: by_id[self.layout_items[k]]["sceneItemIndex"]) if present else None
        self.visible_layout = top
        self.switcher.current = top
        return by_id

    async def show_layout(self, key):
        """One request: move that layout to the top of the stack. It's already live underneath,
        so the very next frame shows it - no gap, no restart, no black frame."""
        if not self.obs or key not in self.layout_items:
            return
        async with self._switch_lock:
            items = (await self.obs.call("GetSceneItemList", {"sceneName": SCENE_MULTICAM})).get("sceneItems", [])
            by_id = {it["sceneItemId"]: it for it in items}
            new_id = self.layout_items[key]
            layout_idx = [by_id[s]["sceneItemIndex"] for s in self.layout_items.values() if s in by_id]
            if not layout_idx or new_id not in by_id:
                return
            if by_id[new_id]["sceneItemIndex"] != max(layout_idx):
                self._expect_toggles = time.monotonic()
                await self.obs.call("SetSceneItemIndex", {"sceneName": SCENE_MULTICAM, "sceneItemId": new_id,
                                                          "sceneItemIndex": max(layout_idx)})
            if not by_id[new_id]["sceneItemEnabled"]:
                await self.obs.call("SetSceneItemEnabled", {"sceneName": SCENE_MULTICAM, "sceneItemId": new_id,
                                                            "sceneItemEnabled": True})
            self.visible_layout = key
        await self.send_tally()

    async def ensure_backdrop(self, scene):
        """Solid black at the bottom of a layout scene."""
        obs = self.obs
        cw, ch = self.canvas
        names = [i["inputName"] for i in await obs.input_list()]
        settings = {"color": 0xFF000000, "width": cw, "height": ch}
        if BACKDROP not in names:
            await obs.call("CreateInput", {"sceneName": scene, "inputName": BACKDROP, "inputKind": "color_source_v3",
                                           "inputSettings": settings, "sceneItemEnabled": True})
        else:
            await obs.call("SetInputSettings", {"inputName": BACKDROP, "inputSettings": settings, "overlay": True})
        sid = await obs.ensure_scene_item(scene, BACKDROP)
        await obs.set_transform(scene, sid, positionX=0, positionY=0, alignment=5, boundsType="OBS_BOUNDS_NONE",
                                scaleX=1.0, scaleY=1.0)
        await obs.try_call("SetSceneItemIndex", {"sceneName": scene, "sceneItemId": sid, "sceneItemIndex": 0})
        await obs.try_call("SetSceneItemLocked", {"sceneName": scene, "sceneItemId": sid, "sceneItemLocked": True})
        await obs.try_call("SetSceneItemEnabled", {"sceneName": scene, "sceneItemId": sid, "sceneItemEnabled": True})

    # ------------------------------------------------------------ OBS events
    def on_meters(self, data):
        mic = self.cfg["host_mic"]
        for inp in data.get("inputs", []):
            if inp.get("inputName") == mic:
                self.host_mono.feed(inp.get("inputLevelsMul"))
                if self.host_det.feed(peak_db_from_meter(inp.get("inputLevelsMul"))):
                    self.switcher.set_host(self.host_det.talking)
                break

    async def on_program_scene(self, data):
        self.program_scene = data.get("sceneName", "")
        await self.send_tally()

    async def on_stream_state(self, data):
        st = data.get("outputState", "")
        if st == "OBS_WEBSOCKET_OUTPUT_STARTED":
            self.streaming = True
            self.stream_started = time.time()
            self.note("Stream started")
            if self.cfg["iso_with_stream"]:
                await self.iso_record("start")
        elif st == "OBS_WEBSOCKET_OUTPUT_STOPPED":
            self.streaming = False
            self.stream_started = None
            self.note("Stream stopped")
            if self.delay_pending and self.cfg["auto_delay"] and self.suggested_delay():
                self.cfg["host_delay_ms"] = min(500, self.suggested_delay())
                save_config(self.cfg)
                await self.apply_host_delay()
            if self.cfg["iso_with_stream"]:
                await self.iso_record("stop")
        await self.send_tally()

    def on_record_state(self, data):
        self.recording = bool(data.get("outputActive"))

    def on_item_enabled(self, data):
        if data.get("sceneName") != SCENE_MULTICAM or data.get("sceneItemEnabled"):
            return
        if data.get("sceneItemId") in self.layout_items.values():
            # layouts must stay on (that's what keeps switches gap-free); switch with the Camera keys instead
            self.note("Layouts stay switched on in Multicram Live. Use the Camera buttons to switch.")
            asyncio.create_task(self.obs.try_call("SetSceneItemEnabled", {
                "sceneName": SCENE_MULTICAM, "sceneItemId": data["sceneItemId"], "sceneItemEnabled": True}))

    async def on_reindexed(self, data):
        if data.get("sceneName") != SCENE_MULTICAM or time.monotonic() - getattr(self, "_expect_toggles", 0) < 0.5:
            return
        # someone dragged a layout to the top in OBS: treat it as a manual switch
        idx = {it["sceneItemId"]: it["sceneItemIndex"] for it in data.get("sceneItems", [])}
        present = [k for k, sid in self.layout_items.items() if sid in idx]
        if present:
            top = max(present, key=lambda k: idx[self.layout_items[k]])
            if top != self.visible_layout:
                self.visible_layout = top
                self.switcher.note_external(top)
                await self.send_tally()

    # ------------------------------------------------------------ switching loop
    async def switch_loop(self):
        while True:
            await asyncio.sleep(0.025)
            try:
                key = self.switcher.tick()
                if key and self.obs and key != self.visible_layout:
                    await self.show_layout(key)
            except Exception as e:
                self.note(f"Switch error: {e}")
                await asyncio.sleep(1)

    async def watchdog_loop(self):
        """Restart the guest feed if he's streaming but we're not getting frames."""
        n = 0
        while True:
            await asyncio.sleep(2)
            n += 1
            if n % 5 == 0 and self.obs:
                try:
                    await self.protect_edited_layouts()
                except Exception:
                    pass
            if not self.obs:
                continue
            try:
                st = await self.obs.call("GetMediaInputStatus", {"inputName": FEED_INPUT})
                self.feed_state = st.get("mediaState", "unknown").replace("OBS_MEDIA_STATE_", "").lower()
                self.splitter.mark_receiving(self.feed_state == "playing")
            except Exception:
                self.feed_state = "unknown"
                continue
            guest_streaming = bool(self.guest_ws and self.guest_stats.get("streaming"))
            if guest_streaming and self.feed_state not in ("playing", "opening", "buffering"):
                self._feed_bad_since = self._feed_bad_since or time.monotonic()
                if time.monotonic() - self._feed_bad_since > 6:
                    self.note("Guest feed stalled - restarting it")
                    await self.obs.try_call("TriggerMediaInputAction", {
                        "inputName": FEED_INPUT, "mediaAction": "OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART"})
                    self._feed_bad_since = time.monotonic()
            else:
                self._feed_bad_since = None

    # ------------------------------------------------------------ guest control channel
    async def guest_handler(self, request):
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1 << 20)
        await ws.prepare(request)
        if not self.enabled:
            await ws.send_json({"type": "error", "message": "The host isn't hosting a live show right now."})
            await ws.close()
            return ws
        try:
            hello = await asyncio.wait_for(ws.receive_json(), 5)
        except Exception:
            await ws.close()
            return ws
        if hello.get("type") != "hello" or not hmac.compare_digest(str(hello.get("token", "")), self.cfg["token"]):
            await ws.send_json({"type": "error", "message": "Bad invite code - ask the host for a new one"})
            await ws.close()
            self.note(f"Rejected a connection from {request.remote}")
            return ws
        if hello.get("probe"):  # the guest's setup guide checking its invite code
            await ws.send_json({"type": "welcome", "version": PROTO_VERSION, "probe": True})
            await ws.close()
            return ws
        if self.guest_ws is not None and not self.guest_ws.closed:
            await self.guest_ws.close()
        self.guest_ws = ws
        self.guest_info = {"name": hello.get("name", "guest"), "remote": request.remote}
        if hello.get("feed"):
            await self.set_feed(hello["feed"])
        self.note(f"Guest '{self.guest_info['name']}' connected from {request.remote}")
        await ws.send_json({"type": "welcome", "version": PROTO_VERSION,
                            "config": {"threshold_db": self.cfg["guest_threshold_db"],
                                       "audio_layers": bool(self.cfg["audio_layers"])}})
        self._last_tally = None
        await self.send_tally()
        await ws.send_json({"type": "chat_history", "msgs": self.chat[-150:]})
        await ws.send_json({"type": "vchat_history", "msgs": self.hub.messages[-150:]})
        if self.countdown_until:
            await ws.send_json({"type": "countdown", "secs": max(0, round(self.countdown_until - time.time()))})
        if self.streaming and self.cfg["iso_with_stream"] and not self.cfg["audio_layers"]:
            await self.send_guest({"type": "record", "action": "start"})
        try:
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                t = m.get("type")
                if t == "talk":
                    self.guest_talking = bool(m.get("talking"))
                    self.switcher.set_guest(self.guest_talking)
                elif t == "level":
                    self.guest_level = float(m.get("db", -100))
                elif t == "stats":
                    self.guest_stats = m
                elif t == "pong":
                    self.rtt_ms = round((time.monotonic() - float(m.get("t", 0))) * 1000)
                    self.rtt_avg = self.rtt_ms if self.rtt_avg is None else 0.8 * self.rtt_avg + 0.2 * self.rtt_ms
                elif t == "chat":
                    await self.add_chat("guest", self.guest_info.get("name", "Guest"), m.get("text", ""))
                elif t == "preview_sub":
                    self._guest_preview = ({"fps": max(1, min(10, int(m.get("fps", 8)))),
                                            "w": max(320, min(960, int(m.get("w", 640))))} if m.get("on") else None)
                    if self._guest_preview and (self._preview_task is None or self._preview_task.done()):
                        self._preview_task = asyncio.create_task(self.guest_preview_loop(ws))
                elif t == "feed" and m.get("w"):
                    await self.set_feed(m)
        except Exception as e:
            self.note(f"Guest link error: {e!r}")
        finally:
            if self.guest_ws is ws:
                self._guest_preview = None
                self.rtt_avg = None
                self.guest_ws = None
                self.guest_talking = False
                self.switcher.set_guest(False)
                self.guest_stats = {}
                self.note("Guest disconnected")
        return ws

    async def set_feed(self, fs):
        """Guest told us its feed size and which scenes it carries."""
        if not (fs.get("w") and fs.get("h")):
            return
        self.feed_size = (int(fs["w"]), int(fs["h"]))
        layers = [x for x in fs.get("layers") or ["game", "cam"] if x in ("game", "cam")]
        self.feed_layers = layers or ["game", "cam"]
        what = {("game", "cam"): "gameplay + facecam", ("game",): "gameplay only (no facecam)",
                ("cam",): "facecam only (no gameplay)"}.get(tuple(self.feed_layers), "")
        self.note(f"Guest is sending {what}" + (" with separate mic/game audio" if self.cfg["audio_layers"] else ""))
        try:
            await self.apply_crops()
        except Exception as e:
            self.note(f"Crop update failed: {e}")

    # ------------------------------------------------------------ chat + stream QoL
    def uptime(self):
        return int(time.time() - self.stream_started) if self.streaming and self.stream_started else None

    async def broadcast_dock(self, obj):
        for ws in list(self.dock_clients):
            try:
                await ws.send_json(obj)
            except Exception:
                self.dock_clients.discard(ws)

    async def add_chat(self, who, name, text):
        text = str(text).strip()[:500]
        if not text:
            return
        msg = {"id": f"c{time.time_ns()}", "from": who, "name": name, "text": text, "ts": int(time.time() * 1000)}
        self.chat = (self.chat + [msg])[-300:]
        await self.broadcast_dock({"type": "chat", "msg": msg})
        await self.send_guest({"type": "chat", "msg": msg})

    def on_viewer_message(self, m):
        asyncio.create_task(self.broadcast_dock({"type": "vchat", "msg": m}))
        asyncio.create_task(self.send_guest({"type": "vchat", "msg": m}))

    def configure_chat(self):
        if self.enabled:
            self.hub.configure(self.cfg["chat_youtube"], self.cfg["chat_twitch"])

    async def start_countdown(self, secs, go_live):
        self.countdown_until = time.time() + secs
        await self.send_guest({"type": "countdown", "secs": secs})
        await self.add_chat("host", self.cfg["host_name"], f"Going live in {secs} seconds" if go_live else f"Countdown: {secs} seconds")
        try:
            await asyncio.sleep(secs)
            if go_live and self.obs and not self.streaming:
                await self.obs.call("StartStream")
        except asyncio.CancelledError:
            await self.send_guest({"type": "countdown", "secs": 0})
            raise
        finally:
            self.countdown_until = None

    async def guest_preview_loop(self, ws):
        """Small JPEG frames of what's on Program, sent to the guest so they can see the show."""
        told_off = False
        while self.guest_ws is ws and not ws.closed and self._guest_preview:
            want = self._guest_preview
            t0 = time.monotonic()
            if not self.cfg["share_preview"]:
                if not told_off:
                    await self.send_guest({"type": "preview_off"})
                    told_off = True
                await asyncio.sleep(1)
                continue
            told_off = False
            try:
                if self.obs and self.program_scene:
                    r = await self.obs.call("GetSourceScreenshot", {"sourceName": self.program_scene, "imageFormat": "jpg",
                                                                     "imageWidth": want["w"], "imageCompressionQuality": 60})
                    await ws.send_bytes(base64.b64decode(r["imageData"].split(",", 1)[-1]))
            except Exception:
                await asyncio.sleep(0.5)
            await asyncio.sleep(max(0.0, 1 / want["fps"] - (time.monotonic() - t0)))

    async def send_guest(self, obj):
        ws = self.guest_ws
        if ws is not None and not ws.closed:
            try:
                await ws.send_json(obj)
            except Exception:
                pass

    def guest_is_live(self):
        return self.program_scene == SCENE_MULTICAM and self.visible_layout in self.cfg["guest_live_layouts"]

    async def send_tally(self):
        state = {"live": self.guest_is_live(), "on_air": self.streaming}
        if state != self._last_tally:
            self._last_tally = state
            await self.send_guest({"type": "tally", **state})

    async def iso_record(self, action):
        if self.cfg["audio_layers"]:
            # his PC's record output is busy sending the multitrack feed, so we record it here
            await self.splitter.record(action == "start")
        else:
            await self.send_guest({"type": "record", "action": action})
        if self.cfg["record_host_too"] and self.obs:
            if action == "start" and not self.recording:
                await self.obs.try_call("StartRecord")
            elif action == "stop" and self.recording:
                await self.obs.try_call("StopRecord")

    async def ping_loop(self):
        while True:
            await asyncio.sleep(2)
            await self.send_guest({"type": "ping", "t": time.monotonic(), "uptime": self.uptime(),
                                   "chat_status": self.hub.status(),
            "sync": {"suggested": self.suggested_delay(), "rtt": round(self.rtt_avg) if self.rtt_avg is not None else None,
                     "pending": self.delay_pending, "capped": (self.suggested_delay() or 0) > 500}, "host_name": self.cfg["host_name"]})

    # ------------------------------------------------------------ delay matching
    # How late the guest's picture is on this PC: SRT's safety buffer + one-way network time
    # + encode/decode/buffering on both ends (~120 ms is typical for OBS + a media source).
    PIPELINE_MS = 120

    def suggested_delay(self):
        if self.rtt_avg is None:
            return None
        ms = self.cfg["latency_ms"] + self.rtt_avg / 2 + self.PIPELINE_MS
        return int(round(ms / 10) * 10)

    def delay_targets(self):
        """What gets delayed on the host side: your whole Multicram Host scene (gameplay + cam),
        your mic, your game audio, plus anything picked by hand in Settings."""
        names = {i["name"] for i in self.inputs}
        targets = []
        if self.cfg["auto_delay"]:
            targets.append((HOST_SCENE, "video"))  # scenes take a Render Delay filter too
            for n in (self.cfg["host_mic"], HOST_SRC["audio"]):
                if n and n in names:
                    targets.append((n, "audio"))
        kinds = {i["name"]: i["kind"] for i in self.inputs}
        for n in self.cfg["delay_sources"]:
            if n in kinds and all(n != t for t, _ in targets):
                targets.append((n, "audio" if kinds[n] in AUDIO_ONLY_KINDS else "both"))
        return targets

    async def apply_host_delay(self):
        ms = max(0, min(500, int(self.cfg["host_delay_ms"])))
        scenes = set(await self.obs.scene_names()) if self.obs else set()
        for name, how in self.delay_targets():
            if how == "video" and name not in scenes:
                continue
            if how in ("audio", "both"):
                await self.obs.try_call("SetInputAudioSyncOffset", {"inputName": name, "inputAudioSyncOffset": ms})
            if how in ("video", "both"):
                existing = await self.obs.try_call("GetSourceFilter", {"sourceName": name, "filterName": DELAY_FILTER})
                if existing is None:
                    await self.obs.try_call("CreateSourceFilter", {"sourceName": name, "filterName": DELAY_FILTER,
                                                                   "filterKind": "gpu_delay",
                                                                   "filterSettings": {"delay_ms": ms}})
                else:
                    await self.obs.try_call("SetSourceFilterSettings", {"sourceName": name, "filterName": DELAY_FILTER,
                                                                        "filterSettings": {"delay_ms": ms}})
        self.delay_pending = False
        self.note(f"Delayed your side by {ms} ms to line up with the guest")

    async def auto_delay_loop(self):
        """Keeps the cut timing and your own delay matched to the guest's real lag."""
        while True:
            await asyncio.sleep(5)
            await self.auto_delay_step()

    async def auto_delay_step(self):
        if True:
            c = self.cfg
            sug = self.suggested_delay()
            if not (c["auto_delay"] and self.guest_ws and sug and self.obs):
                return
            if abs(sug - c["guest_av_delay_ms"]) >= 30:
                c["guest_av_delay_ms"] = sug
                self.switcher.guest_delay_ms = sug
                save_config(c)
            host_ms = min(500, sug)
            if abs(host_ms - c["host_delay_ms"]) >= 40:
                if self.streaming:
                    self.delay_pending = True  # changing a render delay live causes a visible hiccup
                else:
                    c["host_delay_ms"] = host_ms
                    save_config(c)
                    await self.refresh_inputs()
                    await self.apply_host_delay()

    # ------------------------------------------------------------ dock
    def state(self):
        c = self.cfg
        return {
            "obs": self.obs_status, "program_ok": self.program_scene == SCENE_MULTICAM,
            "streaming": self.streaming, "recording": self.recording,
            "guest": bool(self.guest_ws), "guest_name": self.guest_info.get("name", ""),
            "guest_stats": self.guest_stats, "rtt": self.rtt_ms, "feed": self.feed_state,
            "host_db": round(self.host_det.level_db, 1), "host_talk": self.host_det.talking,
            "guest_db": round(self.guest_level, 1), "guest_talk": self.guest_talking,
            "layout": self.visible_layout, "auto": self.switcher.auto, "forced": self.switcher.forced,
            "guest_layers": self.feed_layers if self.guest_ws else [],
            "audio_layers": bool(c["audio_layers"]), "splitter": self.splitter.status,
            "ffmpeg_pct": self.splitter.download_pct, "guest_rec_here": self.splitter.recording,
            "guest_rec_path": self.splitter.recording_path or "",
            "guest_live": self.guest_is_live(), "invite": self.invite(), "messages": self.messages,
            "theme": (self.shared or c)["theme"], "preview_fps": c["preview_fps"], "enabled": self.enabled,
            "obs_seen": self.obs_seen or self.obs_status == "connected",
            "guide": {k: c[k] for k in ("guide_done", "ports_ok", "invite_copied", "layouts_built",
                                        "src_game_mode", "src_cam_mode", "src_audio_mode")},
            "share_preview": c["share_preview"], "uptime": self.uptime(),
            "countdown": max(0, round(self.countdown_until - time.time())) if self.countdown_until else None,
            "chat_status": self.hub.status(), "guest_watching": bool(self._guest_preview and self.guest_ws),
            "layout_styles": c["layout_styles"], "layout_scenes": c["layouts"],
            "styles": [[k, v[0]] for k, v in LAYOUT_STYLES.items()],
            "host_mic_side": self.host_mono.state, "guest_mic_side": self.guest_stats.get("mic_side", "unknown"),
            "inputs": self.inputs, "layouts_available": list(self.layout_items.keys()),
            "settings": {k: c[k] for k in ("public_host", "latency_ms", "host_mic", "host_threshold_db",
                                           "guest_threshold_db", "hold_ms", "both_min_ms", "idle_ms",
                                           "guest_av_delay_ms", "host_switch_delay_ms", "iso_with_stream",
                                           "record_host_too", "delay_sources", "host_delay_ms",
                                           "guest_live_layouts", "srt_port", "control_port", "audio_layers",
                                           "share_preview", "host_name", "chat_youtube", "chat_twitch",
                                           "chat_sound", "countdown_secs", "auto_delay")},
        }

    PREVIEW_SOURCES = {"cam": SCENE_GUEST_CAM, "game": SCENE_GUEST_GAME, "raw": FEED_INPUT}

    async def preview(self, request):
        """One JPEG frame of his feed, straight from OBS. The page pulls these in a loop."""
        q = request.query.get("src", "cam")
        src = self.cfg["layouts"].get(q[7:]) if q.startswith("layout:") else self.PREVIEW_SOURCES.get(q)
        try:
            w = max(160, min(1280, int(request.query.get("w", 640))))
        except ValueError:
            w = 640
        if not src or not self.obs:
            return web.Response(status=503)
        key = (src, w)
        now = time.monotonic()
        cached = self._preview_cache.get(key)
        if cached and now - cached[0] < 0.03:  # several viewers share frames
            body = cached[1]
        else:
            try:
                r = await self.obs.call("GetSourceScreenshot", {"sourceName": src, "imageFormat": "jpg",
                                                                 "imageWidth": w, "imageCompressionQuality": 72})
                body = base64.b64decode(r["imageData"].split(",", 1)[-1])
            except Exception:
                return web.Response(status=503)
            self._preview_cache[key] = (now, body)
        return web.Response(body=body, content_type="image/jpeg", headers={"Cache-Control": "no-store"})

    async def dock_index(self, request):
        return web.Response(text=HOST_HTML, content_type="text/html")

    async def dock_ws(self, request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        self.dock_clients.add(ws)
        await ws.send_json({"type": "chat_history", "msgs": self.chat[-150:]})
        await ws.send_json({"type": "vchat_history", "msgs": self.hub.messages[-150:]})
        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        cmdmsg = json.loads(msg.data)
                        cmdmsg["_ws"] = ws
                        await self.dock_command(cmdmsg)
                    except Exception as e:
                        self.note(f"Dock command failed: {e}")
        finally:
            self.dock_clients.discard(ws)
        return ws

    async def dock_command(self, m):
        cmd, c = m.get("cmd"), self.cfg
        if cmd == "force":
            self.switcher.force(m["layout"])
        elif cmd == "auto":
            self.switcher.release()
            self.switcher.auto = bool(m.get("on", True))
            c["auto"] = self.switcher.auto
            save_config(c)
        elif cmd == "settings":
            s = m.get("settings", {})
            restart_feed = any(k in s and s[k] != c[k] for k in ("latency_ms", "srt_port", "audio_layers"))
            mode_changed = "audio_layers" in s and bool(s["audio_layers"]) != bool(c["audio_layers"])
            for k, v in s.items():
                if k in c and k not in ("token", "passphrase", "layouts"):
                    c[k] = v
            save_config(c)
            self.host_det.threshold_db = float(c["host_threshold_db"])
            if "host_mic" in s:
                self.host_mono = MonoCheck()
            if "chat_youtube" in s or "chat_twitch" in s:
                self.configure_chat()
            sw = self.switcher
            sw.hold_ms, sw.both_min_ms, sw.idle_ms = c["hold_ms"], c["both_min_ms"], c["idle_ms"]
            sw.guest_delay_ms, sw.host_delay_ms = c["guest_av_delay_ms"], c["host_switch_delay_ms"]
            await self.send_guest({"type": "config", "threshold_db": c["guest_threshold_db"]})
            if restart_feed and self.enabled:
                await self.apply_audio_mode(tell_guest=mode_changed)
            self._last_tally = None
            await self.send_tally()
        elif cmd == "popout" and self.obs and m.get("src") in self.PREVIEW_SOURCES:
            # OBS's own windowed projector: full frame rate, resizable, any monitor
            await self.obs.call("OpenSourceProjector", {"sourceName": self.PREVIEW_SOURCES[m["src"]],
                                                        "monitorIndex": -1})
        elif cmd == "preview_fps" and m.get("value") in (4, 8, 15, 30):
            c["preview_fps"] = m["value"]
            save_config(c)
        elif cmd == "chat":
            await self.add_chat("host", c["host_name"], m.get("text", ""))
        elif cmd == "stream" and self.obs:
            if m.get("action") == "start" and not self.streaming:
                await self.obs.call("StartStream")
            elif m.get("action") == "stop" and self.streaming:
                await self.obs.call("StopStream")
        elif cmd == "countdown":
            if self._countdown_task and not self._countdown_task.done():
                self._countdown_task.cancel()
            if m.get("cancel"):
                self.note("Countdown cancelled")
            else:
                secs = max(3, min(120, int(m.get("secs", c["countdown_secs"]))))
                self._countdown_task = asyncio.create_task(self.start_countdown(secs, bool(m.get("go_live", True))))
        elif cmd == "guide_source":
            await self.send_dock_ws(m.get("_ws"), await self.guide_source(m.get("role"), m.get("mode", ""), m.get("value")))
        elif cmd == "fix_obs":
            local = read_local_obs_ws_config()
            if local:
                enable_local_obs_ws(local["path"])
                self.note("Turned on OBS's connection. Close OBS completely and open it again.")
            else:
                self.note("Couldn't find OBS's settings. In OBS: Tools > WebSocket Server Settings > Enable.")
        elif cmd == "build_layouts" and self.obs:
            await self.build_layouts()
        elif cmd == "layout_style" and m.get("key") in c["layouts"] and m.get("style") in LAYOUT_STYLES:
            if m.get("apply") and self.obs:
                await self.apply_layout(m["key"], m["style"])
                self.note(f"Layout '{m['key']}' set to: {LAYOUT_STYLES[m['style']][0]}")
            else:
                c["layout_styles"][m["key"]] = m["style"]
                save_config(c)
        elif cmd == "set_program" and self.obs:
            await self.obs.call("SetCurrentProgramScene", {"sceneName": SCENE_MULTICAM})
        elif cmd == "guide_flag" and m.get("key") in ("guide_done", "ports_ok", "invite_copied", "layouts_built"):
            c[m["key"]] = bool(m.get("value", True))
            save_config(c)
        elif cmd == "get_ffmpeg":
            if await self.splitter.download_ffmpeg() and self.enabled:
                await self.apply_audio_mode(tell_guest=False)
        elif cmd == "theme" and m.get("value") in ("system", "light", "dark"):
            if self.shared is not None:
                self.shared.set("theme", m["value"])
            else:
                c["theme"] = m["value"]
                save_config(c)
        elif cmd == "enable_hosting":
            if self.guest_busy():
                self.note("This PC is connected as a guest. Disconnect on the Guest tab first.")
            else:
                await self.start_hosting()
        elif cmd == "disable_hosting":
            await self.stop_hosting()
        elif cmd == "setup" and self.obs:
            await self.setup_obs()
        elif cmd == "record":
            await self.iso_record(m.get("action", "start"))
        elif cmd == "guest_volume":
            await self.send_guest({"type": "volume", "which": m["which"], "db": float(m["db"])})
        elif cmd == "guest_mute":
            await self.send_guest({"type": "mute", "which": m["which"], "muted": bool(m["muted"])})
        elif cmd == "apply_suggested_delay" and self.obs and self.suggested_delay():
            c["host_delay_ms"] = min(500, self.suggested_delay())
            c["guest_av_delay_ms"] = self.suggested_delay()
            self.switcher.guest_delay_ms = c["guest_av_delay_ms"]
            save_config(c)
            await self.refresh_inputs()
            await self.apply_host_delay()
        elif cmd == "apply_delay" and self.obs:
            await self.refresh_inputs()
            await self.apply_host_delay()
        elif cmd == "refresh_inputs" and self.obs:
            await self.refresh_inputs()
        elif cmd == "new_invite":
            c["token"], c["passphrase"] = new_secret(18), new_secret(18)
            save_config(c)
            if self.guest_ws:
                await self.guest_ws.close()
            if self.obs:
                await self.setup_obs()
            self.note("New invite code made - the old one no longer works")

    async def send_dock_ws(self, ws, obj):
        if ws is not None and not ws.closed:
            await ws.send_json(obj)

    async def obs_probe_loop(self):
        """Before hosting starts, quietly check whether OBS is open so the guide can say so."""
        while True:
            if not self.enabled and self.dock_clients:
                c = self.cfg
                local = read_local_obs_ws_config() or {}
                port = c["obs_port"] or local.get("port") or 4455
                pw = c["obs_password"] if c["obs_password"] is not None else local.get("password", "")
                probe = OBSClient(c["obs_host"], port, pw or "", subs=0, name="probe")
                try:
                    await probe.connect(timeout=3)
                    self.obs_seen = True
                except Exception:
                    self.obs_seen = False
                    if local and not local.get("enabled", True):
                        self.obs_status = "OBS's connection is turned off"
                finally:
                    await probe.close()
            await asyncio.sleep(3)

    async def guide_source(self, role, mode, value=None):
        """Host guide: build your gameplay/cam into 'Multicram Host', or add a mic device."""
        c = self.cfg
        reply = {"type": "guide_items", "role": role, "mode": mode, "items": [], "value": None, "error": ""}
        if not self.obs:
            reply["error"] = "Start hosting first (step 2)."
            return reply
        obs = self.obs
        cw, ch = self.canvas
        try:
            if role == "mic":
                res = await OS.setup_role(obs, SCENE_MULTICAM, HOST_SRC["mic"], "mic", value)
                if c["host_mic"] != HOST_SRC["mic"]:
                    self.host_mono = MonoCheck()
                c["host_mic"] = HOST_SRC["mic"]
                reply.update(items=res["items"], value=res["value"])
            elif role == "audio":
                # game sound lives in Multicram Live itself, so it plays whichever layout is up
                if mode in ("none", ""):
                    await OS.remove_input(obs, HOST_SRC["audio"])
                    c["src_audio_mode"] = "none"
                else:
                    res = await OS.setup_role(obs, SCENE_MULTICAM, HOST_SRC["audio"], mode, value)
                    c["src_audio_mode"] = mode
                    reply.update(items=res["items"], value=res["value"])
            elif mode in ("none", ""):
                await OS.remove_input(obs, HOST_SRC[role])
                c[f"src_{role}_mode"] = "none"
            else:
                cam_corner = role == "cam" and c["src_game_mode"] not in ("", "none")
                place = (int(cw * 0.72), int(ch * 0.70), int(cw * 0.26), int(ch * 0.27)) if cam_corner else None
                res = await OS.setup_role(obs, HOST_SCENE, HOST_SRC[role], mode, value, canvas=(cw, ch), place=place)
                c[f"src_{role}_mode"] = mode
                reply.update(items=res["items"], value=res["value"])
                if role == "game" and HOST_SRC["cam"] in [i["inputName"] for i in await obs.input_list()]:
                    # keep the cam on top, in the corner
                    await OS.fit(obs, HOST_SCENE, HOST_SRC["cam"], int(cw * 0.72), int(ch * 0.70),
                                 int(cw * 0.26), int(ch * 0.27))
                    items = (await obs.call("GetSceneItemList", {"sceneName": HOST_SCENE}))["sceneItems"]
                    cam = next(i for i in items if i["sourceName"] == HOST_SRC["cam"])
                    await obs.call("SetSceneItemIndex", {"sceneName": HOST_SCENE, "sceneItemId": cam["sceneItemId"],
                                                         "sceneItemIndex": len(items) - 1})
            save_config(c)
            await self.refresh_inputs()
        except Exception as e:
            reply["error"] = f"OBS said no: {e}"
        return reply

    async def apply_layout(self, key, style=None):
        """Rebuild ONE layout scene from a style. 'custom' leaves the scene alone."""
        obs, c = self.obs, self.cfg
        style = style or c["layout_styles"].get(key, DEFAULT_STYLES.get(key, "custom"))
        c["layout_styles"][key] = style
        save_config(c)
        scene = c["layouts"].get(key)
        if not scene or style == "custom" or style not in LAYOUT_STYLES:
            return
        cw, ch = self.canvas
        src = {"me": HOST_SCENE, "guest": SCENE_GUEST_CAM, "guest_game": SCENE_GUEST_GAME}
        await obs.ensure_scene(HOST_SCENE)
        await obs.ensure_scene(scene)
        for it in (await obs.call("GetSceneItemList", {"sceneName": scene}))["sceneItems"]:
            if it["sourceName"] != BACKDROP:
                await obs.call("RemoveSceneItem", {"sceneName": scene, "sceneItemId": it["sceneItemId"]})
        await self.ensure_backdrop(scene)
        for who, (x, y, w, h) in LAYOUT_STYLES[style][1]:
            await OS.fit(obs, scene, src[who], int(x * cw), int(y * ch), int(w * cw), int(h * ch))
        await self.remember_layout(key)

    async def layout_signature(self, scene):
        """A fingerprint of a scene's contents and where everything sits."""
        sig = []
        for it in (await self.obs.call("GetSceneItemList", {"sceneName": scene}))["sceneItems"]:
            if it["sourceName"] == BACKDROP:
                continue
            t = (await self.obs.try_call("GetSceneItemTransform", {"sceneName": scene, "sceneItemId": it["sceneItemId"]})
                 or {}).get("sceneItemTransform", {})
            sig.append([it["sourceName"], bool(it.get("sceneItemEnabled", True))] +
                       [round(float(t.get(k, 0) or 0), 1) for k in ("positionX", "positionY", "scaleX", "scaleY",
                                                                     "boundsWidth", "boundsHeight", "rotation", "cropLeft",
                                                                     "cropRight", "cropTop", "cropBottom")])
        return sig

    async def remember_layout(self, key):
        scene = self.cfg["layouts"].get(key)
        if scene and scene in await self.obs.scene_names():
            self.cfg["layout_sigs"][key] = await self.layout_signature(scene)
            save_config(self.cfg)

    async def protect_edited_layouts(self):
        """If you changed a layout in OBS yourself, switch it to 'Leave as is' so nothing rebuilds over it."""
        c = self.cfg
        if not self.obs:
            return []
        scenes = set(await self.obs.scene_names())
        protected = []
        for key, scene in c["layouts"].items():
            if not scene or scene not in scenes or c["layout_styles"].get(key) == "custom" or key not in c["layout_sigs"]:
                continue
            if await self.layout_signature(scene) != c["layout_sigs"][key]:
                c["layout_styles"][key] = "custom"
                protected.append(key)
                self.note(f"You edited '{scene}' in OBS, so Multicram won't rebuild it (style set to Leave as is)")
        if protected:
            save_config(c)
        return protected

    async def build_layouts(self):
        """Fill the layouts with their chosen styles. Layouts you edited in OBS are left alone."""
        skipped = await self.protect_edited_layouts()
        for key in self.cfg["layouts"]:
            if key not in skipped:
                await self.apply_layout(key)
        self.cfg["layouts_built"] = True
        save_config(self.cfg)
        self.note("Layouts filled" + (f" (kept your own edits to {len(skipped)})" if skipped else ""))

    async def dock_push_loop(self):
        while True:
            await asyncio.sleep(0.2)
            if not self.dock_clients:
                continue
            payload = json.dumps(self.state())
            for ws in list(self.dock_clients):
                try:
                    await ws.send_str(payload)
                except Exception:
                    self.dock_clients.discard(ws)

    # ------------------------------------------------------------ lifecycle
    def add_routes(self, app, prefix="/host"):
        app.router.add_get(prefix, lambda r: web.HTTPFound(prefix + "/"))
        app.router.add_get(prefix + "/", self.dock_index)
        app.router.add_get(prefix + "/ws", self.dock_ws)
        app.router.add_get(prefix + "/preview", self.preview)

    async def start_hosting(self):
        """Opens the guest ports and starts driving this PC's OBS. Opt-in from the Host tab."""
        if self.enabled:
            return
        c = self.cfg
        if self.guest_busy():
            self.note("This PC is busy as a guest or in a recording room. Leave that first.")
            return
        if self.public_ensure is not None:  # inside the Multicram app: one shared public port for live + record
            err = await self.public_ensure()
            if err:
                self.note(err)
                return
        else:
            control = web.Application()
            control.router.add_get("/multicram", self.guest_handler)
            self._control_runner = web.AppRunner(control)
            await self._control_runner.setup()
            try:
                await web.TCPSite(self._control_runner, "0.0.0.0", c["control_port"]).start()
            except OSError as e:
                await self._control_runner.cleanup()
                self.note(f"Couldn't open port {c['control_port']} ({e.strerror}). Is another copy of Multicram open?")
                return
        self.enabled = True
        self.switcher = self._make_switcher()
        self.switcher.auto = c["auto"]
        self.host_det.threshold_db = float(c["host_threshold_db"])
        c["hosting_enabled"] = True
        save_config(c)
        self.note("Hosting started")
        self._tasks = [asyncio.create_task(f()) for f in (self.detect_public_ip, self.obs_loop, self.switch_loop,
                                                            self.watchdog_loop, self.ping_loop, self.auto_delay_loop)]
        await self.apply_audio_mode(tell_guest=False, obs_setup=False)
        self.configure_chat()

    async def apply_audio_mode(self, tell_guest=True, obs_setup=True):
        """Switch between one mixed guest track and separate mic/game layers."""
        c = self.cfg
        if c["audio_layers"]:
            if obs_setup and self.obs:
                await self.setup_obs()  # frees the SRT port in OBS first
            if await self.splitter.ensure_ffmpeg():
                self.splitter.start(srt_url("0.0.0.0", c["srt_port"], "listener", c["passphrase"], c["latency_ms"]))
            else:
                self.note("Separate guest audio needs FFmpeg - click 'Download FFmpeg' on the Host tab")
        else:
            await self.splitter.stop()
            if obs_setup and self.obs:
                await self.setup_obs()
        if tell_guest:
            await self.send_guest({"type": "reconnect"})

    async def stop_hosting(self, remember=True):
        if not self.enabled:
            return
        self.enabled = False
        if remember:
            self.cfg["hosting_enabled"] = False
            save_config(self.cfg)
        for t in self._tasks:
            t.cancel()
        self._tasks = []
        await self.splitter.stop()
        self.hub.stop()
        if self.guest_ws is not None:
            await self.guest_ws.close()
        if self._control_runner is not None:
            await self._control_runner.cleanup()
            self._control_runner = None
        if self.obs is not None:
            await self.obs.close()
            self.obs = None
        self.obs_status = "hosting is off"
        self.note("Hosting stopped")

    async def run(self, open_browser=False):
        """Standalone: UI on dock_port + hosting on (used by tests and --host-only)."""
        app = web.Application()
        self.add_routes(app, "/host")
        app.router.add_get("/", lambda r: web.HTTPFound("/host/"))
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", self.cfg["dock_port"]).start()
        asyncio.create_task(self.dock_push_loop())
        asyncio.create_task(self.obs_probe_loop())
        await self.start_hosting()
        await asyncio.Event().wait()


def main():
    """Dev only: run the host side on its own. Normal use is multicram.py (one app, two tabs)."""
    try:
        asyncio.run(HostApp(load_config()).run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
