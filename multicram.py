"""Multicram: one app, three tabs.
Host = your OBS goes live. Guest = you join someone else's show. Record = offline multicam recordings."""
import asyncio
import json
import os
import sys
import threading
import time
import webbrowser

from aiohttp import web

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "guest"))

import host.multicram_host as H  # noqa: E402
from multicram_guest import GuestServer  # noqa: E402
from app_shell import SHELL_HTML  # noqa: E402
from record.room import RecordRoom  # noqa: E402
from record.record_ui import RECORD_HTML  # noqa: E402
from common.updater import Updater, cleanup_old  # noqa: E402
from common.obs_plugin import PluginLink  # noqa: E402

PORT = H.DEFAULT_DOCK_PORT  # 8787: the window and the OBS dock (http://127.0.0.1:8787/host/)


def app_dir():
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else ROOT


class Shared(dict):
    """App-wide settings shared by both tabs and the OBS dock."""
    path = os.path.join(app_dir(), "multicram.json")

    def __init__(self):
        super().__init__(theme="system", tab="")
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.update({k: v for k, v in json.load(f).items() if k in ("theme", "tab")})
        except (OSError, ValueError):
            pass

    def set(self, key, value):
        self[key] = value
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
        except OSError:
            pass


class JsonFile(dict):
    """A dict saved to disk (Record mode settings)."""

    def __init__(self, path):
        super().__init__()
        self.path = path
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.update(json.load(f))
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            pass


