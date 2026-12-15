"""A fake OBS (obs-websocket v5) good enough to exercise both apps end to end."""
import asyncio
import base64
import hashlib
import json
import os

from aiohttp import web, WSMsgType


class MockOBS:
    def __init__(self, port, password="secret", name="obs"):
        self.port, self.password, self.name = port, password, name
        self.scenes = {}           # name -> list of items
        self.inputs = {}           # name -> {kind, settings, muted, vol, filters, sync}
        self.program = None
        self.video = {"baseWidth": 1920, "baseHeight": 1080, "outputWidth": 1920, "outputHeight": 1080,
                      "fpsNumerator": 60, "fpsDenominator": 1}
        self.profiles = {"Main": {"video": dict(self.video), "params": {}, "service": None}}
        self.profile = "Main"
        self.streaming = self.recording = False
        self.clients = []
        self.next_id = 1
        self.log = []
        self.media_state = "OBS_MEDIA_STATE_PLAYING"
        self.projectors = []
        self.config_dir = None     # like %APPDATA%/obs-studio, when a test wants profiles on disk
        self.plugin = False        # True: behaves like OBS with Multicram's plugin loaded
        self.prec = {"active": False, "scheduled": False, "path": "", "last_file": "", "last_error": ""}
        self.plugin_req = None
        self.dock = None
        self.mono = set()

    # helpers to build initial state
    def add_scene(self, name):
        self.scenes.setdefault(name, [])
        self.program = self.program or name

    def add_input(self, name, kind, scene=None, settings=None):
        self.inputs[name] = {"kind": kind, "settings": dict(settings or {}), "muted": False, "vol": 0.0,
                             "filters": {}, "sync": 0, "tracks": {str(t): True for t in range(1, 7)}}
        if scene:
            self._add_item(scene, name, True)

    def _add_item(self, scene, source, enabled):
        sid = self.next_id
        self.next_id += 1
        self.scenes[scene].append({"sceneItemId": sid, "sourceName": source, "sceneItemEnabled": enabled,
                                   "sceneItemLocked": False, "transform": {}})
        return sid

    def _item(self, scene, sid):
        for it in self.scenes[scene]:
            if it["sceneItemId"] == sid:
                return it
        raise KeyError("no item")

    async def emit(self, etype, data, intent=0):
        for ws in list(self.clients):
            if intent and not (ws._subs & intent):
                continue
            try:
                await ws.send_json({"op": 5, "d": {"eventType": etype, "eventIntent": intent, "eventData": data}})
            except Exception:
                pass

    async def vendor_event(self, etype, data):
        await self.emit("VendorEvent", {"vendorName": "multicram", "eventType": etype, "eventData": data}, 1 << 9)

    async def _plugin(self, rt, d):
        import time as _t
        if rt == "version":
            return {"protocol": 1, "plugin_version": "1.0.test", "obs_version": "31.1.1"}
        if rt == "set_mono":
            if d.get("inputName") not in self.inputs:
                return {"ok": False, "error": "no source with that name"}
            self.mono.add(d["inputName"])
            return {"ok": True, "mono": True}
        if rt == "set_status":
            self.dock = d
            return {"ok": True}
        if rt == "rec_start":
            if self.prec["active"] or self.prec["scheduled"]:
                return {"ok": False, "error": "Multicram is already recording"}
            self.plugin_req = d
            at = (d.get("at_epoch_ms") or 0) / 1000.0 or _t.time()
            self.prec.update(scheduled=True, path=d["path"], last_error="", frames=0, dropped=0)
            self.prec.pop("first_frame_epoch_ms", None)

            async def go():
                await asyncio.sleep(max(0.0, at - _t.time()))
                if not self.prec["scheduled"]:
                    return
                await asyncio.sleep(0.04)   # encoder start-up, then the next rendered frame
                self.prec.update(active=True, scheduled=False, first_frame_epoch_ms=_t.time() * 1000.0 - 3.0)
            asyncio.ensure_future(go())
            return {"ok": True, "encoder": d["video_encoders"][0]["id"]}
        if rt == "rec_stop":
            if self.prec["active"]:
                self.prec.update(active=False, last_file=self.prec["path"])
            self.prec["scheduled"] = False
            return {"ok": True}
        if rt == "rec_status":
            st = dict(self.prec)
            if st["active"]:
                st["frames"] = 600
                st["dropped"] = 3
            return st
        raise ValueError(604)

    async def meters(self, levels):  # levels: {inputName: mul}
        await self.emit("InputVolumeMeters", {"inputs": [
            {"inputName": n, "inputLevelsMul": [[v, v, v], [v, v, v]]} for n, v in levels.items()]}, 1 << 16)

    # request handling
    async def handle(self, rt, d):
        self.log.append(rt)
        S, I = self.scenes, self.inputs
        if rt == "CallVendorRequest":
            if not self.plugin or d.get("vendorName") != "multicram":
                raise ValueError(703)
            return {"vendorName": "multicram", "requestType": d.get("requestType"),
                    "responseData": await self._plugin(d.get("requestType"), d.get("requestData") or {})}
        if rt == "GetVersion":
            return {"obsVersion": "31.0.0", "obsWebSocketVersion": "5.5.0"}
        if rt == "GetSceneList":
            return {"currentProgramSceneName": self.program,
                    "scenes": [{"sceneName": n, "sceneIndex": i} for i, n in enumerate(reversed(list(S)))]}
        if rt == "CreateScene":
            if d["sceneName"] in S:
                raise ValueError(601)
            S[d["sceneName"]] = []
            return {}
        if rt == "GetSceneItemId":
            for it in S[d["sceneName"]]:
                if it["sourceName"] == d["sourceName"]:
                    return {"sceneItemId": it["sceneItemId"]}
            raise ValueError(600)
        if rt == "CreateSceneItem":
            return {"sceneItemId": self._add_item(d["sceneName"], d["sourceName"], d.get("sceneItemEnabled", True))}
        if rt == "RemoveSceneItem":
            S[d["sceneName"]].remove(self._item(d["sceneName"], d["sceneItemId"]))
            return {}
        if rt == "GetSceneItemTransform":
            return {"sceneItemTransform": dict(self._item(d["sceneName"], d["sceneItemId"])["transform"])}
        if rt == "SetSceneItemTransform":
            self._item(d["sceneName"], d["sceneItemId"])["transform"].update(d["sceneItemTransform"])
            return {}
        if rt == "GetSceneItemList":
            return {"sceneItems": [{"sceneItemId": it["sceneItemId"], "sourceName": it["sourceName"],
                                    "sceneItemEnabled": it["sceneItemEnabled"], "sceneItemIndex": i}
                                   for i, it in enumerate(S[d["sceneName"]])]}
        if rt == "SetSceneItemEnabled":
            it = self._item(d["sceneName"], d["sceneItemId"])
            it["sceneItemEnabled"] = d["sceneItemEnabled"]
            await self.emit("SceneItemEnableStateChanged", {"sceneName": d["sceneName"],
                            "sceneItemId": d["sceneItemId"], "sceneItemEnabled": d["sceneItemEnabled"]}, 1 << 7)
            return {}
        if rt == "SetSceneItemIndex":
            lst = S[d["sceneName"]]
            it = self._item(d["sceneName"], d["sceneItemId"])
            lst.remove(it)
            lst.insert(d["sceneItemIndex"], it)
            await self.emit("SceneItemListReindexed", {"sceneName": d["sceneName"], "sceneItems": [
                {"sceneItemId": x["sceneItemId"], "sceneItemIndex": i} for i, x in enumerate(lst)]}, 1 << 7)
            return {}
        if rt == "SetSceneItemLocked":
            self._item(d["sceneName"], d["sceneItemId"])["sceneItemLocked"] = d["sceneItemLocked"]
            return {}
        if rt == "GetVideoSettings":
            return dict(self.video)
        if rt == "SetVideoSettings":
            if self.streaming or self.recording:
                raise ValueError(500)
            self.video.update(d)
            self.profiles[self.profile]["video"] = dict(self.video)
            return {}
        if rt == "GetSpecialInputs":
            mic = next((n for n, i in I.items() if i["kind"] == "wasapi_input_capture"), None)
            desk = next((n for n, i in I.items() if i["kind"] == "wasapi_output_capture"), None)
            return {"mic1": mic, "desktop1": desk}
        if rt == "GetInputList":
            return {"inputs": [{"inputName": n, "inputKind": i["kind"], "unversionedInputKind": i["kind"]}
                               for n, i in I.items()]}
        if rt == "CreateInput":
            self.add_input(d["inputName"], d["inputKind"], d.get("sceneName"), d.get("inputSettings"))
            return {"inputUuid": "x", "sceneItemId": self.scenes[d["sceneName"]][-1]["sceneItemId"]}
        if rt == "GetInputSettings":
            return {"inputSettings": dict(I[d["inputName"]]["settings"]), "inputKind": I[d["inputName"]]["kind"]}
        if rt == "SetInputSettings":
            s = I[d["inputName"]]["settings"]
            if not d.get("overlay", True):
                s.clear()
            s.update(d["inputSettings"])
            return {}
        if rt == "SetInputAudioMonitorType":
            return {}
        if rt == "GetCurrentProgramScene":
            return {"currentProgramSceneName": self.program, "sceneName": self.program}
        if rt == "SetCurrentProgramScene":
            if d["sceneName"] not in S:
                raise ValueError(600)
            self.program = d["sceneName"]
            await self.emit("CurrentProgramSceneChanged", {"sceneName": self.program}, 1 << 2)
            return {}
        if rt == "GetStreamStatus":
            return {"outputActive": self.streaming, "outputReconnecting": False, "outputCongestion": 0.02,
                    "outputSkippedFrames": 0, "outputTotalFrames": 100}
        if rt in ("StartStream", "StopStream"):
            self.streaming = rt == "StartStream"
            await self.emit("StreamStateChanged", {"outputActive": self.streaming, "outputState":
                            "OBS_WEBSOCKET_OUTPUT_STARTED" if self.streaming else "OBS_WEBSOCKET_OUTPUT_STOPPED"}, 1 << 6)
            return {}
        if rt == "GetRecordStatus":
            import time as _t
            dur = (_t.time() - self.record_started_at) * 1000 if self.recording else 0
            dur = int(dur // (1000 / 60)) * (1000 / 60) - 33   # whole frames, ~2 still in the encoder
            return {"outputActive": self.recording, "outputDuration": max(0, int(dur))}
        if rt in ("StartRecord", "StopRecord"):
            import time as _t
            self.recording = rt == "StartRecord"
            if self.recording:
                self.record_started_at = _t.time()
            data = {"outputActive": self.recording, "outputState":
                    "OBS_WEBSOCKET_OUTPUT_STARTED" if self.recording else "OBS_WEBSOCKET_OUTPUT_STOPPED"}
            if not self.recording:
                prm = self.profiles[self.profile]["params"]
                if prm.get(("Output", "Mode")) == "Advanced":
                    folder, ext = prm.get(("AdvOut", "RecFilePath"), "C:/Videos"), prm.get(("AdvOut", "RecFormat2"), "mkv")
                else:
                    folder, ext = prm.get(("SimpleOutput", "FilePath"), "C:/Videos"), "mkv"
                data["outputPath"] = f"{folder}/Multicram test {self.name}.{ext}"
            await self.emit("RecordStateChanged", data, 1 << 6)
            return {}
        if rt == "GetStats":
            return {"renderTotalFrames": 1000, "renderSkippedFrames": 0, "outputSkippedFrames": 0}
        if rt == "GetMediaInputStatus":
            return {"mediaState": self.media_state}
        if rt == "TriggerMediaInputAction":
            return {}
        if rt == "GetProfileList":
            return {"currentProfileName": self.profile, "profiles": list(self.profiles)}
        if rt == "CreateProfile":
            if d["profileName"] in self.profiles:
                raise ValueError(601)
            self.profiles[d["profileName"]] = {"video": dict(self.video), "params": {}, "service": None}
            self.profile = d["profileName"]
            if self.config_dir:   # OBS makes a folder per profile with a basic.ini naming it
                import os as _os
                folder = _os.path.join(self.config_dir, "basic", "profiles", d["profileName"].replace(" ", "_"))
                _os.makedirs(folder, exist_ok=True)
                with open(_os.path.join(folder, "basic.ini"), "w", encoding="utf-8") as f:
                    f.write(f"[General]\nName={d['profileName']}\n")
                self.profiles[d["profileName"]]["dir"] = folder
            return {}
        if rt == "SetCurrentProfile":
            self.profile = d["profileName"]
            self.video = dict(self.profiles[self.profile]["video"])
            folder = self.profiles[self.profile].get("dir")
            if folder:            # OBS loads the recording encoder's settings when a profile loads
                import json as _json, os as _os
                fp = _os.path.join(folder, "recordEncoder.json")
                self.profiles[self.profile]["record_encoder"] = (
                    _json.load(open(fp, encoding="utf-8")) if _os.path.exists(fp) else None)
            return {}
        if rt == "GetProfileParameter":
            v = self.profiles[self.profile]["params"].get((d["parameterCategory"], d["parameterName"]))
            return {"parameterValue": v, "defaultParameterValue": None}
        if rt == "SetProfileParameter":
            self.profiles[self.profile]["params"][(d["parameterCategory"], d["parameterName"])] = d["parameterValue"]
            return {}
        if rt == "SetStreamServiceSettings":
            self.profiles[self.profile]["service"] = d
            return {}
        if rt == "GetInputMute":
            return {"inputMuted": I[d["inputName"]]["muted"]}
        if rt == "SetInputMute":
            I[d["inputName"]]["muted"] = d["inputMuted"]
            return {}
        if rt == "GetInputVolume":
            return {"inputVolumeDb": I[d["inputName"]]["vol"], "inputVolumeMul": 1.0}
        if rt == "SetInputVolume":
            I[d["inputName"]]["vol"] = d["inputVolumeDb"]
            return {}
        if rt == "SetInputAudioSyncOffset":
            if I[d["inputName"]]["kind"] in ("image_source",):
                raise ValueError(604)
            I[d["inputName"]]["sync"] = d["inputAudioSyncOffset"]
            return {}
        if rt == "GetSourceFilter":
            f = I[d["sourceName"]]["filters"].get(d["filterName"])
            if f is None:
                raise ValueError(600)
            return {"filterSettings": f}
        if rt in ("CreateSourceFilter", "SetSourceFilterSettings"):
            I[d["sourceName"]]["filters"][d["filterName"]] = d["filterSettings"]
            return {}
        if rt in ("GetInputAudioTracks", "SetInputAudioTracks"):
            inp = I[d["inputName"]]
            if inp["kind"] in ("image_source", "color_source_v3"):
                raise ValueError(604)
            if rt == "SetInputAudioTracks":
                inp["tracks"].update(d["inputAudioTracks"])
                return {}
            return {"inputAudioTracks": dict(inp["tracks"])}
        if rt == "GetInputPropertiesListPropertyItems":
            kind, prop = I[d["inputName"]]["kind"], d["propertyName"]
            fake = {("wasapi_input_capture", "device_id"): [("Default", "default"), ("Microphone (Shure MV7)", "{mv7}"),
                                                              ("Headset Microphone (Arctis 7)", "{arctis}")],
                    ("dshow_input", "video_device_id"): [("Logitech C920", "c920:usb1"), ("OBS Virtual Camera", "obsvc")],
                    ("game_capture", "window"): [("[Oblivion.exe]: Oblivion", "Oblivion:Oblivion:Oblivion.exe"),
                                                  ("[obs64.exe]: OBS 31.0", "OBS 31.0:Qt:obs64.exe"),
                                                  ("[eldenring.exe]: ELDEN RING", "ELDEN RING:ELDEN RING:eldenring.exe")],
                    ("window_capture", "window"): [("[Discord.exe]: Discord", "Discord:Chrome:Discord.exe"),
                                                    ("[Oblivion.exe]: Oblivion", "Oblivion:Oblivion:Oblivion.exe")],
                    ("monitor_capture", "monitor_id"): [("Display 1: 2560x1440 @ 0,0 (Primary)", "DISPLAY1")],
                    ("wasapi_process_output_capture", "window"): [("[Oblivion.exe]: Oblivion", "Oblivion:Oblivion:Oblivion.exe"),
                                                                    ("[Spotify.exe]: Spotify", "Spotify:Chrome:Spotify.exe")],
                    ("wasapi_output_capture", "device_id"): [("Default", "default"), ("Speakers (Realtek)", "{rt}")]}
            if (kind, prop) not in fake:
                raise ValueError(600)
            return {"propertyItems": [{"itemName": n, "itemValue": v, "itemEnabled": True} for n, v in fake[(kind, prop)]]}
        if rt == "RemoveInput":
            I.pop(d["inputName"])
            for sc in S.values():
                sc[:] = [it for it in sc if it["sourceName"] != d["inputName"]]
            return {}
        if rt == "RemoveScene":
            S.pop(d["sceneName"])
            for sc in S.values():
                sc[:] = [it for it in sc if it["sourceName"] != d["sceneName"]]
            return {}
        if rt == "GetSourceScreenshot":
            return {"imageData": "data:image/jpg;base64," + self.frame_b64(d["sourceName"], d.get("imageWidth", 640))}
        if rt == "OpenSourceProjector":
            self.projectors.append(d["sourceName"])
            return {}
        raise ValueError(204)

    def frame_b64(self, name, w):
        import io
        from PIL import Image, ImageDraw
        h = w * 9 // 16
        img = Image.new("RGB", (w, h), (40, 70, 110) if "Cam" in name else (60, 90, 50))
        dr = ImageDraw.Draw(img)
        dr.ellipse((w * .38, h * .2, w * .62, h * .65), fill=(220, 180, 150))
        dr.rectangle((w * .28, h * .62, w * .72, h), fill=(30, 30, 35))
        dr.text((10, 10), name, fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=70)
        return base64.b64encode(buf.getvalue()).decode()

    async def ws_handler(self, request):
        ws = web.WebSocketResponse(protocols=("obswebsocket.json",))
        await ws.prepare(request)
        salt, challenge = base64.b64encode(os.urandom(8)).decode(), base64.b64encode(os.urandom(8)).decode()
        await ws.send_json({"op": 0, "d": {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1,
                                            "authentication": {"salt": salt, "challenge": challenge}}})
        ident = await ws.receive_json()
        secret = base64.b64encode(hashlib.sha256((self.password + salt).encode()).digest())
        expect = base64.b64encode(hashlib.sha256(secret + challenge.encode()).digest()).decode()
        if ident["d"].get("authentication") != expect:
            await ws.close(code=4009)
            return ws
        ws._subs = ident["d"].get("eventSubscriptions", 0x7FF)
        await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
        self.clients.append(ws)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    break
                m = json.loads(msg.data)
                if m["op"] == 6:
                    await ws.send_json({"op": 7, "d": await self._one(m["d"])})
                elif m["op"] == 8:
                    res = [await self._one({"requestType": r["requestType"], "requestData": r.get("requestData", {}),
                                            "requestId": ""}) for r in m["d"]["requests"]]
                    await ws.send_json({"op": 9, "d": {"requestId": m["d"]["requestId"], "results": res}})
        finally:
            self.clients.remove(ws)
        return ws

    async def _one(self, d):
        rt = d["requestType"]
        try:
            data = await self.handle(rt, d.get("requestData") or {})
            return {"requestType": rt, "requestId": d["requestId"],
                    "requestStatus": {"result": True, "code": 100}, "responseData": data}
        except Exception as e:
            code = e.args[0] if e.args and isinstance(e.args[0], int) else 500
            return {"requestType": rt, "requestId": d["requestId"],
                    "requestStatus": {"result": False, "code": code, "comment": f"mock: {e!r}"}}

    async def start(self):
        app = web.Application()
        app.router.add_get("/", self.ws_handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", self.port).start()

    async def kick_all(self):
        for ws in list(self.clients):
            await ws.close()
