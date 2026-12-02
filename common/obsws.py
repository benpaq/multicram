"""Minimal async obs-websocket v5 client (OBS 28+ has the server built in).

Only depends on aiohttp. Handles auth, requests, events, reconnects and the
high-volume InputVolumeMeters event used for talk detection.
"""
import asyncio
import base64
import hashlib
import json
import math
import os
import uuid

import aiohttp

# Event subscription bits (obs-websocket v5 protocol)
SUB_GENERAL = 1 << 0
SUB_CONFIG = 1 << 1
SUB_SCENES = 1 << 2
SUB_INPUTS = 1 << 3
SUB_TRANSITIONS = 1 << 4
SUB_FILTERS = 1 << 5
SUB_OUTPUTS = 1 << 6
SUB_SCENE_ITEMS = 1 << 7
SUB_MEDIA_INPUTS = 1 << 8
SUB_VENDORS = 1 << 9
SUB_UI = 1 << 10
SUB_ALL_LOW = 0x7FF
SUB_INPUT_VOLUME_METERS = 1 << 16

# Inputs that only carry audio (no Render Delay filter possible)
AUDIO_ONLY_KINDS = {
    "wasapi_input_capture", "wasapi_output_capture", "wasapi_process_output_capture",
    "coreaudio_input_capture", "coreaudio_output_capture",
    "pulse_input_capture", "pulse_output_capture", "sck_audio_capture",
}
DESKTOP_AUDIO_KINDS = {"wasapi_output_capture", "coreaudio_output_capture", "pulse_output_capture"}


class OBSError(Exception):
    def __init__(self, request, code, comment):
        super().__init__(f"{request} failed ({code}): {comment}")
        self.request, self.code, self.comment = request, code, comment


def read_local_obs_ws_config():
    """Read OBS's own obs-websocket config so users never type a password.

    Returns dict(port, password, enabled) or None if not found.
    """
    candidates = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(os.path.join(appdata, "obs-studio", "plugin_config", "obs-websocket", "config.json"))
    home = os.path.expanduser("~")
    candidates += [
        os.path.join(home, "Library", "Application Support", "obs-studio", "plugin_config", "obs-websocket", "config.json"),
        os.path.join(home, ".config", "obs-studio", "plugin_config", "obs-websocket", "config.json"),
    ]
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            return {
                "port": int(cfg.get("server_port", 4455)),
                "password": cfg.get("server_password", "") if cfg.get("auth_required", True) else "",
                "enabled": bool(cfg.get("server_enabled", False)),
                "path": path,
            }
        except (OSError, ValueError):
            continue
    return None


def enable_local_obs_ws(cfg_path):
    """Turn the websocket server on in OBS's config (takes effect next OBS launch)."""
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["server_enabled"] = True
    if not cfg.get("server_password"):
        cfg["server_password"] = base64.urlsafe_b64encode(os.urandom(12)).decode()
        cfg["auth_required"] = True
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4)


def mul_to_db(mul):
    return -100.0 if mul <= 0 else 20.0 * math.log10(mul)