class MulticramApp:
    record_path = os.path.join(app_dir(), "multicram_record.json")

    def __init__(self, port=PORT):
        self.port = port
        self.shared = Shared()
        hcfg = H.load_config()
        self.host = H.HostApp(hcfg)
        self.guest = GuestServer()
        self.host.shared = self.guest.shared = self.shared
        self.rcfg = JsonFile(self.record_path)
        self.room = RecordRoom(self.rcfg, self.rcfg.save, lambda: (self.host.cfg.get("public_host"),
                                                                    self.host.cfg["control_port"]), note=H.log)
        self.updater = Updater(note=H.log)
        self.plugin = PluginLink(self.rcfg, self.dock_status, self.plugin_action, self.mono_inputs, note=H.log)
        in_room = lambda: self.room.rig.inside or self.room.open or self.room.role == "guest" and self.room.link_status == "in room"  # noqa: E731
        self.host.guest_busy = lambda: self.guest.core.active or self.guest.core.busy or in_room()
        self.guest.hosting_busy = lambda: self.host.enabled or in_room()
        self.room.busy_elsewhere = lambda: ("This PC is hosting a live show (Host tab). Turn hosting off first." if self.host.enabled else
                                            "This PC is connected as a live guest (Guest tab). Disconnect first."
                                            if self.guest.core.active else "")
        self.host.public_ensure = self.ensure_public
        self._public = None
        self.rec_clients = set()
        self.window = None

    # ------------------------------------------------------------ the one public port (live + record)
    async def ensure_public(self):
        if self._public is not None:
            return ""
        app = web.Application()
        app.router.add_get("/multicram", self.host.guest_handler)
        app.router.add_get("/record", self.room.ws_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        port = self.host.cfg["control_port"]
        try:
            await web.TCPSite(runner, "0.0.0.0", port).start()
        except OSError as e:
            await runner.cleanup()
            return f"Couldn't open port {port} ({e.strerror}). Is another copy of Multicram open?"
        self._public = runner
        return ""

    # ------------------------------------------------------------ Record tab
    async def rec_page(self, request):
        return web.Response(text=RECORD_HTML, content_type="text/html")

    async def rec_preview(self, request):
        jpg = await self.room.preview_jpeg(request.query.get("pid", "host"))
        if not jpg:
            return web.Response(status=204)
        return web.Response(body=jpg, content_type="image/jpeg", headers={"Cache-Control": "no-store"})

    def rec_state(self):
        st = self.room.state()
        st["theme"] = self.shared["theme"]
        return st

    async def rec_ws(self, request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        self.rec_clients.add(ws)
        try:
            await ws.send_str(json.dumps(self.rec_state()))
            async for msg in ws:
                if msg.type == web.WSMsgType.TEXT:
                    try:
                        await self.rec_command(ws, json.loads(msg.data))
                    except Exception as e:
                        await ws.send_json({"type": "toast", "ok": False, "msg": str(e)})
        finally:
            self.rec_clients.discard(ws)
        return ws

    async def rec_command(self, ws, m):
        cmd, room, c = m.get("cmd"), self.room, self.rcfg
        busy = room.busy_elsewhere()
        if cmd == "role":
            if m.get("role") in ("host", "guest", ""):
                if room.role == "host" and room.open:
                    await room.close_room()
                if room.role == "guest" and m.get("role") != "guest":
                    await room.leave_room()
                room.role = m["role"]
                c["rec_role"] = room.role
                c.save()
        elif cmd == "open_room":
            if busy:
                raise RuntimeError(busy)
            err = await self.ensure_public()
            if err:
                raise RuntimeError(err)
            if not self.host.cfg.get("public_host"):
                asyncio.create_task(self.host.detect_public_ip())
            await room.open_room()
        elif cmd == "close_room":
            await room.close_room()
        elif cmd == "format":
            await room.set_format(m.get("format"), m.get("fps"), m.get("quality"))
        elif cmd == "preview_fps":
            await room.set_preview_fps(m.get("fps", 2))
        elif cmd == "source":
            if room.rig.inside:
                raise RuntimeError("Your OBS is in recording mode. End the session to change your sources.")
            res = await room.rig.source(m.get("role"), m.get("mode", ""), m.get("value"))
            await ws.send_json({"type": "rec_items", "role": m.get("role"), "mode": m.get("mode"), **res})
        elif cmd == "settings":
            for k in ("rec_name", "rec_folder", "rec_encoder"):
                if k in m:
                    c[k] = str(m[k]).strip()
            if "rec_beeps" in m:
                c["rec_beeps"] = bool(m["rec_beeps"])
            c.save()
        elif cmd == "pick_folder":
            folder = await self.pick_folder(c.get("rec_folder"))
            if folder:
                c["rec_folder"] = folder
                c.save()
        elif cmd == "record_start":
            if busy:
                raise RuntimeError(busy)
            await room.record_start()
        elif cmd == "record_stop":
            await room.record_stop()
        elif cmd == "record_cancel":
            await room.record_cancel()
        elif cmd == "pick_list":
            await ws.send_json({"type": "rec_windows", **await room.rig.game_choices()})
        elif cmd == "pick_game":
            await room.pick_game(m.get("value"))
        elif cmd == "join":
            if busy:
                raise RuntimeError(busy)
            await room.join(m.get("invite", ""), m.get("name", ""))
        elif cmd == "leave":
            await room.leave_room()
        elif cmd == "check_obs":
            await room.rig.ensure_obs()

    async def pick_folder(self, start):
        """Native folder picker when the app window is available; otherwise the text box is used."""
        try:
            import webview
            win = self.window or (webview.windows[0] if webview.windows else None)
        except Exception:
            win = None
        if win is None:
            return None
        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(None, lambda: win.create_file_dialog(webview.FOLDER_DIALOG, directory=start or ""))
        return res[0] if res else None

    async def rec_push_loop(self):
        while True:
            await asyncio.sleep(0.25)
            if not self.rec_clients:
                continue
            payload = json.dumps(self.rec_state())
            for ws in list(self.rec_clients):
                try:
                    await ws.send_str(payload)
                except Exception:
                    self.rec_clients.discard(ws)

    async def shell(self, request):
        return web.Response(text=SHELL_HTML, content_type="text/html")

    async def status(self, request):
        h, g = self.host, self.guest.core
        return web.json_response({
            "theme": self.shared["theme"], "tab": self.shared["tab"],
            "host_enabled": h.enabled, "host_on_air": h.enabled and h.streaming and h.program_scene == H.SCENE_MULTICAM,
            "guest_active": g.active, "guest_live": g.active and g.tally["live"] and g.tally["on_air"],
            "rec_active": self.room.open or self.room.link_status == "in room",
            "rec_recording": self.room.rig.recording,
            "update": self.updater.state,
            "update_busy": self.update_busy(),
            "plugin": self.plugin.state(),
        })

    # ------------------------------------------------------------ OBS plugin: dock, hotkeys, mono
    def mono_inputs(self):
        """Every mic Multicram uses is recorded and streamed in mono."""
        out = []
        if self.host.enabled and self.host.cfg.get("host_mic"):
            out.append(self.host.cfg["host_mic"])
        if self.guest.core.active and self.guest.core.cfg.get("mic_input"):
            out.append(self.guest.core.cfg["mic_input"])
        return out

    def dock_status(self):
        """What the Multicram panel inside OBS shows, refreshed every second."""
        h, g, r = self.host, self.guest.core, self.room
        st = {"app_path": sys.executable if getattr(sys, "frozen", False) else "", "color": "grey",
              "title": "Multicram is open", "detail": "Pick Host, Guest or Record in Multicram.", "actions": []}
        names = {"host": "you", "guest": "the guest", "both": "both of you", "idle": "the quiet layout"}
        if r.role == "host" and r.open:
            ses = r.session or {}
            state = ses.get("state")
            n = len(r.peers) + 1
            if state == "picking":
                st.update(title="Picking games…", color="amber",
                          detail="Still picking: " + ", ".join(r.still_picking()),
                          actions=[{"id": "record_cancel", "label": "Cancel"}])
            elif state in ("arming", "countdown"):
                st.update(title="Starting…", color="amber", detail="Everyone starts together.")
            elif state == "recording":
                secs = int(time.time() - (ses.get("started") or time.time()))
                st.update(title=f"Recording {secs // 3600}:{secs // 60 % 60:02d}:{secs % 60:02d}", color="red",
                          detail=f"{n} {'person' if n == 1 else 'people'} recording.",
                          actions=[{"id": "record_stop", "label": "Stop recording"}])
            elif state == "stopping":
                st.update(title="Stopping…", color="amber", detail="Waiting for everyone's files.")
            else:
                ok, problems = r.everyone_ready()
                st.update(title="Recording room open", color="green" if ok else "amber",
                          detail=f"{n} in the room. " + ("Everyone's ready." if ok else (problems[0] if problems else "")),
                          actions=[{"id": "record_start", "label": "Start recording", "primary": True}] if ok else [])
        elif r.role == "guest" and r.link_status == "in room":
            host = (r.host_info or {}).get("name") or "the host"
            if r.rig.recording:
                st.update(title="Recording", color="red", detail=f"{host} starts and stops it.")
            else:
                st.update(title="In the recording room", color="green", detail=f"Waiting for {host} to press Record.")
        elif h.enabled:
            forced = bool(h.switcher.forced) or not h.switcher.auto
            on = names.get(h.visible_layout or "", "nothing yet")
            st.update(title=("Live: " if h.streaming else "On screen: ") + on, color="red" if h.streaming else "green",
                      detail=("Pinned. Press Auto switching to go back." if forced else "Switching automatically.")
                      + ("" if h.guest_ws else " Waiting for the guest."),
                      actions=[{"id": "show_host", "label": "Show me"}, {"id": "show_guest", "label": "Show guest"},
                               {"id": "show_both", "label": "Show both"}, {"id": "show_idle", "label": "Show quiet layout"},
                               {"id": "auto", "label": "Auto switching", "primary": forced}])
        elif g.active:
            ok = g.host_status == "connected"
            st.update(title="Connected to the host" if ok else "Connecting to the host…",
                      color="green" if ok else "amber", detail="The host runs the show.")
        return st

    async def plugin_action(self, name):
        """An OBS hotkey or a button in the OBS dock."""
        h, r = self.host, self.room
        layouts = {"show_host": "host", "show_guest": "guest", "show_both": "both", "show_idle": "idle"}
        if name in layouts and h.enabled:
            await h.dock_command({"cmd": "force", "layout": layouts[name]})
        elif name == "auto" and h.enabled:
            await h.dock_command({"cmd": "auto", "on": True})
        elif r.role == "host" and r.open:
            state = (r.session or {}).get("state")
            if name == "record_toggle":
                name = "record_stop" if state in ("recording", "picking") else "record_start"
            if name == "record_start":
                await r.record_start()
            elif name == "record_stop":
                await r.record_stop()
            elif name == "record_cancel":
                await r.record_cancel()

    async def plugin_install(self, request):
        self.plugin.try_install()
        if self.plugin.state()["up_to_date"]:
            return web.json_response({"ok": True})
        if self.plugin.needs_admin and self.plugin.install_with_prompt():
            return web.json_response({"ok": True, "prompted": True})
        return web.json_response({"ok": False, "error": self.plugin.error or "Couldn't install the OBS plugin."})

    def update_busy(self):
        h, g = self.host, self.guest.core
        if h.enabled or g.active:
            return "Stop your live show first (Host or Guest tab), then update."
        if self.room.open or self.room.link_status == "in room" or self.room.rig.recording:
            return "Leave the recording room first, then update."
        return ""

    async def update_check(self, request):
        return web.json_response(await self.updater.check())

    async def update_install(self, request):
        why = self.update_busy()
        if why:
            return web.json_response({"ok": False, "error": why})
        try:
            cmd = await self.updater.install()
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)})
        asyncio.get_running_loop().call_later(0.4, self.restart_into, cmd)
        return web.json_response({"ok": True})

    def restart_into(self, cmd):
        """Start the installer (it replaces the files and reopens Multicram), then close this window."""
        import subprocess
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(cmd, close_fds=True, creationflags=flags)
        if self.window is not None:
            self.window.destroy()
        else:
            os._exit(0)

    async def settings(self, request):
        data = await request.json()
        if data.get("theme") in ("system", "light", "dark"):
            self.shared.set("theme", data["theme"])
        if data.get("tab") in ("host", "guest", "record"):
            self.shared.set("tab", data["tab"])
        return web.json_response({"ok": True})

    async def start(self):
        app = web.Application()
        app.router.add_get("/", self.shell)
        app.router.add_get("/app/status", self.status)
        app.router.add_post("/app/settings", self.settings)
        app.router.add_post("/app/update/check", self.update_check)
        app.router.add_post("/app/update/install", self.update_install)
        app.router.add_post("/app/plugin/install", self.plugin_install)
        self.host.add_routes(app, "/host")
        self.guest.add_routes(app, "/guest")
        app.router.add_get("/record", lambda r: web.HTTPFound("/record/"))
        app.router.add_get("/record/", self.rec_page)
        app.router.add_get("/record/ws", self.rec_ws)
        app.router.add_get("/record/preview", self.rec_preview)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", self.port).start()
        asyncio.create_task(self.host.dock_push_loop())
        asyncio.create_task(self.host.obs_probe_loop())
        self.guest.start_background()
        asyncio.create_task(self.rec_push_loop())
        asyncio.create_task(self.room.rig.recover())
        asyncio.create_task(self.updater.background())
        self.plugin.start()
        if self.room.role == "guest" and self.rcfg.get("rec_invite"):
            try:
                await self.room.join(self.rcfg["rec_invite"], self.rcfg.get("rec_name", ""))
            except Exception:
                pass
        if self.host.cfg.get("hosting_enabled"):
            await self.host.start_hosting()
        return f"http://127.0.0.1:{self.port}/"

    async def shutdown(self):
        if self.room.open:
            await self.room.close_room()
        elif self.room.role == "guest":
            await self.room.leave_room()
        if self.guest.core.active:
            await self.guest.core.disconnect()  # put the guest's OBS back how it was
        await self.host.stop_hosting(remember=False)


def main():
    cleanup_old()
    mc = MulticramApp()
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    after_update = "--after-update" in sys.argv
    url = None
    for attempt in range(60 if after_update else 1):
        try:
            url = asyncio.run_coroutine_threadsafe(mc.start(), loop).result(timeout=15)
            break
        except OSError:
            if after_update:   # the old version is still shutting down; wait for it to free the port
                import time
                time.sleep(0.5)
    if url is None:
        url = f"http://127.0.0.1:{PORT}/"  # already running: just open another window onto it
    try:
        import webview  # pywebview (Edge WebView2 on Windows)
    except ImportError:
        webview = None
    if webview is None:
        webbrowser.open(url)
        print("Multicram is running at", url, "- press Ctrl+C to quit")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    else:
        mc.window = webview.create_window("Multicram", url, width=1120, height=880, min_size=(400, 600),
                                          confirm_close=True, background_color="#1C1F26")
        webview.start()
    try:
        asyncio.run_coroutine_threadsafe(mc.shutdown(), loop).result(timeout=20)
    except Exception:
        pass


if __name__ == "__main__":
    main()
