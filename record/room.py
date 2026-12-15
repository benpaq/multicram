"""Record mode rooms: one host + up to 5 guests, each recording locally in their own OBS.

The host's Multicram runs the room on the same public port as live mode (TCP 9001,
path /record). Guests join with an MCRR- invite. The host sees everyone's readiness,
disk space, mono check, a small low-fps preview and MIC/GAME meters, then starts and
stops every recording together. Starts are lined up with a measured clock offset per
guest, and a session log (who, which file, exact start times) is saved at the end.
"""
import asyncio
import base64
import hmac
import json
import os
import secrets
import time

import aiohttp
from aiohttp import web

from record.rig import RecordRig, default_folder, FORMATS, QUALITY, REC_SUMMARY

MAX_GUESTS = 5
INVITE_PREFIX = "MCRR-"


def make_record_invite(host, port, token):
    raw = json.dumps({"h": host, "c": port, "t": token}, separators=(",", ":"))
    return INVITE_PREFIX + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def parse_record_invite(code):
    code = (code or "").strip()
    if code.startswith("MCR1-"):
        raise ValueError("That's a livestream invite. For recording, the host copies the code from the Record tab (it starts with MCRR-).")
    if not code.startswith(INVITE_PREFIX):
        raise ValueError("That doesn't look like a recording invite (it should start with MCRR-).")
    body = code[len(INVITE_PREFIX):]
    body += "=" * (-len(body) % 4)
    d = json.loads(base64.urlsafe_b64decode(body.encode()))
    return {"host": d["h"], "port": int(d["c"]), "token": d["t"]}


class Peer:
    def __init__(self, pid, ws, name):
        self.pid, self.ws, self.name = pid, ws, name
        self.status = {}
        self.mic_db = self.game_db = -100.0
        self.frame, self.frame_at = None, 0.0
        self.samples = []        # (rtt, offset, when) readings
        self.offset = 0.0        # guest clock - host clock, seconds
        self.rtt = None
        self.rec = {}            # {"started": host-clock epoch, "file": path}
        self.picked = None       # the game they said they're recording (asked when Record is pressed)
        self.clock_err_ms = None

    def add_sample(self, rtt, offset):
        now = time.time()
        self.samples = (self.samples + [(rtt, offset, now)])[-40:]
        fresh = [x for x in self.samples if now - x[2] < 30] or self.samples
        best = min(fresh)  # the fastest recent round trip gives the cleanest clock reading
        self.rtt, self.offset = round(best[0] * 1000), best[1]
        self.clock_err_ms = round(best[0] * 500, 1)   # the reading can't be off by more than half that trip


