"""Record mode: everything Multicram does inside ONE PC's OBS for an offline multicam recording.

Used by the record host (for their own PC) and by every record guest. It builds a
'Multicram Record' scene (game, or game + webcam side by side), a 'Multicram Record'
profile (Advanced output: MP4, NVENC CQP 18 / P5 / two-pass, MIC on track 1 + GAME on track 2), reports
meters / mono / disk space / previews, and puts the person's OBS back afterwards.
"""
import asyncio
import base64
import json
import os
import shutil
import time

from common.obs_plugin import probe as plugin_probe, vendor_call
from common.obsws import OBSClient, OBSError, read_local_obs_ws_config, SUB_ALL_LOW, SUB_INPUT_VOLUME_METERS
from common.proto import MonoCheck, peak_db_from_meter
from common import obs_sources as OS

REC_SCENE = "Multicram Record"
REC_PROFILE = "Multicram Record"
SRC = {"game": "Multicram Rec Game", "cam": "Multicram Rec Cam", "mic": "Multicram Rec Mic",
       "audio": "Multicram Rec Game Audio"}
FORMATS = {"single": (1920, 1080), "double": (3840, 1080)}
QUALITY = {"indistinguishable": "HQ", "high": "Small"}   # kept for older saved settings; no longer used
ENCODERS = {"NVIDIA (NVENC)": "nvenc", "AMD": "amd", "Intel QuickSync": "qsv", "CPU (x264)": "x264"}
REC_CONTAINER = "mp4"
REC_SUMMARY = "MP4, H.264, Constant QP 18, 2 s keyframes, P5 Slow, High Quality tuning, two passes (quarter resolution), high profile, adaptive quantization, 2 B-frames, AAC audio on tracks 1 (MIC) and 2 (GAME)"


def encoder_for(kind, obs_major):
    """OBS encoder id + its settings (what OBS keeps in the profile's recordEncoder.json).
    NVENC is the host's exact setup; the others are the closest match on that hardware."""
    if kind == "amd":
        return "h264_texture_amf", {"rate_control": "CQP", "cqp": 18, "keyint_sec": 2, "preset": "quality",
                                    "profile": "high", "bf": 2}
    if kind == "qsv":
        return "obs_qsv11_v2", {"rate_control": "CQP", "cqp": 18, "qpi": 18, "qpp": 18, "qpb": 18, "keyint_sec": 2,
                                "profile": "high", "bframes": 2}
    if kind == "x264":
        return "obs_x264", {"rate_control": "CRF", "crf": 18, "keyint_sec": 2, "preset": "veryfast", "profile": "high"}
    return ("obs_nvenc_h264_tex" if obs_major >= 31 else "jim_nvenc",
            {"rate_control": "CQP", "cqp": 18, "keyint_sec": 2, "preset2": "p5", "tune": "hq", "multipass": "qres",
             "profile": "high", "lookahead": False, "adaptive_quantization": True, "psycho_aq": True, "bf": 2})


def obs_config_roots(override=None):
    roots = [override] if override else []
    if os.environ.get("APPDATA"):
        roots.append(os.path.join(os.environ["APPDATA"], "obs-studio"))
    home = os.path.expanduser("~")
    roots += [os.path.join(home, "Library", "Application Support", "obs-studio"), os.path.join(home, ".config", "obs-studio")]
    return roots


def find_profile_dir(name, override=None):
    """OBS keeps each profile in basic/profiles/<folder>/basic.ini, with its name under [General]."""
    for root in obs_config_roots(override):
        base = os.path.join(root, "basic", "profiles")
        try:
            folders = os.listdir(base)
        except OSError:
            continue
        for d in folders:
            try:
                with open(os.path.join(base, d, "basic.ini"), encoding="utf-8-sig", errors="ignore") as f:
                    section = ""
                    for line in f:
                        line = line.strip()
                        if line.startswith("["):
                            section = line
                        elif section == "[General]" and line.startswith("Name="):
                            if line[5:] == name:
                                return os.path.join(base, d)
                            break
            except OSError:
                continue
    return None
