"""Multicram - GUEST side logic (no UI here, so it can be tested headless).

Drives the guest's own OBS: packs his gameplay scene + facecam scene side by
side into one feed, streams it to the host over SRT in a dedicated profile,
reports talking from his OBS mic meter, obeys tally/record/volume from host,
and puts everything back the way it was on disconnect.
"""
import asyncio
import json
import os
import socket
import sys
import time

import aiohttp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from common.obsws import (OBSClient, OBSError, read_local_obs_ws_config, enable_local_obs_ws,
                          SUB_ALL_LOW, SUB_INPUT_VOLUME_METERS, DESKTOP_AUDIO_KINDS)
from common.proto import (FEED_SCENE, GUEST_PROFILE, PROTO_VERSION, TalkDetector, MonoCheck, parse_invite,
                          srt_url, peak_db_from_meter)

QUALITY = {  # name: (output height, fps, video kbps)
    "1080p60": (1080, 60, 16000),
    "1080p30": (1080, 30, 10000),
    "720p60": (720, 60, 9000),
    "720p30": (720, 30, 6000),
}
ENCODERS = {"NVIDIA (NVENC)": "nvenc", "AMD": "amd", "Intel QuickSync": "qsv", "CPU (x264)": "x264"}
# same choices for OBS's custom FFmpeg output (used when the host wants separate audio layers)
FF_ENCODERS = {"NVIDIA (NVENC)": ("h264_nvenc", "preset=p4 tune=ll rc=cbr"),
               "AMD": ("h264_amf", "usage=lowlatency rc=cbr"),
               "Intel QuickSync": ("h264_qsv", "preset=veryfast"),
               "CPU (x264)": ("libx264", "preset=veryfast tune=zerolatency")}


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return HERE


CONFIG_PATH = os.path.join(app_dir(), "multicram_guest.json")
DEFAULTS = {
    "invite": "", "name": socket.gethostname(), "game_scene": "", "cam_scene": "",
    "mic_input": "", "game_inputs": [], "quality": "1080p60", "encoder": "NVIDIA (NVENC)",
    "mute_desktop_audio": True, "auto_connect": False, "theme": "system",
    "obs_port": None, "obs_password": None,
    # remembered for safe restore (also survives a crash)
    "base_w": 0, "base_h": 0, "original_profile": "", "original_scene": "", "muted_by_us": [],
    "tracks_backup": {},
    # setup guide: Multicram builds its own scenes so nothing of his is touched
    "guided": True, "src_game_mode": "", "src_cam_mode": "none", "src_audio_mode": "",
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_PATH)