class RecordRoom:
    """Everything Record mode does on one PC, as host or as guest."""

    def __init__(self, cfg, save, public_info, note=print):
        """public_info(): -> (public_host, control_port), from the live host settings."""
        self.cfg = cfg
        self.save = save
        self.public_info = public_info
        self.messages = []
        self.rig = RecordRig(cfg, save, self.note)
        self._note = note
        self.role = cfg.get("rec_role", "")        # "" | "host" | "guest"
        cfg.setdefault("rec_folder", default_folder())
        cfg.setdefault("rec_name", "")
        if not cfg.get("rec_token"):
            cfg["rec_token"] = secrets.token_urlsafe(18)
        # host side
        self.open = False
        self.peers = {}
        self.session = None      # {"state": "idle|arming|recording|stopping", ...}
        self.preview_fps = int(cfg.get("rec_preview_fps", 2))
        # guest side
        self.link_status = "offline"
        self.host_info = {}
        self._ws = None
        self._tasks = []
        self.ui_clients = set()
        self.busy_elsewhere = lambda: ""   # set by the app: non-empty reason when live mode is using OBS
        self.pick_request = False          # guest: the host asked which game we're recording
        self._starter = None

    def note(self, msg):
        self.messages = (self.messages + [time.strftime("%H:%M:%S ") + msg])[-12:]
        self._note(msg)

    # ================================================================ HOST
    def invite(self):
        host, port = self.public_info()
        return make_record_invite(host or "YOUR-PUBLIC-IP", port, self.cfg["rec_token"])

    async def open_room(self):
        self.open, self.role = True, "host"
        self.cfg["rec_role"] = "host"
        self.save()
        self.note("Recording room open")
        if not any(t for t in self._tasks if not t.done()):
            self._tasks = [asyncio.create_task(self._host_loop())]

    async def close_room(self):
        if self.session and self.session.get("state") == "recording":
            await self.record_stop()
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "leave"})
            await p.ws.close()
        self.peers.clear()
        await self.rig.leave()
        self.open = False
        for t in self._tasks:
            t.cancel()
        self._tasks = []
        self.note("Recording room closed; everyone's OBS is back to normal")

    async def ws_handler(self, request):
        """Public endpoint /record (guests connect here)."""
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=4 << 20)
        await ws.prepare(request)
        try:
            hello = await asyncio.wait_for(ws.receive_json(), 5)
        except Exception:
            await ws.close()
            return ws
        if not self.open:
            await ws.send_json({"type": "error", "message": "The host hasn't opened a recording room yet."})
            await ws.close()
            return ws
        if hello.get("type") != "hello" or not hmac.compare_digest(str(hello.get("token", "")), self.cfg["rec_token"]):
            await ws.send_json({"type": "error", "message": "Bad recording invite. Ask the host for the current one."})
            await ws.close()
            return ws
        if hello.get("probe"):
            await ws.send_json({"type": "welcome", "probe": True})
            await ws.close()
            return ws
        pid = str(hello.get("pid") or secrets.token_hex(4))
        old = self.peers.get(pid)
        if old is None and len(self.peers) >= MAX_GUESTS:
            await ws.send_json({"type": "error", "message": f"The room is full ({MAX_GUESTS} guests)."})
            await ws.close()
            return ws
        if self.busy_session() and old is None:
            await ws.send_json({"type": "error", "message": "The host is starting or running a recording. Join when they stop."})
            await ws.close()
            return ws
        if old:
            await old.ws.close()
        peer = Peer(pid, ws, (hello.get("name") or "Guest")[:30])
        if old:
            peer.rec, peer.offset, peer.samples, peer.picked = old.rec, old.offset, old.samples, old.picked
        self.peers[pid] = peer
        self.note(f"{peer.name} joined the room")
        await ws.send_json({"type": "welcome", "pid": pid, **self.format_msg()})
        await ws.send_json({"type": "preview_sub", "fps": self.preview_fps})
        if self.session and self.session.get("state") == "picking" and not peer.picked:
            await ws.send_json({"type": "pick_game"})
        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.BINARY:
                    peer.frame, peer.frame_at = msg.data, time.monotonic()
                    continue
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                t = m.get("type")
                if t == "status":
                    peer.status = m.get("status", {})
                    peer.name = (m.get("name") or peer.name)[:30]
                elif t == "meters":
                    peer.mic_db, peer.game_db = float(m.get("mic", -100)), float(m.get("game", -100))
                elif t == "pong":
                    now = time.time()
                    rtt = now - float(m["t"])
                    peer.add_sample(rtt, float(m["g"]) - (float(m["t"]) + rtt / 2))
                elif t == "picked":
                    peer.picked = (m.get("label") or "their game")[:80]
                    self.note(f"{peer.name} is recording {peer.picked}")
                elif t == "rec":
                    if m.get("state") == "started":
                        peer.rec["started"] = float(m["at"]) - peer.offset  # into host clock
                        peer.rec["plugin"] = bool(m.get("plugin"))
                    elif m.get("state") == "stopped":
                        peer.rec["file"] = m.get("file", "")
        finally:
            if self.peers.get(pid) is peer:
                self.peers.pop(pid, None)
                self.note(f"{peer.name} left the room")
        return ws

    def format_msg(self):
        r = self.rig
        return {"format": r.format, "fps": r.fps, "quality": r.quality}

    async def set_format(self, fmt, fps, quality):
        await self.rig.set_format(fmt, fps, quality)
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "format", **self.format_msg()})

    async def set_preview_fps(self, fps):
        self.preview_fps = max(1, min(4, int(fps)))
        self.cfg["rec_preview_fps"] = self.preview_fps
        self.save()
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "preview_sub", "fps": self.preview_fps})

    def everyone_ready(self):
        problems = []
        ok, why = self.rig.ready()
        if not ok:
            problems.append("You: " + ", ".join(why))
        for p in self.peers.values():
            st = p.status
            if not st.get("ready"):
                problems.append(f"{p.name}: " + (", ".join(st.get("missing") or []) or "not ready yet"))
            elif st.get("format") != self.rig.format:
                problems.append(f"{p.name}: still switching format")
        return not problems, problems

    def busy_session(self):
        return bool(self.session and self.session.get("state") in ("picking", "arming", "countdown", "recording", "stopping"))

    async def record_start(self):
        """Step 1: ask everyone which game they're recording. They can open it now; nobody needs it open during setup."""
        if self.busy_session():
            return
        ok, problems = self.everyone_ready()
        if not ok:
            raise RuntimeError("Not everyone is ready: " + "; ".join(problems))
        self.rig.picked = None if self.rig.pick_target() else "Whole screen"
        for p in self.peers.values():
            p.picked = None
            p.rec = {}
        self.session = {"state": "picking"}
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "pick_game"})
        self.note("Asked everyone which game they're recording")
        self._starter = asyncio.create_task(self._start_when_picked())

    def still_picking(self):
        out = [] if self.rig.picked else [self.cfg.get("rec_name") or "You"]
        return out + [p.name for p in self.peers.values() if not p.picked]

    async def _start_when_picked(self):
        while self.session and self.session.get("state") == "picking":
            if not self.still_picking():
                break
            await asyncio.sleep(0.2)
        else:
            return  # cancelled
        try:
            await self._arm_and_start()
        except Exception as e:
            self.session = {"state": "idle", "error": str(e)}
            self.note(str(e))

    async def record_cancel(self):
        if self.session and self.session.get("state") == "picking":
            self.session = None
            for p in list(self.peers.values()):
                await self._send(p.ws, {"type": "pick_cancel"})
            self.note("Recording cancelled before it started")

    async def pick_game(self, value):
        label = await self.rig.pick_game(value)
        if self.role == "guest":
            await self._send(self._ws, {"type": "picked", "label": label})
        self.note(f"Recording {label}")
        return label

    async def _arm_and_start(self):
        """Step 2 (automatic once everyone has picked): switch every OBS into recording mode, start together."""
        self.session = {"state": "arming", "started": None}
        # 1. everyone switches OBS into recording mode
        await self.rig.enter()
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "enter"})
        deadline = time.time() + 20
        while time.time() < deadline and not all(p.status.get("inside") for p in self.peers.values()):
            await asyncio.sleep(0.2)
        late = [p.name for p in self.peers.values() if not p.status.get("inside")]
        if late:
            raise RuntimeError("These PCs couldn't switch OBS into recording mode: " + ", ".join(late))
        # 2. fresh clock readings right now (clocks drift a little over a session)
        await self._sync_burst()
        # 3. one shared moment, converted into each PC's own clock; everyone counts down 3-2-1 to it
        at = time.time() + 3.6
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "record", "action": "start", "at": at + p.offset})
        self.session.update(state="countdown", at=at, started=at)
        await self.rig.start(at)
        self.session["state"] = "recording"
        self.note("Recording started for everyone")

    async def _sync_burst(self):
        for _ in range(10):
            for p in list(self.peers.values()):
                await self._send(p.ws, {"type": "ping", "t": time.time()})
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.4)

    async def record_stop(self):
        if not self.session:
            return
        if self.session.get("state") == "picking":
            return await self.record_cancel()
        self.session["state"] = "stopping"
        for p in list(self.peers.values()):
            await self._send(p.ws, {"type": "record", "action": "stop"})
        await self.rig.stop()
        deadline = time.time() + 10
        while time.time() < deadline and any(not p.rec.get("file") for p in self.peers.values()):
            await asyncio.sleep(0.2)
        log = self.write_session_log()
        self.session = {"state": "done", "log": log}
        self.note("Recording stopped. Session log saved")

    def write_session_log(self):
        """Who recorded what, and how far each file's start is from the first one (for lining up in your editor)."""
        parts = [{"name": self.cfg.get("rec_name") or "Host", "role": "host", "file": self.rig.last_file,
                  "started": self.rig.file_start or self.rig.rec_started, "game": self.rig.picked,
                  "start_measured_by": "OBS plugin (first frame)" if self.rig.used_plugin
                  else "OBS record duration"}]
        for p in self.peers.values():
            parts.append({"name": p.name, "role": "guest", "file": p.rec.get("file", "(on their PC)"),
                          "started": p.rec.get("started"), "game": p.picked,
                          "start_measured_by": "OBS plugin (first frame)" if p.rec.get("plugin") else "OBS record duration", "clock_offset_ms": round(p.offset * 1000),
                          "ping_ms": p.rtt, "clock_error_ms": p.clock_err_ms})
        starts = [x["started"] for x in parts if x.get("started")]
        first = min(starts) if starts else None
        for x in parts:
            x["starts_after_first_ms"] = round((x["started"] - first) * 1000) if first and x.get("started") else None
        spread = round((max(starts) - first) * 1000) if len(starts) > 1 else 0
        log = {"app": "Multicram", "format": self.rig.format, "fps": self.rig.fps, "settings": REC_SUMMARY,
               "tracks": {"1": "MIC", "2": "GAME"}, "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "start_spread_ms": spread,
               "how_starts_are_measured": "each PC's first-frame time from OBS (now minus recorded duration), "
                                          "converted to the host's clock with a ping-corrected clock offset",
               "participants": parts}
        try:
            folder = self.cfg.get("rec_folder") or default_folder()
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime("Multicram session %Y-%m-%d %H-%M-%S.json"))
            with open(path, "w", encoding="utf-8") as f:
                json.dump(log, f, indent=2)
            log["log_path"] = path
        except OSError as e:
            log["log_path"] = f"(couldn't save: {e})"
        return log

    async def _host_loop(self):
        n = 0
        while True:
            await asyncio.sleep(0.5)
            n += 1
            if n % 4 == 0:
                for p in list(self.peers.values()):
                    await self._send(p.ws, {"type": "ping", "t": time.time()})
            if n % 6 == 0 and not self.rig.obs:
                await self.rig.ensure_obs()

    def host_state(self):
        r = self.rig
        people = [{"pid": "host", "name": (self.cfg.get("rec_name") or "You"), "me": True, **r.status(),
                   "ping": None}]
        for p in self.peers.values():
            people.append({"pid": p.pid, "name": p.name, "me": False, **p.status,
                           "mic_db": p.mic_db, "game_db": p.game_db, "ping": p.rtt, "picked": p.picked,
                           "has_frame": p.frame is not None and time.monotonic() - p.frame_at < 10})
        ok, problems = self.everyone_ready()
        return {"open": self.open, "invite": self.invite(), "people": people, "max_guests": MAX_GUESTS,
                "all_ready": ok, "problems": problems, "session": self._session_view(),
                "format": r.format, "fps": r.fps, "quality": r.quality, "preview_fps": self.preview_fps,
                "formats": {k: list(v) for k, v in FORMATS.items()}, "qualities": list(QUALITY)}

    def _session_view(self):
        s = self.session
        if not s:
            return {"state": "idle"}
        v = {"state": s["state"]}
        if s["state"] == "recording":
            v["elapsed"] = max(0, int(time.time() - s["started"]))
        if s["state"] == "picking":
            v["waiting"] = self.still_picking()
        if s.get("error"):
            v["error"] = s["error"]
        if s.get("log"):
            v["log"] = s["log"]
        return v

    async def preview_jpeg(self, pid):
        if pid == "host":
            return await self.rig.preview(320)
        p = self.peers.get(pid)
        return p.frame if p else None

    # ================================================================ GUEST
    async def join(self, invite, name):
        inv = parse_record_invite(invite)
        self.cfg.update(rec_role="guest", rec_invite=invite.strip(), rec_name=(name or "").strip()[:30] or "Guest")
        self.cfg.setdefault("rec_pid", secrets.token_hex(4))
        self.role = "guest"
        self.save()
        for t in self._tasks:
            t.cancel()
        self._tasks = [asyncio.create_task(self._guest_loop(inv)), asyncio.create_task(self._guest_reporter())]

    async def leave_room(self):
        for t in self._tasks:
            t.cancel()
        self._tasks = []
        if self._ws is not None:
            await self._ws.close()
        self._ws = None
        await self.rig.leave()
        self.link_status = "offline"
        self.note("Left the recording room; your OBS is back to normal")

    async def _guest_loop(self, inv):
        url = f"ws://{inv['host']}:{inv['port']}/record"
        while True:
            self.link_status = "connecting"
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.ws_connect(url, heartbeat=5, timeout=aiohttp.ClientWSTimeout(ws_close=5),
                                            max_msg_size=4 << 20) as ws:
                        self._ws = ws
                        await ws.send_json({"type": "hello", "token": inv["token"], "name": self.cfg["rec_name"],
                                            "pid": self.cfg["rec_pid"]})
                        async for msg in ws:
                            if msg.type != aiohttp.WSMsgType.TEXT:
                                break
                            if await self._guest_message(json.loads(msg.data)) == "stop":
                                return
            except asyncio.CancelledError:
                raise
            except Exception:
                self.link_status = f"can't reach the host at {inv['host']} (TCP {inv['port']}); retrying"
            self._ws = None
            if self.link_status == "in room":
                self.link_status = "lost the host; retrying"
            await asyncio.sleep(2)

    async def _guest_message(self, m):
        t, rig = m.get("type"), self.rig
        if t == "welcome":
            self.link_status = "in room"
            self.host_info = m
            await rig.set_format(m.get("format"), m.get("fps"), m.get("quality"))
            self.note("Joined the recording room")
        elif t == "error":
            self.link_status = m.get("message", "The host refused")
            self.note(self.link_status)
            await asyncio.sleep(3)
        elif t == "format":
            await rig.set_format(m.get("format"), m.get("fps"), m.get("quality"))
            self.host_info.update(m)
        elif t == "ping":
            await self._send(self._ws, {"type": "pong", "t": m["t"], "g": time.time()})
        elif t == "preview_sub":
            self.preview_fps = max(1, min(4, int(m.get("fps", 2))))
        elif t == "pick_game":
            self.pick_request = True
            self.rig.picked = None
            if not self.rig.pick_target():      # whole screen without game sound: nothing to ask
                await self.pick_game(None)
            else:
                self.note("The host pressed Record. Pick the game you're recording")
        elif t == "pick_cancel":
            self.pick_request = False
            self.note("The host cancelled the recording")
        elif t == "enter":
            self.pick_request = False
            try:
                await rig.enter()
            except Exception as e:
                rig.error = str(e)
                self.note(f"Couldn't switch OBS into recording mode: {e}")
        elif t == "record":
            if m.get("action") == "start":
                self.rig.countdown_at = float(m["at"])
                asyncio.create_task(self._guest_start(float(m["at"])))
            else:
                await rig.stop()
                await self._send(self._ws, {"type": "rec", "state": "stopped", "file": rig.last_file})
        elif t == "leave":
            await rig.leave()
            self.link_status = "the host closed the room"
            self.note("The host closed the room; your OBS is back to normal")
            return "stop"

    async def _guest_start(self, at):
        try:
            await self.rig.start(at)
            for _ in range(50):
                if self.rig.recording and self.rig.rec_started:
                    break
                await asyncio.sleep(0.1)
            await self._send(self._ws, {"type": "rec", "state": "started", "plugin": self.rig.used_plugin,
                                        "at": self.rig.file_start or self.rig.rec_started or time.time()})
        except Exception as e:
            self.rig.error = f"Recording didn't start: {e}"

    async def _guest_reporter(self):
        n = 0
        last_frame = 0.0
        while True:
            await asyncio.sleep(0.1)
            n += 1
            ws = self._ws
            if ws is None or ws.closed:
                if n % 30 == 0:
                    await self.rig.ensure_obs()
                continue
            await self._send(ws, {"type": "meters", "mic": round(self.rig.mic_db, 1), "game": round(self.rig.game_db, 1)})
            if n % 20 == 0:
                st = self.rig.status()
                st.update(await self.rig.stats())
                await self._send(ws, {"type": "status", "name": self.cfg.get("rec_name"), "status": st})
                if not self.rig.obs:
                    await self.rig.ensure_obs()
            if time.monotonic() - last_frame >= 1 / max(1, self.preview_fps):
                last_frame = time.monotonic()
                jpg = await self.rig.preview(320)
                if jpg:
                    try:
                        await ws.send_bytes(jpg)
                    except Exception:
                        pass

    def guest_state(self):
        st = self.rig.status()
        return {"link": self.link_status, "host": self.host_info, "rig": st, "invite": self.cfg.get("rec_invite", ""),
                "picking": self.pick_request and not self.rig.recording,
                "name": self.cfg.get("rec_name", ""), "recording": self.rig.recording,
                "elapsed": int(time.time() - self.rig.rec_started) if self.rig.recording and self.rig.rec_started else None}

    # ================================================================ shared
    async def _send(self, ws, obj):
        if ws is not None and not ws.closed:
            try:
                await ws.send_json(obj)
            except Exception:
                pass

    def state(self):
        base = {"role": self.role, "messages": self.messages, "busy_elsewhere": self.busy_elsewhere(),
                "me": self.rig.status(), "folder": self.cfg.get("rec_folder", ""), "name": self.cfg.get("rec_name", ""),
                "encoder": self.cfg.get("rec_encoder", "NVIDIA (NVENC)"), "theme": None}
        ca = self.rig.countdown_at
        base["countdown_at"] = ca if ca and -6 < time.time() - ca < 1.2 else None
        if self.role == "host":
            base["host"] = self.host_state()
            base["pick"] = {"open": bool(self.session and self.session.get("state") == "picking"),
                            "picked": self.rig.picked, "waiting": self.still_picking(), "host": True}
        elif self.role == "guest":
            base["guest"] = self.guest_state()
            base["pick"] = {"open": self.pick_request and not self.rig.recording,
                            "picked": self.rig.picked, "host": False}
        return base