GAME_MODES = ("game", "game_window", "window", "display")
# never offered when someone picks the game they're recording
PICK_SKIP = {"obs64.exe", "obs32.exe", "obs.exe", "multicram.exe", "explorer.exe", "textinputhost.exe",
             "applicationframehost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
             "systemsettings.exe", "lockapp.exe", "msedgewebview2.exe", "nvidia overlay.exe"}


def exe_of(value):
    """OBS window ids look like 'Title:Class:game.exe'."""
    return (value or "").rsplit(":", 1)[-1].strip().lower()


def nice_window(name):
    """'[Oblivion.exe]: Oblivion' -> 'Oblivion (Oblivion.exe)'."""
    if name.startswith("[") and "]: " in name:
        exe, title = name[1:].split("]: ", 1)
        return f"{title.strip() or exe} ({exe})"
    return name
AUDIO_CAPTURE = {"game_capture", "window_capture"}     # these can carry the game's sound themselves


def default_folder():
    base = os.path.join(os.path.expanduser("~"), "Videos")
    if not os.path.isdir(base):
        base = os.path.expanduser("~")
    return os.path.join(base, "Multicram Recordings")


def free_gb(folder):
    try:
        probe = folder
        while probe and not os.path.exists(probe):
            probe = os.path.dirname(probe)
        return round(shutil.disk_usage(probe or os.path.expanduser("~")).free / 1e9, 1)
    except Exception:
        return None