class GuestCore:
    def __init__(self, cfg, on_change=None):
        self.cfg = cfg
        self.on_change = on_change or (lambda: None)
        self.obs = None
        self.obs_status = "not connected"
        self.ws_cfg_path = None
        self.host_status = "offline"
        self.stream_status = "off"
        self.recording = False
        self.tally = {"live": False, "on_air": False}
        self.scenes, self.inputs = [], []
        self.det = TalkDetector()
        self.mono = MonoCheck()
        self._mono_for = ""
        self.active = False          # user clicked Connect
        self.busy = False
        self.error = ""
        self.warnings = []
        self.net = {}
        self.feed_size = (0, 0)
        self.feed_layers = []
        self.audio_layers = False        # host's choice, from the welcome message
        self.session_multitrack = False
        self._welcome = None
        self.host_frame = None          # latest JPEG of the host's stream (when the guest watches it)
        self.host_frame_at = 0.0
        self.preview_want = None        # {"fps", "w"} or None
        self.chat, self.vchat = [], []  # private chat with the host / viewer chat relayed by the host
        self.chat_listeners = []        # UI callbacks: fn(event_dict)
        self.uptime, self.uptime_at = None, 0.0
        self.countdown_until = None
        self.chat_status = {}
        self.host_name = "Host"
        self.preview_off = False
        self._obs_lock = asyncio.Lock()
        self._ws = None
        self._session = None
        self._tasks = []
        self._we_started_record = False
        self._last_level_sent = 0.0

    def changed(self):
        try:
            self.on_change()
        except Exception:
            pass

    # ---------------------------------------------------------------- OBS link
    async def ensure_obs(self):
        async with self._obs_lock:
            return await self._ensure_obs()

    async def _ensure_obs(self):
        if self.obs and self.obs.is_connected:
            return True
        c = self.cfg
        local = read_local_obs_ws_config()
        port, pw = c["obs_port"], c["obs_password"]
        if local:
            self.ws_cfg_path = local["path"]
            port = port or local["port"]
            pw = local["password"] if pw is None else pw
        obs = OBSClient("127.0.0.1", port or 4455, pw or "", subs=SUB_ALL_LOW | SUB_INPUT_VOLUME_METERS,
                        name="guest-obs")
        try:
            await obs.connect()
        except PermissionError:
            await obs.close()
            self.obs_status = "OBS refused the password (set it in the config file)"
            self.changed()
            return False
        except Exception:
            await obs.close()
            if local and not local["enabled"]:
                self.obs_status = "OBS connection is turned off - click 'Fix OBS connection'"
            else:
                self.obs_status = "OBS isn't open"
            self.changed()
            return False
        self.obs = obs
        obs.on("InputVolumeMeters", self._on_meters)
        obs.on("StreamStateChanged", self._on_stream_state)
        obs.on("RecordStateChanged", self._on_record_state)
        obs.on("__disconnected__", self._on_obs_lost)
        self.obs_status = "connected"
        await self.refresh_lists()
        self.changed()
        return True

    async def watch_obs(self):
        """Keep trying to reach OBS in the background so the window is always current."""
        while True:
            if not (self.obs and self.obs.is_connected) and not self.busy:
                await self.ensure_obs()
            await asyncio.sleep(3)

    def fix_obs_connection(self):
        """Turns on OBS's websocket server in its config. OBS must be restarted after."""
        if not self.ws_cfg_path:
            local = read_local_obs_ws_config()
            self.ws_cfg_path = local and local["path"]
        if not self.ws_cfg_path:
            return "Couldn't find OBS's settings. Open OBS > Tools > WebSocket Server Settings > Enable."
        enable_local_obs_ws(self.ws_cfg_path)
        return "Done. Close OBS completely and open it again, then click Connect."

    def _on_obs_lost(self, _):
        self.obs = None
        self.obs_status = "OBS closed"
        self.stream_status = "off"
        self.changed()

    async def refresh_lists(self):
        if not self.obs:
            return
        self.scenes = [s for s in await self.obs.scene_names() if s != FEED_SCENE]
        self.inputs = [{"name": i["inputName"], "kind": i.get("unversionedInputKind") or i.get("inputKind", "")}
                       for i in await self.obs.input_list()]
        c = self.cfg
        if not c["mic_input"]:
            sp = await self.obs.call("GetSpecialInputs")
            c["mic_input"] = sp.get("mic1") or ""
        self.changed()

    # ---------------------------------------------------------------- connect / disconnect
    async def connect(self):
        if self.busy or self.active:
            return
        self.busy, self.error, self.warnings = True, "", []
        self.changed()
        try:
            c = self.cfg
            inv = parse_invite(c["invite"])
            layers = self.layers()
            if not layers:
                raise ValueError("Pick at least one scene (gameplay, facecam or both) in Setup first")
            if len(layers) == 2 and c["game_scene"] == c["cam_scene"]:
                raise ValueError("Gameplay and facecam need to be two different scenes, or set one to None")
            if not await self.ensure_obs():
                raise ConnectionError(self.obs_status)
            obs = self.obs
            if any(c[k + "_scene"] not in self.scenes for k in layers):
                await self.refresh_lists()
                if any(c[k + "_scene"] not in self.scenes for k in layers):
                    raise ValueError("Your chosen scenes aren't in OBS anymore - re-pick them in Setup")
            if (await obs.call("GetStreamStatus")).get("outputActive"):
                raise RuntimeError("OBS is already streaming - stop it first")

            # 1. talk to the host first: nothing in OBS changes if the host can't be reached
            self.feed_size, self.feed_layers = (0, 0), layers
            self._welcome = asyncio.get_running_loop().create_future()
            self.active = True
            self._tasks = [asyncio.create_task(self.control_loop(inv))]
            try:
                await asyncio.wait_for(asyncio.shield(self._welcome), 10)
            except asyncio.TimeoutError:
                raise ConnectionError(f"Couldn't reach the host at {inv['host']}. Check they've clicked Start "
                                      f"hosting and that TCP port {inv['control_port']} is forwarded to their PC.")
            multitrack = self.audio_layers
            if multitrack and (await obs.call("GetRecordStatus")).get("outputActive"):
                raise RuntimeError("OBS is recording - stop the recording first (it's needed to send your audio layers)")

            # 2. remember where he was so we can put it back
            profiles = await obs.call("GetProfileList")
            cur_profile = profiles["currentProfileName"]
            if cur_profile != GUEST_PROFILE:
                vs = await obs.call("GetVideoSettings")
                c["base_w"], c["base_h"] = vs["baseWidth"], vs["baseHeight"]
                c["original_profile"] = cur_profile
            elif not c["base_w"]:
                c["base_w"], c["base_h"] = 1920, 1080
            c["original_scene"] = (await obs.call("GetCurrentProgramScene")).get("currentProgramSceneName", "")
            save_config(c)
            W, H = c["base_w"], c["base_h"]

            # 3. feed scene: gameplay | facecam side by side (or just one of them)
            await self.build_feed_scene(W, H)

            # 4. dedicated profile with the canvas + where to send it
            oh, fps, kbps = QUALITY.get(c["quality"], QUALITY["1080p60"])
            n = len(layers)
            ow = int(round(n * W * oh / H / 2) * 2)
            url = srt_url(inv["host"], inv["srt_port"], "caller", inv["passphrase"], inv["latency_ms"])
            await self.enter_profile(profiles["profiles"], self.profile_params(multitrack, url, kbps, fps))
            try:
                await obs.call("SetVideoSettings", {"baseWidth": n * W, "baseHeight": H,
                                                    "outputWidth": ow, "outputHeight": oh,
                                                    "fpsNumerator": fps, "fpsDenominator": 1})
            except OBSError as e:
                raise RuntimeError("OBS wouldn't change the canvas - stop the Virtual Camera / recording "
                                   f"and try again ({e.comment})")
            if not multitrack:
                await obs.call("SetStreamServiceSettings", {
                    "streamServiceType": "rtmp_custom",
                    "streamServiceSettings": {"server": url, "key": "", "use_auth": False}})
            await obs.call("SetCurrentProgramScene", {"sceneName": FEED_SCENE})
            self.feed_size = (ow, oh)
            self.session_multitrack = multitrack

            # 5. audio: echo protection, and in layers mode mic -> track 1, everything else -> track 2
            await self.handle_desktop_audio()
            if multitrack:
                await self.assign_tracks()

            # 6. go
            await self.send({"type": "feed", "w": ow, "h": oh, "layers": layers})
            self._tasks.append(asyncio.create_task(self.stats_loop()))
            if multitrack:
                await obs.call("StartRecord")  # the custom FFmpeg output = multitrack feed to the host
                self._we_started_record = True
            else:
                await obs.call("StartStream")
            self.stream_status = "starting"
        except Exception as e:
            self.error = str(e)
            if self.active:
                await self.disconnect()
        finally:
            self.busy = False
            self.changed()

    async def reconnect(self):
        """Host changed a setting that needs a fresh session (e.g. audio layers on/off)."""
        if self.active and not self.busy:
            await self.disconnect()
            await self.connect()

    def profile_params(self, multitrack, url, kbps, fps):
        c = self.cfg
        if not multitrack:
            enc = ENCODERS.get(c["encoder"], "nvenc")
            return [("Output", "Mode", "Simple"),
                    ("SimpleOutput", "StreamEncoder", enc), ("SimpleOutput", "VBitrate", str(kbps)),
                    ("SimpleOutput", "ABitrate", "192"), ("SimpleOutput", "RecQuality", "HQ"),
                    ("SimpleOutput", "RecEncoder", enc), ("SimpleOutput", "RecFormat2", "mkv"),
                    ("SimpleOutput", "RecFormat", "mkv"), ("SimpleOutput", "Preset", "veryfast")]
        venc, vopts = FF_ENCODERS.get(c["encoder"], FF_ENCODERS["CPU (x264)"])
        # OBS's custom FFmpeg output: the only OBS output that can send several audio tracks
        return [("Output", "Mode", "Advanced"), ("AdvOut", "RecType", "FFmpeg"),
                ("AdvOut", "FFOutputToFile", "false"), ("AdvOut", "FFURL", url),
                ("AdvOut", "FFFormat", "mpegts"), ("AdvOut", "FFFormatMimeType", "video/MP2T"),
                ("AdvOut", "FFExtension", "ts"), ("AdvOut", "FFIgnoreCompat", "true"),
                ("AdvOut", "FFRescale", "false"), ("AdvOut", "FFMCustom", ""),
                ("AdvOut", "FFVBitrate", str(kbps)), ("AdvOut", "FFVGOPSize", str(fps)),
                ("AdvOut", "FFVEncoderId", "27"), ("AdvOut", "FFVEncoder", venc), ("AdvOut", "FFVCustom", vopts),
                ("AdvOut", "FFABitrate", "192"), ("AdvOut", "FFAEncoderId", "86018"),
                ("AdvOut", "FFAEncoder", "aac"), ("AdvOut", "FFACustom", ""),
                ("AdvOut", "FFAudioMixes", "3")]

    async def assign_tracks(self):
        """Mic on track 1, game and everything else on track 2. Originals are saved and put back."""
        c, obs = self.cfg, self.obs
        backup = dict(c.get("tracks_backup") or {})
        for i in self.inputs:
            name = i["name"]
            cur = await obs.try_call("GetInputAudioTracks", {"inputName": name})
            if cur is None:
                continue  # no audio on this source
            backup.setdefault(name, cur.get("inputAudioTracks", {}))
            want = {str(t): False for t in range(1, 7)}
            want["1" if name == c["mic_input"] else "2"] = True
            await obs.try_call("SetInputAudioTracks", {"inputName": name, "inputAudioTracks": want})
        c["tracks_backup"] = backup
        save_config(c)

    def layers(self):
        """Which of his scenes get sent, left to right. Either one may be switched off (None)."""
        return [k for k in ("game", "cam") if self.cfg.get(k + "_scene")]

    async def build_feed_scene(self, W, H):
        obs, c = self.obs, self.cfg
        await obs.ensure_scene(FEED_SCENE)
        items = (await obs.call("GetSceneItemList", {"sceneName": FEED_SCENE})).get("sceneItems", [])
        scenes = [c[k + "_scene"] for k in self.layers()]
        wanted = scenes
        n = len(scenes)
        for it in items:  # clear out anything stale (e.g. he picked different scenes)
            if it["sourceName"] not in wanted:
                await obs.call("RemoveSceneItem", {"sceneName": FEED_SCENE, "sceneItemId": it["sceneItemId"]})
        for i, scene in enumerate(scenes):
            x = i * W
            sid = await obs.ensure_scene_item(FEED_SCENE, scene)
            # nested scenes are canvas-sized (n*W x H) with the content in the left W -> crop the rest
            await obs.set_transform(FEED_SCENE, sid, positionX=x, positionY=0, alignment=5,
                                    scaleX=1.0, scaleY=1.0, rotation=0, boundsType="OBS_BOUNDS_NONE",
                                    cropLeft=0, cropTop=0, cropRight=(n - 1) * W, cropBottom=0)
            await obs.call("SetSceneItemEnabled", {"sceneName": FEED_SCENE, "sceneItemId": sid,
                                                   "sceneItemEnabled": True})

    async def enter_profile(self, existing, wanted):
        obs, c = self.obs, self.cfg
        if GUEST_PROFILE not in existing:
            await obs.call("CreateProfile", {"profileName": GUEST_PROFILE})
        await obs.call("SetCurrentProfile", {"profileName": GUEST_PROFILE})
        changed = False
        for cat, name, val in wanted:
            cur = await obs.try_call("GetProfileParameter", {"parameterCategory": cat, "parameterName": name})
            if not cur or cur.get("parameterValue") != val:
                await obs.call("SetProfileParameter", {"parameterCategory": cat, "parameterName": name,
                                                       "parameterValue": val})
                changed = True
        if changed:
            # OBS only rebuilds encoders when a profile loads -> bounce once
            back = c["original_profile"] if c["original_profile"] and c["original_profile"] != GUEST_PROFILE else None
            if back:
                await obs.call("SetCurrentProfile", {"profileName": back})
                await asyncio.sleep(0.3)
                await obs.call("SetCurrentProfile", {"profileName": GUEST_PROFILE})
                await asyncio.sleep(0.3)

    async def handle_desktop_audio(self):
        c = self.cfg
        muted = []
        for i in self.inputs:
            if i["kind"] not in DESKTOP_AUDIO_KINDS:
                continue
            if i["name"] in c["game_inputs"]:
                self.warnings.append(f"'{i['name']}' captures ALL desktop sound, including Discord - the host will "
                                     "hear himself echo. Use Application Audio Capture for the game instead.")
                continue
            if not c["mute_desktop_audio"]:
                continue
            m = await self.obs.try_call("GetInputMute", {"inputName": i["name"]})
            if m is not None and not m.get("inputMuted"):
                await self.obs.call("SetInputMute", {"inputName": i["name"], "inputMuted": True})
                muted.append(i["name"])
        if c.get("guided"):
            # sources built by the setup guide: silence OBS's global audio devices (Settings > Audio)
            # so nothing plays twice and no stray Discord/desktop sound goes out
            keep = {c["mic_input"], *c["game_inputs"]}
            special = await self.obs.try_call("GetSpecialInputs") or {}
            for name in special.values():
                if not name or name in keep or name in muted:
                    continue
                m = await self.obs.try_call("GetInputMute", {"inputName": name})
                if m is not None and not m.get("inputMuted"):
                    await self.obs.call("SetInputMute", {"inputName": name, "inputMuted": True})
                    muted.append(name)
        c["muted_by_us"] = muted
        save_config(c)

    async def disconnect(self):
        self.active = False
        for t in self._tasks:
            t.cancel()
        self._tasks = []
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
        if self._session is not None:
            await self._session.close()
            self._session = None
        self._ws = None
        self.host_status = "offline"
        self.tally = {"live": False, "on_air": False}
        self._welcome = None
        await self.restore_obs()
        self.session_multitrack = False
        self.feed_size = (0, 0)
        self.stream_status = "off"
        self.changed()

    async def restore_obs(self):
        """Put his OBS back exactly how it was. Also used after a crash (on next launch)."""
        c, obs = self.cfg, self.obs
        if not obs or not obs.is_connected:
            return
        try:
            if (await obs.call("GetStreamStatus")).get("outputActive"):
                await obs.call("StopStream")
                for _ in range(40):
                    await asyncio.sleep(0.1)
                    if not (await obs.call("GetStreamStatus")).get("outputActive"):
                        break
            if self._we_started_record and (await obs.call("GetRecordStatus")).get("outputActive"):
                await obs.call("StopRecord")
                for _ in range(40):
                    await asyncio.sleep(0.1)
                    if not (await obs.call("GetRecordStatus")).get("outputActive"):
                        break
            self._we_started_record = False
            for name in c.get("muted_by_us", []):
                await obs.try_call("SetInputMute", {"inputName": name, "inputMuted": False})
            c["muted_by_us"] = []
            for name, tracks in (c.get("tracks_backup") or {}).items():
                await obs.try_call("SetInputAudioTracks", {"inputName": name, "inputAudioTracks": tracks})
            c["tracks_backup"] = {}
            cur = (await obs.call("GetProfileList"))["currentProfileName"]
            if cur == GUEST_PROFILE and c["original_profile"]:
                await obs.try_call("SetCurrentProfile", {"profileName": c["original_profile"]})
            if c["original_scene"]:
                await obs.try_call("SetCurrentProgramScene", {"sceneName": c["original_scene"]})
            save_config(c)
        except Exception as e:
            self.error = f"Couldn't fully restore OBS: {e}"

    async def recover_if_needed(self):
        """Called on launch: if last session crashed mid-stream, undo our changes."""
        if not await self.ensure_obs():
            return
        cur = (await self.obs.call("GetProfileList"))["currentProfileName"]
        if cur == GUEST_PROFILE or self.cfg.get("muted_by_us") or self.cfg.get("tracks_backup"):
            if not (await self.obs.call("GetStreamStatus")).get("outputActive"):
                self._we_started_record = True  # a leftover feed output from the crashed session
                await self.restore_obs()

    # ---------------------------------------------------------------- host control channel
    async def control_loop(self, inv):
        url = f"ws://{inv['host']}:{inv['control_port']}/multicram"
        while self.active:
            self.host_status = "connecting"
            self.changed()
            try:
                if self._session is None:
                    self._session = aiohttp.ClientSession()
                async with self._session.ws_connect(url, heartbeat=5, timeout=aiohttp.ClientWSTimeout(ws_close=5)) as ws:
                    self._ws = ws
                    hello = {"type": "hello", "token": inv["token"], "version": PROTO_VERSION,
                             "name": self.cfg["name"]}
                    if self.feed_size[0]:
                        hello["feed"] = {"w": self.feed_size[0], "h": self.feed_size[1], "layers": self.feed_layers}
                    await ws.send_json(hello)
                    if self.preview_want:
                        await ws.send_json({"type": "preview_sub", "on": True, **self.preview_want})
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.BINARY:
                            self.host_frame, self.host_frame_at, self.preview_off = msg.data, time.monotonic(), False
                            continue
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            break
                        await self.on_host_message(json.loads(msg.data))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print("control link error:", repr(e))
                self.host_status = f"can't reach host ({type(e).__name__}) - retrying"
            self._ws = None
            if self.host_status == "connected":
                self.host_status = "host dropped - retrying"
            self.tally = {"live": False, "on_air": False}
            self.changed()
            await asyncio.sleep(2)

    async def send(self, obj):
        ws = self._ws
        if ws is not None and not ws.closed:
            try:
                await ws.send_json(obj)
            except Exception:
                pass

    async def on_host_message(self, m):
        t, obs = m.get("type"), self.obs
        if t == "welcome":
            self.host_status = "connected"
            cfg = m.get("config", {})
            self.det.threshold_db = float(cfg.get("threshold_db", -38))
            self.audio_layers = bool(cfg.get("audio_layers", False))
            if self._welcome is not None and not self._welcome.done():
                self._welcome.set_result(True)
            elif self.feed_size[0] and self.audio_layers != self.session_multitrack and not self.busy:
                asyncio.create_task(self.reconnect())  # host restarted with the other audio mode
        elif t == "error":
            self.error = m.get("message", "Host refused the connection")
            if self._welcome is not None and not self._welcome.done():
                self._welcome.set_exception(PermissionError(self.error))
            self.active = False
            asyncio.create_task(self.disconnect())
        elif t == "preview_off":
            self.preview_off, self.host_frame = True, None
        elif t == "reconnect":
            asyncio.create_task(self.reconnect())
        elif t == "tally":
            self.tally = {"live": bool(m.get("live")), "on_air": bool(m.get("on_air"))}
        elif t == "config":
            self.det.threshold_db = float(m.get("threshold_db", self.det.threshold_db))
        elif t == "ping":
            await self.send({"type": "pong", "t": m.get("t")})
            self.uptime, self.uptime_at = m.get("uptime"), time.monotonic()
            self.chat_status = m.get("chat_status") or {}
            self.host_name = m.get("host_name") or "Host"
        elif t in ("chat", "vchat"):
            log = self.chat if t == "chat" else self.vchat
            log.append(m["msg"])
            del log[:-300]
            self._emit({"type": t, "msg": m["msg"]})
        elif t in ("chat_history", "vchat_history"):
            if t == "chat_history":
                self.chat = list(m.get("msgs") or [])
            else:
                self.vchat = list(m.get("msgs") or [])
            self._emit({"type": t, "msgs": m.get("msgs") or []})
        elif t == "countdown":
            secs = int(m.get("secs", 0))
            self.countdown_until = time.time() + secs if secs > 0 else None
        elif t == "record" and obs and not self.session_multitrack:
            rec = (await obs.call("GetRecordStatus")).get("outputActive")
            if m.get("action") == "start" and not rec:
                await obs.try_call("StartRecord")
                self._we_started_record = True
            elif m.get("action") == "stop" and rec:
                await obs.try_call("StopRecord")
                self._we_started_record = False
        elif t in ("volume", "mute") and obs:
            for name in self._targets(m.get("which")):
                if t == "volume":
                    await obs.try_call("SetInputVolume", {"inputName": name, "inputVolumeDb": float(m["db"])})
                else:
                    await obs.try_call("SetInputMute", {"inputName": name, "inputMuted": bool(m["muted"])})
        self.changed()

    def _emit(self, ev):
        for fn in list(self.chat_listeners):
            try:
                fn(ev)
            except Exception:
                pass

    async def send_chat(self, text):
        text = str(text).strip()[:500]
        if text and self.host_status == "connected":
            await self.send({"type": "chat", "text": text})
            return True
        return False

    def live_uptime(self):
        if self.uptime is None:
            return None
        return int(self.uptime + (time.monotonic() - self.uptime_at))

    async def watch_host(self, on, fps=8, w=640):
        self.preview_want = {"fps": int(fps), "w": int(w)} if on else None
        if not on:
            self.host_frame = None
        await self.send({"type": "preview_sub", "on": bool(on), **(self.preview_want or {})})

    def _targets(self, which):
        c = self.cfg
        if which == "mic":
            return [c["mic_input"]] if c["mic_input"] else []
        return list(c["game_inputs"])

    async def stats_loop(self):
        while self.active:
            await asyncio.sleep(2)
            obs = self.obs
            if not obs or not obs.is_connected:
                continue
            try:
                s = await obs.call("GetStreamStatus")
                r = await obs.call("GetRecordStatus")
                total = max(1, s.get("outputTotalFrames", 0))
                if self.session_multitrack:  # the feed rides on the record output
                    s = {"outputActive": r.get("outputActive", False), "outputCongestion": 0.0,
                         "outputSkippedFrames": 0, "outputTotalFrames": 1}
                    r = {"outputActive": False}
                stats = {"type": "stats", "streaming": s.get("outputActive", False),
                         "reconnecting": s.get("outputReconnecting", False),
                         "congestion": round(s.get("outputCongestion", 0.0), 3),
                         "dropped_pct": round(100.0 * s.get("outputSkippedFrames", 0) / total, 2),
                         "recording": r.get("outputActive", False), "mic_side": self.mono.state}
                for which in ("mic", "game"):
                    names = self._targets(which)
                    if names:
                        v = await obs.try_call("GetInputVolume", {"inputName": names[0]})
                        mu = await obs.try_call("GetInputMute", {"inputName": names[0]})
                        if v:
                            stats[which + "_db"] = round(v.get("inputVolumeDb", 0), 1)
                        if mu:
                            stats[which + "_muted"] = mu.get("inputMuted", False)
                self.recording = stats["recording"] and not self.session_multitrack
                self.net = stats
                if stats["reconnecting"]:
                    self.stream_status = "reconnecting"
                elif stats["streaming"]:
                    self.stream_status = "live"
                await self.send(stats)
                self.changed()
            except Exception:
                pass

    # ---------------------------------------------------------------- OBS events
    def _on_meters(self, data):
        mic = self.cfg["mic_input"]
        for inp in data.get("inputs", []):
            if inp.get("inputName") != mic:
                continue
            if self._mono_for != mic:
                self.mono, self._mono_for = MonoCheck(), mic
            self.mono.feed(inp.get("inputLevelsMul"))
            db = peak_db_from_meter(inp.get("inputLevelsMul"))
            if self.det.feed(db) and self.active:
                asyncio.create_task(self.send({"type": "talk", "talking": self.det.talking}))
            now = time.monotonic()
            if self.active and now - self._last_level_sent > 0.15:
                self._last_level_sent = now
                asyncio.create_task(self.send({"type": "level", "db": round(db, 1)}))
            break

    STATE_NAMES = {"OBS_WEBSOCKET_OUTPUT_STARTED": "live", "OBS_WEBSOCKET_OUTPUT_STARTING": "starting",
                   "OBS_WEBSOCKET_OUTPUT_RECONNECTING": "reconnecting", "OBS_WEBSOCKET_OUTPUT_RECONNECTED": "live",
                   "OBS_WEBSOCKET_OUTPUT_STOPPED": "off"}

    def _on_stream_state(self, data):
        if self.session_multitrack:
            return
        st = data.get("outputState", "")
        self.stream_status = {"OBS_WEBSOCKET_OUTPUT_STARTED": "live", "OBS_WEBSOCKET_OUTPUT_STARTING": "starting",
                              "OBS_WEBSOCKET_OUTPUT_RECONNECTING": "reconnecting",
                              "OBS_WEBSOCKET_OUTPUT_RECONNECTED": "live",
                              "OBS_WEBSOCKET_OUTPUT_STOPPED": "off"}.get(st, self.stream_status)
        if st == "OBS_WEBSOCKET_OUTPUT_STOPPED" and self.active:
            self.error = "OBS stopped the stream (check the host's ports / OBS log)"
        self.changed()

    def _on_record_state(self, data):
        if self.session_multitrack:  # record output = the multitrack feed to the host
            st = data.get("outputState", "")
            self.stream_status = self.STATE_NAMES.get(st, "live" if data.get("outputActive") else "off")
            if st == "OBS_WEBSOCKET_OUTPUT_STOPPED" and self.active:
                self.error = "OBS stopped sending (check the host's ports / OBS log)"
        else:
            self.recording = bool(data.get("outputActive"))
        self.changed()