class OBSClient:
    def __init__(self, host="127.0.0.1", port=4455, password="", subs=SUB_ALL_LOW, name="obs"):
        self.url = f"ws://{host}:{port}"
        self.password = password or ""
        self.subs = subs
        self.name = name
        self._session = None
        self._ws = None
        self._pending = {}
        self._handlers = {}
        self._reader = None
        self.connected = asyncio.Event()
        self.rpc_version = 1

    # ---------- events ----------
    def on(self, event_type, fn):
        """Register async or sync handler: fn(event_data_dict)."""
        self._handlers.setdefault(event_type, []).append(fn)

    async def _guard(self, coro, etype):
        try:
            await coro
        except Exception as e:
            print(f"[{self.name}] handler error for {etype}: {e!r}")

    async def _dispatch(self, etype, data):
        for fn in list(self._handlers.get(etype, [])):
            try:
                res = fn(data)
                if asyncio.iscoroutine(res):
                    # run async handlers beside the reader: a handler that calls OBS
                    # would otherwise wait forever for a reply only the reader can deliver
                    asyncio.create_task(self._guard(res, etype))
            except Exception as e:  # never let a handler kill the reader
                print(f"[{self.name}] handler error for {etype}: {e!r}")

    # ---------- connection ----------
    async def connect(self, timeout=5.0):
        if self._session is None:
            self._session = aiohttp.ClientSession()
        self._ws = await self._session.ws_connect(self.url, protocols=("obswebsocket.json",),
                                                  timeout=aiohttp.ClientWSTimeout(ws_close=timeout),
                                                  max_msg_size=0, heartbeat=10)
        hello = await asyncio.wait_for(self._ws.receive_json(), timeout)
        if hello.get("op") != 0:
            raise ConnectionError("OBS did not send Hello")
        d = hello["d"]
        identify = {"rpcVersion": self.rpc_version, "eventSubscriptions": self.subs}
        if "authentication" in d:
            if not self.password:
                raise PermissionError("OBS websocket needs a password")
            a = d["authentication"]
            secret = base64.b64encode(hashlib.sha256((self.password + a["salt"]).encode()).digest())
            auth = base64.b64encode(hashlib.sha256(secret + a["challenge"].encode()).digest()).decode()
            identify["authentication"] = auth
        await self._ws.send_json({"op": 1, "d": identify})
        msg = await asyncio.wait_for(self._ws.receive(), timeout)
        if msg.type != aiohttp.WSMsgType.TEXT:
            raise PermissionError("OBS rejected the connection (wrong websocket password?)")
        ident = json.loads(msg.data)
        if ident.get("op") != 2:
            raise ConnectionError("OBS did not identify the session")
        self.connected.set()
        self._reader = asyncio.create_task(self._read_loop())

    async def _read_loop(self):
        try:
            async for msg in self._ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    break
                m = json.loads(msg.data)
                op, d = m.get("op"), m.get("d", {})
                if op == 7:  # RequestResponse
                    fut = self._pending.pop(d.get("requestId"), None)
                    if fut and not fut.done():
                        fut.set_result(d)
                elif op == 9:  # RequestBatchResponse
                    fut = self._pending.pop(d.get("requestId"), None)
                    if fut and not fut.done():
                        fut.set_result(d)
                elif op == 5:  # Event
                    await self._dispatch(d.get("eventType"), d.get("eventData") or {})
        finally:
            self.connected.clear()
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError("OBS connection closed"))
            self._pending.clear()
            await self._dispatch("__disconnected__", {})

    async def close(self):
        try:
            if self._ws is not None:
                await self._ws.close()
            if self._reader:
                await asyncio.wait([self._reader], timeout=2)
        finally:
            if self._session is not None:
                await self._session.close()
            self._session = None
            self.connected.clear()

    @property
    def is_connected(self):
        return self.connected.is_set() and self._ws is not None and not self._ws.closed

    # ---------- requests ----------
    async def call(self, request_type, data=None, timeout=10.0):
        if not self.is_connected:
            raise ConnectionError("Not connected to OBS")
        rid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        payload = {"requestType": request_type, "requestId": rid}
        if data is not None:
            payload["requestData"] = data
        await self._ws.send_json({"op": 6, "d": payload})
        resp = await asyncio.wait_for(fut, timeout)
        st = resp.get("requestStatus", {})
        if not st.get("result"):
            raise OBSError(request_type, st.get("code"), st.get("comment", ""))
        return resp.get("responseData") or {}

    async def call_batch(self, requests, timeout=10.0):
        """Run several requests back-to-back inside OBS (SerialRealtime).
        requests: list of (requestType, requestData)."""
        if not self.is_connected:
            raise ConnectionError("Not connected to OBS")
        rid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        await self._ws.send_json({"op": 8, "d": {
            "requestId": rid, "haltOnFailure": False, "executionType": 0,
            "requests": [{"requestType": t, "requestData": d or {}} for t, d in requests]}})
        resp = await asyncio.wait_for(fut, timeout)
        return resp.get("results", [])

    async def try_call(self, request_type, data=None):
        try:
            return await self.call(request_type, data)
        except OBSError:
            return None

    # ---------- helpers used by both apps ----------
    async def scene_names(self):
        r = await self.call("GetSceneList")
        return [s["sceneName"] for s in reversed(r.get("scenes", []))]

    async def input_list(self):
        r = await self.call("GetInputList")
        return r.get("inputs", [])

    async def ensure_scene(self, name):
        if name not in await self.scene_names():
            await self.call("CreateScene", {"sceneName": name})

    async def scene_item_id(self, scene, source):
        r = await self.try_call("GetSceneItemId", {"sceneName": scene, "sourceName": source})
        return r["sceneItemId"] if r else None

    async def ensure_scene_item(self, scene, source):
        sid = await self.scene_item_id(scene, source)
        if sid is None:
            r = await self.call("CreateSceneItem", {"sceneName": scene, "sourceName": source, "sceneItemEnabled": True})
            sid = r["sceneItemId"]
        return sid

    async def set_transform(self, scene, item_id, **t):
        await self.call("SetSceneItemTransform", {"sceneName": scene, "sceneItemId": item_id, "sceneItemTransform": t})