class RecordRig:
    def __init__(self, cfg, save, note=print):
        """cfg: dict persisted by the caller (save() writes it)."""
        self.cfg = cfg
        self.save = save
        self.note = note
        self.obs = None
        self.obs_status = "waiting for OBS"
        self.format = cfg.get("rec_format", "single")
        self.fps = int(cfg.get("rec_fps", 60))
        self.quality = cfg.get("rec_quality", "indistinguishable")
        self.inside = False              # our profile/scene/tracks are applied
        self.recording = False
        self.rec_started = None          # local epoch seconds when OBS confirmed recording
        self.file_start = None           # measured moment the file's first frame was taken (local clock)
        self.countdown_at = None         # local epoch when the 3-2-1 countdown hits zero
        self.last_file = ""
        self.mic_db = self.game_db = -100.0
        self.mono = MonoCheck()
        self.items = {}                  # dropdown choices per role
        self.picked = None               # label of the game picked for this recording (asked at Record time)
        self.enc_warning = ""            # set if the encoder details couldn't be written
        self.plugin = None               # Multicram's OBS plugin info when this OBS has it loaded
        self.via_plugin = False          # this recording runs on the plugin's own output
        self.used_plugin = False         # the last recording did
        self._plugin_stats = {}
        self._plugin_err = ""
        self.error = ""
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------ OBS link
    async def ensure_obs(self):
        async with self._lock:
            if self.obs and self.obs.is_connected:
                return True
            local = read_local_obs_ws_config() or {}
            port = self.cfg.get("obs_port") or local.get("port") or 4455
            pw = self.cfg.get("obs_password")
            pw = local.get("password", "") if pw is None else pw
            obs = OBSClient("127.0.0.1", port, pw or "", subs=SUB_ALL_LOW | SUB_INPUT_VOLUME_METERS, name="rec-obs")
            try:
                await obs.connect()
            except Exception:
                await obs.close()
                self.obs_status = ("OBS's connection is turned off" if local and not local.get("enabled", True)
                                   else "waiting for OBS")
                return False
            self.obs = obs
            obs.on("InputVolumeMeters", self._meters)
            obs.on("RecordStateChanged", self._rec_state)
            obs.on("__disconnected__", self._lost)
            self.obs_status = "connected"
            self.plugin = await plugin_probe(obs)
            return True

    def _lost(self, _):
        self.obs, self.obs_status, self.recording = None, "OBS closed", False
        self.plugin, self.via_plugin = None, False

    def _meters(self, data):
        c = self.cfg
        game_names = {SRC["game"], SRC["audio"]}
        g = -100.0
        for inp in data.get("inputs", []):
            n = inp.get("inputName")
            if n == SRC["mic"] and c.get("rec_mic"):
                self.mic_db = peak_db_from_meter(inp.get("inputLevelsMul"))
                self.mono.feed(inp.get("inputLevelsMul"))
            elif n in game_names:
                g = max(g, peak_db_from_meter(inp.get("inputLevelsMul")))
        self.game_db = g

    def _rec_state(self, data):
        if self.via_plugin:   # OBS's own Record button; Multicram's recording runs on the plugin
            return
        st = data.get("outputState", "")
        if st == "OBS_WEBSOCKET_OUTPUT_STARTED" or (data.get("outputActive") and not st):
            self.recording, self.rec_started = True, time.time()
        elif st == "OBS_WEBSOCKET_OUTPUT_STOPPED" or (not data.get("outputActive") and not st):
            self.recording = False
            if data.get("outputPath"):
                self.last_file = data["outputPath"]

    # ------------------------------------------------------------ format + sources
    def size(self):
        return FORMATS.get(self.format, FORMATS["single"])

    def place(self, role):
        w, h = self.size()
        if role == "cam":
            return (1920, 0, 1920, 1080) if self.format == "double" else None
        return (0, 0, 1920, h) if self.format == "double" else (0, 0, w, h)

    async def set_format(self, fmt, fps=None, quality=None):
        self.format = fmt if fmt in FORMATS else "single"
        self.fps = int(fps or self.fps)
        self.quality = quality if quality in QUALITY else self.quality
        self.cfg.update(rec_format=self.format, rec_fps=self.fps, rec_quality=self.quality)
        self.save()
        if self.obs and self.obs.is_connected and REC_SCENE in await self.obs.scene_names():
            await self.relayout()

    async def relayout(self):
        obs = self.obs
        names = {i["inputName"] for i in await obs.input_list()}
        if SRC["game"] in names:
            await OS.fit(obs, REC_SCENE, SRC["game"], *self.place("game"))
        if SRC["cam"] in names:
            p = self.place("cam")
            sid = await obs.ensure_scene_item(REC_SCENE, SRC["cam"])
            if p:
                await OS.fit(obs, REC_SCENE, SRC["cam"], *p)
            await obs.call("SetSceneItemEnabled", {"sceneName": REC_SCENE, "sceneItemId": sid, "sceneItemEnabled": bool(p)})

    async def source(self, role, mode, value=None):
        """One setup step: game / cam / mic / audio. Returns dropdown items for it."""
        if not await self.ensure_obs():
            return {"items": [], "value": None, "error": "Open OBS first."}
        if self.inside:
            return {"items": [], "value": None, "error": "Stop recording setup changes while you're in the room."}
        try:
            return await self._apply(role, mode, value)
        except Exception as e:
            return {"items": [], "value": None, "error": f"OBS said no: {e}"}

    async def _apply(self, role, mode, value=None):
        obs, c = self.obs, self.cfg
        await obs.ensure_scene(REC_SCENE)
        name = SRC[role]
        if mode in ("none", ""):
            await OS.remove_input(obs, name)
            c[f"rec_{role}"] = "none" if role in ("cam", "audio") else ""
            self.save()
            return {"items": [], "value": None, "error": ""}
        p = None if role in ("mic", "audio") else self.place(role)
        res = await OS.setup_role(obs, REC_SCENE, name, mode, value, canvas=self.size(),
                                  place=p if p else (0, 0, 1, 1))
        if role == "game":
            kind = OS.MODES[mode][0]
            if kind in AUDIO_CAPTURE:  # "their game (which includes game audio)"
                await obs.try_call("SetInputSettings", {"inputName": name, "inputSettings": {"capture_audio": True},
                                                        "overlay": True})
        if role == "cam" and not self.place("cam"):
            sid = await obs.ensure_scene_item(REC_SCENE, name)
            await obs.call("SetSceneItemEnabled", {"sceneName": REC_SCENE, "sceneItemId": sid, "sceneItemEnabled": False})
        c[f"rec_{role}"] = mode
        c[f"rec_{role}_value"] = res["value"]
        self.save()
        self.items[role] = res["items"]
        if role == "mic":
            await self.force_mono()
        return {"items": res["items"], "value": res["value"], "error": ""}

    async def force_mono(self):
        """Mics are recorded mono. With the OBS plugin that's a box Multicram can tick itself."""
        if self.plugin and self.obs and self.cfg.get("rec_mic") and self.cfg.get("rec_mic") != "none":
            try:
                r = await vendor_call(self.obs, "set_mono", {"inputName": SRC["mic"], "mono": True})
                return bool(r.get("mono"))
            except Exception:
                return False
        return False

    # ------------------------------------------------------------ the game, picked when Record is pressed
    def pick_target(self):
        """(role, mode) of the source that gets the game's process at Record time, or None (whole screen, no game sound)."""
        c = self.cfg
        g = c.get("rec_game", "")
        if g in ("game", "game_window"):
            return ("game", "game_window")
        if g == "window":
            return ("game", "window")
        if g == "display" and c.get("rec_audio") == "app_audio":
            return ("audio", "app_audio")
        return None

    async def game_choices(self):
        """What's running right now, for the 'Which game are you recording?' question."""
        t = self.pick_target()
        if not t:
            return {"target": None, "items": [], "any": False, "error": ""}
        if not await self.ensure_obs():
            return {"target": t[1], "items": [], "any": False, "error": "Open OBS first."}
        role, mode = t
        obs, name = self.obs, SRC[role]
        kind, prop, _ = OS.MODES[mode]
        try:
            kinds = {i["inputName"]: (i.get("unversionedInputKind") or i.get("inputKind")) for i in await obs.input_list()}
            if kinds.get(name) != kind:
                await self._apply(role, mode, None)
            items = await OS.list_items(obs, name, prop)
        except Exception as e:
            return {"target": mode, "items": [], "any": False, "error": f"OBS said no: {e}"}
        last = self.cfg.get("rec_last_game_exe", "")
        cur = self.cfg.get(f"rec_{role}_value") if self.cfg.get(f"rec_{role}") == mode else None
        out = []
        for it in items:
            exe = exe_of(it["value"])
            if not it["value"] or exe in PICK_SKIP:
                continue
            out.append({"name": nice_window(it["name"]), "value": it["value"], "exe": exe,
                        "last": bool(last) and exe == last, "current": it["value"] == cur})
        out.sort(key=lambda x: (not x["last"], x["name"].lower()))
        return {"target": mode, "items": out, "any": role == "game" and mode == "game_window",
                "any_current": self.cfg.get("rec_game") == "game", "error": ""}

    async def pick_game(self, value):
        """Point the capture at the picked game (or 'any' full-screen game). Works mid-session too."""
        t = self.pick_target()
        if not t:
            self.picked = "Whole screen"
            return self.picked
        if not await self.ensure_obs():
            raise RuntimeError("Open OBS first.")
        role, mode = t
        if value == "any":
            if role != "game" or mode != "game_window":
                raise RuntimeError("Any full-screen game only works with Game capture.")
            await self._apply("game", "game", None)
            label = "Any full-screen game"
        else:
            res = await self._apply(role, mode, value)
            label = next((nice_window(i["name"]) for i in res["items"] if i["value"] == value), exe_of(value) or "your game")
            self.cfg["rec_last_game_exe"] = exe_of(value)
        if self.inside:
            await self.relayout()
            await self.route_tracks()
        self.picked = label
        self.cfg["rec_picked_label"] = label
        self.save()
        return label

    def ready(self):
        c = self.cfg
        why = []
        if not (self.obs and self.obs.is_connected):
            why.append("open OBS")
        if c.get("rec_game", "") in ("", None):
            why.append("pick how to capture your game")
        elif c["rec_game"] == "display" and not c.get("rec_game_value"):
            why.append("pick which screen")
        if not c.get("rec_mic"):
            why.append("pick your mic")
        if self.format == "double" and c.get("rec_cam") in (None, ""):
            why.append("pick your webcam (or No webcam)")
        if c.get("rec_game") == "display" and c.get("rec_audio") in (None, ""):
            why.append("pick whether to record the game's sound")
        if not c.get("rec_folder"):
            why.append("pick a recording folder")
        return not why, why

    # ------------------------------------------------------------ enter / record / leave
    async def enter(self):
        """Switch this OBS into recording mode: profile, canvas, scene, tracks."""
        if self.inside:
            return
        ok, why = self.ready()
        if not ok:
            raise RuntimeError("Not ready: " + ", ".join(why))
        obs, c = self.obs, self.cfg
        os.makedirs(c["rec_folder"], exist_ok=True)
        profiles = await obs.call("GetProfileList")
        cur = profiles["currentProfileName"]
        if cur != REC_PROFILE:
            c["rec_prev_profile"] = cur
        c["rec_prev_scene"] = (await obs.call("GetCurrentProgramScene")).get("currentProgramSceneName", "")
        if REC_PROFILE not in profiles["profiles"]:
            await obs.call("CreateProfile", {"profileName": REC_PROFILE})
        await obs.call("SetCurrentProfile", {"profileName": REC_PROFILE})
        ver = (await obs.try_call("GetVersion") or {}).get("obsVersion", "31")
        try:
            major = int(str(ver).split(".")[0])
        except ValueError:
            major = 31
        enc_id, enc_settings = encoder_for(ENCODERS.get(c.get("rec_encoder", "NVIDIA (NVENC)"), "nvenc"), major)
        safe_name = "".join(ch for ch in c.get("rec_name", "me") if ch.isalnum() or ch in " -_")[:30] or "me"
        wanted = [("Output", "Mode", "Advanced"), ("AdvOut", "RecType", "Standard"),
                  ("AdvOut", "RecFilePath", c["rec_folder"]), ("AdvOut", "RecFormat2", REC_CONTAINER),
                  ("AdvOut", "RecFormat", REC_CONTAINER), ("AdvOut", "RecEncoder", enc_id),
                  ("AdvOut", "RecAudioEncoder", "ffmpeg_aac"), ("AdvOut", "RecTracks", "3"),   # tracks 1 + 2
                  ("AdvOut", "RecRescale", "false"), ("AdvOut", "RecMuxerCustom", ""),
                  ("AdvOut", "RecSplitFile", "false"),
                  ("Output", "FilenameFormatting", f"Multicram %CCYY-%MM-%DD %hh-%mm-%ss {safe_name}")]
        changed = False
        for cat, name, val in wanted:
            curv = await obs.try_call("GetProfileParameter", {"parameterCategory": cat, "parameterName": name})
            if not curv or curv.get("parameterValue") != val:
                await obs.call("SetProfileParameter", {"parameterCategory": cat, "parameterName": name,
                                                       "parameterValue": val})
                changed = True
        # The encoder details (CQP 18, P5, two-pass...) live in the profile folder's recordEncoder.json,
        # which OBS reads when the profile loads. Step off the profile, write it, step back on.
        away = c.get("rec_prev_profile") if c.get("rec_prev_profile") not in (None, "", REC_PROFILE) else \
            next((p for p in profiles["profiles"] if p != REC_PROFILE), None)
        if away:
            await obs.call("SetCurrentProfile", {"profileName": away})
            await asyncio.sleep(0.3)
        folder = find_profile_dir(REC_PROFILE, c.get("obs_config_dir"))
        self.enc_warning = ""
        if folder:
            path = os.path.join(folder, "recordEncoder.json")
            try:
                with open(path, encoding="utf-8") as f:
                    old = json.load(f)
            except (OSError, ValueError):
                old = None
            if old != enc_settings:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(enc_settings, f, indent=4)
                changed = True
        else:
            self.enc_warning = ("Couldn't find OBS's profile folder, so the encoder details (Constant QP 18, "
                                "P5, two passes) weren't applied. OBS uses that encoder's defaults.")
            if not self.plugin:   # with the plugin, its own output carries these settings
                self.note(self.enc_warning)
        if away:
            await obs.call("SetCurrentProfile", {"profileName": REC_PROFILE})
            await asyncio.sleep(0.3)
        w, h = self.size()
        await obs.call("SetVideoSettings", {"baseWidth": w, "baseHeight": h, "outputWidth": w, "outputHeight": h,
                                            "fpsNumerator": self.fps, "fpsDenominator": 1})
        await self.relayout()
        await obs.call("SetCurrentProgramScene", {"sceneName": REC_SCENE})
        await self.route_tracks()
        await self.force_mono()
        self.inside = True
        c["rec_inside"] = True
        self.save()

    async def route_tracks(self):
        """MIC -> track 1, GAME -> track 2, everything else off the recording (saved and put back later)."""
        obs, c = self.obs, self.cfg
        backup = dict(c.get("rec_tracks_backup") or {})
        for i in await obs.input_list():
            name = i["inputName"]
            cur = await obs.try_call("GetInputAudioTracks", {"inputName": name})
            if cur is None:
                continue
            backup.setdefault(name, cur.get("inputAudioTracks", {}))
            want = {str(t): False for t in range(1, 7)}
            if name == SRC["mic"]:
                want["1"] = True
            elif name in (SRC["game"], SRC["audio"]):
                want["2"] = True
            await obs.try_call("SetInputAudioTracks", {"inputName": name, "inputAudioTracks": want})
        c["rec_tracks_backup"] = backup
        self.save()

    def _plugin_request(self, at_epoch):
        c = self.cfg
        kind = ENCODERS.get(c.get("rec_encoder", "NVIDIA (NVENC)"), "nvenc")
        ids = {"nvenc": ["obs_nvenc_h264_tex", "jim_nvenc", "ffmpeg_nvenc"],
               "amd": ["h264_texture_amf", "amd_amf_h264"],
               "qsv": ["obs_qsv11_v2", "obs_qsv11"], "x264": ["obs_x264"]}[kind]
        _, settings = encoder_for(kind, 31)
        safe = "".join(ch for ch in c.get("rec_name", "me") if ch.isalnum() or ch in " -_")[:30] or "me"
        stamp = time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(at_epoch or time.time()))
        return {"path": os.path.join(c["rec_folder"], f"Multicram {stamp} {safe}.{REC_CONTAINER}"),
                "video_encoders": [{"id": i} for i in ids], "video_settings": settings, "audio_bitrate": 160,
                "tracks": [{"mixer": 0}, {"mixer": 1}], "at_epoch_ms": at_epoch * 1000.0 if at_epoch else 0}

    async def _plugin_watch(self):
        while self.via_plugin and self.obs and self.obs.is_connected:
            try:
                st = await vendor_call(self.obs, "rec_status")
            except Exception:
                await asyncio.sleep(0.5)
                continue
            self._plugin_stats = st
            active = bool(st.get("active"))
            if active and not self.recording:
                self.recording, self.rec_started = True, time.time()
            if st.get("first_frame_epoch_ms") and not self.file_start:
                self.file_start = float(st["first_frame_epoch_ms"]) / 1000.0
            if st.get("last_error"):
                self._plugin_err = st["last_error"]
            if not active and not st.get("scheduled"):
                if self.recording or self._plugin_err:
                    self.recording = False
                    self.last_file = st.get("last_file") or self.last_file
                    self.via_plugin = False
                    return
            await asyncio.sleep(0.25)

    async def _start_with_plugin(self, at_epoch):
        """The plugin waits for the start moment itself, starts its own output, and reports the
        exact moment the file's first frame was rendered."""
        self._plugin_err, self._plugin_stats = "", {}
        try:
            r = await vendor_call(self.obs, "rec_start", self._plugin_request(at_epoch))
        except Exception as e:
            r = {"ok": False, "error": str(e)}
        if not r.get("ok"):
            self.note(f"OBS plugin couldn't record ({r.get('error')}); using OBS's Record instead")
            return False
        self.via_plugin = True
        if at_epoch:
            self.countdown_at = at_epoch
            self.beeps(at_epoch)
        asyncio.create_task(self._plugin_watch())
        deadline = (at_epoch or time.time()) + 8
        while time.time() < deadline and not (self.recording and self.file_start) and not self._plugin_err:
            await asyncio.sleep(0.05)
        if self.recording:
            if not self.file_start:
                self.file_start = self.rec_started
            return True
        self.note(f"OBS plugin recording didn't start ({self._plugin_err or 'no answer'}); using OBS's Record instead")
        self.via_plugin = False
        return False

    async def start(self, at_epoch=None):
        """Start at exactly at_epoch (this PC's clock), then measure when the file really began."""
        self.file_start = None
        self.used_plugin = False
        if self.plugin and await self._start_with_plugin(at_epoch):
            self.used_plugin = True
            return
        if at_epoch:
            self.countdown_at = at_epoch
            self.beeps(at_epoch)
            while at_epoch - time.time() > 0.05:
                await asyncio.sleep(at_epoch - time.time() - 0.05)
            while time.time() < at_epoch:   # Windows sleeps are ~15 ms coarse; spin the last few ms
                pass
        await self.obs.call("StartRecord")
        await self._measure_start()

    async def _measure_start(self):
        """OBS counts encoded frames, so (now - recorded duration) is when frame one was taken.
        Frames still in the encoder make that slightly late, so the earliest estimate wins."""
        for _ in range(40):
            if self.recording:
                break
            await asyncio.sleep(0.05)
        best = None
        for _ in range(6):
            await asyncio.sleep(0.1)
            t0 = time.time()
            r = await self.obs.try_call("GetRecordStatus") or {}
            t1 = time.time()
            dur = r.get("outputDuration")
            if r.get("outputActive") and dur:
                est = (t0 + t1) / 2 - float(dur) / 1000.0
                best = est if best is None else min(best, est)
        self.file_start = best if best is not None else (self.rec_started or time.time())

    def beeps(self, at_epoch):
        """3, 2, 1 ticks and a higher GO tone through this PC's speakers/headset, so people in a
        full-screen game still hear the countdown. Off with rec_beeps = False."""
        if not self.cfg.get("rec_beeps", True):
            return
        try:
            import winsound
        except ImportError:
            return
        loop = asyncio.get_running_loop()
        for k, (hz, ms) in enumerate([(660, 110), (660, 110), (660, 110), (1320, 260)]):
            when = at_epoch - 3 + k
            if when > time.time():
                loop.call_later(when - time.time(), lambda h=hz, m=ms: loop.run_in_executor(None, winsound.Beep, h, m))

    async def stop(self):
        if self.via_plugin and self.obs:
            try:
                await vendor_call(self.obs, "rec_stop")
            except Exception:
                pass
            for _ in range(100):
                await asyncio.sleep(0.1)
                if not self.recording:
                    break
            return
        if self.obs and (await self.obs.call("GetRecordStatus")).get("outputActive"):
            await self.obs.call("StopRecord")
            for _ in range(50):
                await asyncio.sleep(0.1)
                if not self.recording:
                    break

    async def leave(self):
        """Put this OBS back how it was."""
        c, obs = self.cfg, self.obs
        if not obs or not obs.is_connected:
            return
        try:
            await self.stop()
            for name, tracks in (c.get("rec_tracks_backup") or {}).items():
                await obs.try_call("SetInputAudioTracks", {"inputName": name, "inputAudioTracks": tracks})
            c["rec_tracks_backup"] = {}
            cur = (await obs.call("GetProfileList"))["currentProfileName"]
            if cur == REC_PROFILE and c.get("rec_prev_profile"):
                await obs.try_call("SetCurrentProfile", {"profileName": c["rec_prev_profile"]})
            if c.get("rec_prev_scene"):
                await obs.try_call("SetCurrentProgramScene", {"sceneName": c["rec_prev_scene"]})
        finally:
            self.inside = False
            c["rec_inside"] = False
            self.save()

    async def recover(self):
        """After a crash mid-session: put OBS back on next launch."""
        if self.cfg.get("rec_inside") and await self.ensure_obs():
            if not (await self.obs.call("GetRecordStatus")).get("outputActive"):
                self.inside = True
                await self.leave()

    # ------------------------------------------------------------ reporting
    async def preview(self, width=320):
        if not (self.obs and self.obs.is_connected) or REC_SCENE not in await self.obs.scene_names():
            return None
        try:
            r = await self.obs.call("GetSourceScreenshot", {"sourceName": REC_SCENE, "imageFormat": "jpg",
                                                            "imageWidth": width, "imageCompressionQuality": 45})
            return base64.b64decode(r["imageData"].split(",", 1)[-1])
        except OBSError:
            return None

    async def stats(self):
        out = {"dropped_pct": None, "duration": None}
        if not (self.obs and self.obs.is_connected):
            return out
        st = await self.obs.try_call("GetStats") or {}
        total = st.get("renderTotalFrames") or 0
        if total:
            out["dropped_pct"] = round(100.0 * (st.get("renderSkippedFrames", 0) + st.get("outputSkippedFrames", 0)) / total, 2)
        if self.via_plugin and self._plugin_stats.get("frames"):
            out["dropped_pct"] = round(100.0 * self._plugin_stats.get("dropped", 0) / self._plugin_stats["frames"], 2)
        if self.recording and self.rec_started:
            out["duration"] = int(time.time() - self.rec_started)
        return out

    def status(self):
        ok, why = self.ready()
        c = self.cfg
        return {"obs": self.obs_status, "ready": ok, "missing": why, "inside": self.inside,
                "recording": self.recording, "format": self.format, "fps": self.fps, "quality": self.quality,
                "mic_db": round(self.mic_db, 1), "game_db": round(self.game_db, 1), "mono": self.mono.state,
                "free_gb": free_gb(c.get("rec_folder") or default_folder()), "folder": c.get("rec_folder", ""),
                "last_file": self.last_file,
                "sources": {k: c.get(f"rec_{k}", "") for k in ("game", "cam", "mic", "audio")},
                "values": {k: c.get(f"rec_{k}_value") for k in ("game", "cam", "mic", "audio")},
                "labels": {k: next((i["name"] for i in self.items.get(k, []) if i["value"] == c.get(f"rec_{k}_value")), "")
                           for k in ("game", "cam", "mic", "audio")},
                "encoder": c.get("rec_encoder", "NVIDIA (NVENC)"), "error": self.error,
                "picked": self.picked, "pick_needed": self.pick_target() is not None,
                "beeps": c.get("rec_beeps", True),
                "plugin": bool(self.plugin), "via_plugin": self.via_plugin,
                "enc_warning": "" if self.plugin else self.enc_warning, "settings_summary": REC_SUMMARY}
