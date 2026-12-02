import asyncio
import json
import os
import sys
import tempfile

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "guest"))
from tests.mock_obs import MockOBS  # noqa
import host.multicram_host as H  # noqa
import guest_core as G  # noqa
import multicram as MC  # noqa
import multicram_guest as MG  # noqa

TMP = tempfile.mkdtemp()
H.CONFIG_PATH = os.path.join(TMP, "host.json")
G.CONFIG_PATH = os.path.join(TMP, "guest.json")
MC.Shared.path = os.path.join(TMP, "shared.json")
ok_count = 0


def check(cond, what):
    global ok_count
    if not cond:
        raise AssertionError("FAILED: " + what)
    ok_count += 1
    print("  ok -", what)


async def until(pred, timeout=5.0, what=""):
    t = 0
    while t < timeout:
        if pred():
            return True
        await asyncio.sleep(0.05)
        t += 0.05
    raise AssertionError("timeout waiting for: " + what)


def enabled_layouts(mock):
    """The layout on screen = the top-most layout in Multicram Live (all layouts stay enabled)."""
    names = {v for v in H.DEFAULT_LAYOUTS.values()}
    items = [it for it in mock.scenes[H.SCENE_MULTICAM] if it["sourceName"] in names]
    return [items[-1]["sourceName"]] if items else []


async def talk(mock, name, mul, secs):
    t = 0
    while t < secs:
        await mock.meters({name: mul})
        await asyncio.sleep(0.05)
        t += 0.05


async def main():
    hobs, gobs = MockOBS(14455, "hostpw"), MockOBS(14456, "guestpw")
    hobs.add_scene("Just Chatting")
    hobs.add_input("My Cam", "dshow_input", "Just Chatting", {"deactivate_when_not_showing": True})
    hobs.add_input("Mic/Aux", "wasapi_input_capture")
    hobs.add_input("Alerts", "browser_source", "Just Chatting", {"shutdown": True})
    for s in ("Gameplay", "Facecam"):
        gobs.add_scene(s)
    gobs.add_input("Game Capture", "game_capture", "Gameplay")
    gobs.add_input("Cam", "dshow_input", "Facecam")
    gobs.add_input("Mic/Aux", "wasapi_input_capture")
    gobs.add_input("Desktop Audio", "wasapi_output_capture")
    gobs.add_input("Game Audio", "wasapi_process_output_capture")
    await hobs.start()
    await gobs.start()

    mapp = MC.MulticramApp(port=18787)
    hcfg = mapp.host.cfg
    hcfg.update(obs_port=14455, obs_password="hostpw", public_host="127.0.0.1", srt_port=19000,
                control_port=19001, dock_port=18787, hold_ms=250, both_min_ms=300, idle_ms=1200,
                guest_av_delay_ms=150, audio_layers=False)
    host = mapp.host
    await mapp.start()

    print("ONE APP, HOSTING OPT-IN")
    async with aiohttp.ClientSession() as s:
        async with s.get("http://127.0.0.1:18787/") as r:
            body = await r.text()
            check(r.status == 200 and "I'm hosting" in body and "I'm a guest" in body, "shell with role chooser")
        async with s.get("http://127.0.0.1:18787/app/status") as r:
            st = await r.json()
            check(st["host_enabled"] is False and st["tab"] == "", "hosting is off until chosen")
        check(H.SCENE_MULTICAM not in hobs.scenes, "nothing touches OBS before hosting starts")
        async with s.post("http://127.0.0.1:18787/app/settings", json={"tab": "host", "theme": "dark"}) as r:
            pass
        check(mapp.shared["tab"] == "host" and mapp.shared["theme"] == "dark", "tab + theme remembered")
        async with s.get("http://127.0.0.1:18787/guest/") as r:
            check(r.status == 200 and "Multicram Guest" in await r.text(), "guest tab page served")
        async with s.ws_connect("http://127.0.0.1:18787/host/ws") as ws:
            await ws.send_json({"cmd": "enable_hosting"})
            await until(lambda: host.enabled, what="enable hosting")
    check(host.cfg["hosting_enabled"], "hosting remembered for next launch")
    print("HOST SETUP")
    await until(lambda: H.SCENE_MULTICAM in hobs.scenes and len(host.layout_items) == 4, what="host setup")
    await until(lambda: "OBS setup OK" in " ".join(host.messages), what="setup finished")
    feed = hobs.inputs[H.FEED_INPUT]
    check(feed["kind"] == "ffmpeg_source", "guest feed media source created")
    url = feed["settings"]["input"]
    check(url.startswith("srt://0.0.0.0:19000?mode=listener&latency=300000&passphrase="), f"SRT listener url ({url[:60]}...)")
    check(feed["settings"]["close_when_inactive"] is False and feed["settings"]["restart_on_activate"] is False,
          "feed never closes/restarts (no blank frame)")
    check(hobs.inputs["My Cam"]["settings"]["deactivate_when_not_showing"] is False, "host cam kept warm")
    check(hobs.inputs["Alerts"]["settings"]["shutdown"] is False, "browser source kept warm")
    mc = hobs.scenes[H.SCENE_MULTICAM]
    keep = [it for it in mc if it["sourceName"] == H.FEED_INPUT][0]
    check(keep["sceneItemEnabled"] and keep["transform"]["positionX"] < -1000, "off-canvas keepalive (his audio always on)")
    check(enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["idle"]], "starts on Gameplay layout")
    lays = [it for it in mc if it["sourceName"] in H.DEFAULT_LAYOUTS.values()]
    check(len(lays) == 4 and all(it["sceneItemEnabled"] for it in lays), "all 4 layouts stay on (nothing re-activates on a switch)")
    check(all(hobs.scenes[v][0]["sourceName"] == H.BACKDROP for v in H.DEFAULT_LAYOUTS.values()),
          "every layout has a black backdrop at the bottom")
    check(host.cfg["host_mic"] == "Mic/Aux", "host mic auto-detected")

    print("GUEST CONNECT")
    gcfg = G.load_config()
    gcfg.update(invite=host.invite(), name="Ben", game_scene="Gameplay", cam_scene="Facecam",
                game_inputs=["Game Audio"], obs_port=14456, obs_password="guestpw")
    gcore = G.GuestCore(gcfg)
    await gcore.connect()
    check(not gcore.error, f"guest connect without error ({gcore.error})")
    check(gobs.profile == "Multicram", "guest switched to dedicated profile")
    check(gobs.video["baseWidth"] == 3840 and gobs.video["outputWidth"] == 3840, "guest canvas 3840x1080")
    check(gobs.profiles["Main"]["video"]["baseWidth"] == 1920, "his own profile untouched")
    svc = gobs.profiles["Multicram"]["service"]["streamServiceSettings"]["server"]
    check(svc.startswith("srt://127.0.0.1:19000?mode=caller&latency=300000"), "guest streams SRT caller to host")
    check(gobs.program == "Multicram Feed" and gobs.streaming, "guest program = feed scene, streaming")
    fitems = {it["sourceName"]: it["transform"] for it in gobs.scenes["Multicram Feed"]}
    check(fitems["Gameplay"]["positionX"] == 0 and fitems["Facecam"]["positionX"] == 1920
          and fitems["Facecam"]["cropRight"] == 1920, "his scenes packed side by side")
    check(gobs.inputs["Desktop Audio"]["muted"], "desktop audio muted (no Discord echo)")
    await until(lambda: host.guest_ws is not None and gcore.host_status == "connected", what="control link")
    check(host.feed_size == (3840, 1080), "host learned feed size")
    camt = [it for it in hobs.scenes[H.SCENE_GUEST_CAM] if it["sourceName"] == H.FEED_INPUT][0]["transform"]
    check(camt["cropLeft"] == 1920 and camt["boundsWidth"] == 1920, "host crops cam half")

    print("SWITCHING")
    await host.obs.call("SetCurrentProgramScene", {"sceneName": H.SCENE_MULTICAM})
    await talk(gobs, "Mic/Aux", 0.5, 0.6)
    await until(lambda: enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["guest"]], what="switch to guest")
    check(True, "guest talks -> Guest layout")
    await until(lambda: gcore.tally["live"], what="tally")
    check(gcore.tally == {"live": True, "on_air": False}, "guest tally = on camera, not on air")
    both = asyncio.gather(talk(gobs, "Mic/Aux", 0.5, 1.0), talk(hobs, "Mic/Aux", 0.5, 1.0))
    await both
    check(enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["both"]], "both talking -> Both layout")
    await talk(gobs, "Mic/Aux", 0.0, 1.0)
    await talk(hobs, "Mic/Aux", 0.5, 1.5)
    check(enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["host"]], "host talks -> Host layout")
    await until(lambda: not gcore.tally["live"], what="tally off")
    check(True, "guest tally off when host layout shown")
    await talk(hobs, "Mic/Aux", 0.0, 2.0)
    check(enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["idle"]], "silence -> Gameplay layout")
    idxs = [i for i, it in enumerate(hobs.scenes[H.SCENE_MULTICAM])]
    check(len(idxs) >= 5, "multicam scene still has 4 layouts + keepalive")

    print("MANUAL OBS TOGGLE (user clicks the eye)")
    gid = host.layout_items["guest"]
    await asyncio.sleep(0.6)
    lst = hobs.scenes[H.SCENE_MULTICAM]
    top = max(i for i, it in enumerate(lst) if it["sourceName"] in H.DEFAULT_LAYOUTS.values())
    await hobs.handle("SetSceneItemIndex", {"sceneName": H.SCENE_MULTICAM, "sceneItemId": gid, "sceneItemIndex": top})
    await asyncio.sleep(0.2)
    check(host.visible_layout == "guest", "host notices a layout dragged to the top in OBS")
    await hobs.handle("SetSceneItemEnabled", {"sceneName": H.SCENE_MULTICAM, "sceneItemId": gid, "sceneItemEnabled": False})
    await asyncio.sleep(0.3)
    check([it for it in hobs.scenes[H.SCENE_MULTICAM] if it["sceneItemId"] == gid][0]["sceneItemEnabled"],
          "a layout switched off by hand is turned back on")

    print("STREAM + ISO RECORDING")
    await host.obs.call("StartStream")
    await until(lambda: gobs.recording, what="guest recording")
    check(True, "host goes live -> guest ISO recording starts")
    print("DOCK")
    async with aiohttp.ClientSession() as s:
        async with s.get("http://127.0.0.1:18787/host/") as r:
            check(r.status == 200 and "Multicram" in await r.text(), "dock page served")
        async with s.get("http://127.0.0.1:18787/host/preview?src=cam&w=320") as r:
            check(r.status == 200 and (await r.read())[:2] == b"\xff\xd8", "guest video preview frame (jpeg)")
        async with s.ws_connect("http://127.0.0.1:18787/host/ws") as ws:
            st = json.loads((await ws.receive()).data)
            while "guest" not in st:
                st = json.loads((await ws.receive()).data)
            check(st["guest"] and st["guest_name"] == "Ben" and st["invite"].startswith("MCR1-"), "dock state")
            await ws.send_json({"cmd": "force", "layout": "both"})
            await until(lambda: enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["both"]], what="force both")
            check(True, "dock force layout")
            await ws.send_json({"cmd": "guest_volume", "which": "mic", "db": -6.5})
            await until(lambda: gobs.inputs["Mic/Aux"]["vol"] == -6.5, what="guest vol")
            check(True, "dock sets HIS mic volume")
            await ws.send_json({"cmd": "guest_mute", "which": "game", "muted": True})
            await until(lambda: gobs.inputs["Game Audio"]["muted"], what="guest mute")
            check(True, "dock mutes HIS game audio")
            await ws.send_json({"cmd": "settings", "settings": {"delay_sources": ["My Cam", "Mic/Aux"], "host_delay_ms": 420}})
            await ws.send_json({"cmd": "apply_delay"})
            await until(lambda: hobs.inputs["Mic/Aux"]["sync"] == 420 and "Multicram Delay" in hobs.inputs["My Cam"]["filters"], what="delay")
            check(hobs.inputs["My Cam"]["filters"]["Multicram Delay"]["delay_ms"] == 420 and "Multicram Delay" not in hobs.inputs["Mic/Aux"]["filters"],
                  "delay match: render delay on cam, sync offset on mic")
            await ws.send_json({"cmd": "popout", "src": "game"})
            await until(lambda: hobs.projectors == [H.SCENE_GUEST_GAME], what="popout")
            check(True, "pop out opens OBS projector of guest gameplay")
            await ws.send_json({"cmd": "theme", "value": "light"})
            await ws.send_json({"cmd": "preview_fps", "value": 15})
            await asyncio.sleep(0.2)
            check(mapp.shared["theme"] == "light" and host.cfg["preview_fps"] == 15, "theme (app-wide) + preview fps saved")
            await ws.send_json({"cmd": "settings", "settings": {"hold_ms": 3250}})
            await ws.send_json({"cmd": "settings", "settings": {"host_threshold_db": -44}})
            await until(lambda: host.switcher.hold_ms == 3250 and host.host_det.threshold_db == -44, what="tune")
            check(True, "time between switches and talk threshold apply live from the Control room")
            await ws.send_json({"cmd": "settings", "settings": {"hold_ms": 250, "host_threshold_db": -38}})
            await ws.send_json({"cmd": "auto", "on": True})
            await asyncio.sleep(0.2)
            check(host.switcher.forced is None, "auto resumes")

    print("RECONNECT ROBUSTNESS")
    await gobs.kick_all()  # guest OBS websocket drops
    await asyncio.sleep(0.3)
    check(gcore.obs is None, "guest notices OBS loss")
    await gcore.ensure_obs()
    check(gcore.obs is not None, "guest reconnects to its OBS")
    await hobs.kick_all()  # host OBS drops
    await until(lambda: host.obs is not None and host.obs_status == "connected" and "Lost OBS" in " ".join(host.messages), 8, "host reconnect")
    check(True, "host reconnects to OBS and re-runs setup")

    print("ROLE GUARD")
    check(mapp.guest.hosting_busy() is True, "guest tab knows this PC is hosting")
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("http://127.0.0.1:18787/guest/ws") as gws:
            await gws.receive()
            await gws.send_json({"cmd": "connect"})
            await until(lambda: "hosting right now" in mapp.guest.core.error, what="guard msg")
    check(not mapp.guest.core.active, "Guest Connect refused while this PC hosts")
    mapp.guest.core.active = True
    check(mapp.host.guest_busy() is True, "host tab knows when this PC is a guest")
    mapp.guest.core.active = False


    print("DISCONNECT + RESTORE")
    await host.obs.call("StopStream")
    await asyncio.sleep(0.3)
    await gcore.disconnect()
    check(gobs.profile == "Main", "guest back on his own profile")
    check(gobs.video["baseWidth"] == 1920, "his canvas back to 1920")
    check(gobs.program == "Gameplay", "his program scene restored")
    check(not gobs.streaming and not gobs.recording, "his stream + recording stopped")
    check(not gobs.inputs["Desktop Audio"]["muted"], "desktop audio unmuted again")
    await until(lambda: host.guest_ws is None, what="host sees guest leave")
    check(True, "host sees guest leave")

    print("BAD INVITE")
    bad = dict(gcfg)
    bad["invite"] = H.make_invite("127.0.0.1", 19000, 19001, "wrongtoken", "x" * 20, 300)
    g2 = G.GuestCore(bad)
    await g2.connect()
    await until(lambda: bool(g2.error) and not g2.active, what="rejected")
    check("Bad invite" in g2.error, "wrong token rejected cleanly")
    await asyncio.sleep(0.5)
    check(gobs.profile == "Main", "rejected guest still restored")

    print("NO FACECAM (gameplay + overlay only)")
    solo = dict(gcfg)
    solo.update(cam_scene="", invite=host.invite())
    g3 = G.GuestCore(solo)
    await g3.connect()
    check(not g3.error, f"connects with no facecam ({g3.error})")
    check(gobs.video["baseWidth"] == 1920 and gobs.video["outputWidth"] == 1920, "single-layer feed is normal width")
    items = gobs.scenes["Multicram Feed"]
    check(len(items) == 1 and items[0]["sourceName"] == "Gameplay" and items[0]["transform"]["cropRight"] == 0,
          "feed scene holds only gameplay, uncropped")
    await until(lambda: host.feed_layers == ["game"], what="host learns layers")
    camt = lambda: [it for it in hobs.scenes[H.SCENE_GUEST_CAM] if it["sourceName"] == H.FEED_INPUT][0]["transform"]
    await until(lambda: camt()["cropLeft"] == 0 and camt()["cropRight"] == 0, what="cam fallback crop")
    check(True, "Guest Cam falls back to the gameplay (never blank)")
    await talk(gobs, "Mic/Aux", 0.5, 0.8)
    await until(lambda: enabled_layouts(hobs) == [H.DEFAULT_LAYOUTS["guest"]], what="switch w/o cam")
    check(True, "auto switching still works without a facecam")
    await g3.disconnect()
    check(gobs.profile == "Main" and gobs.video["baseWidth"] == 1920, "restored after single-layer session")
    none = dict(gcfg)
    none.update(cam_scene="", game_scene="")
    g4 = G.GuestCore(none)
    await g4.connect()
    check("at least one scene" in g4.error and gobs.profile == "Main", "no scenes at all is refused cleanly")

    print("SEPARATE AUDIO LAYERS")
    g5 = G.GuestCore(dict(gcfg, invite=host.invite(), tracks_backup={}))
    await g5.connect()
    check(not g5.error and not g5.session_multitrack, f"guest connects in one-mix mode first ({g5.error})")
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("http://127.0.0.1:18787/host/ws") as ws:
            await ws.send_json({"cmd": "settings", "settings": {"audio_layers": True}})
            await until(lambda: g5.session_multitrack and gobs.recording, 10, what="guest reconnect in layers mode")
    check(True, "turning layers on reconnects the guest automatically")
    prm = gobs.profiles["Multicram"]["params"]
    check(prm[("Output", "Mode")] == "Advanced" and prm[("AdvOut", "RecType")] == "FFmpeg"
          and prm[("AdvOut", "FFAudioMixes")] == "3" and prm[("AdvOut", "FFURL")].startswith("srt://127.0.0.1:19000?mode=caller"),
          "guest OBS uses custom FFmpeg output with 2 audio tracks to the host")
    check(not gobs.streaming and gobs.recording, "feed rides on the record output, stream output unused")
    tr = {n: [k for k, v in i["tracks"].items() if v] for n, i in gobs.inputs.items()}
    check(tr["Mic/Aux"] == ["1"] and tr["Game Audio"] == ["2"], "mic on track 1, game on track 2")
    check(hobs.inputs[H.FEED_INPUT]["settings"]["input"].startswith("udp://127.0.0.1:47101")
          and hobs.inputs[H.GAME_INPUT]["settings"]["input"].startswith("udp://127.0.0.1:47102"),
          "host OBS reads video+mic and game audio from the splitter")
    gk = [it for it in hobs.scenes[H.SCENE_MULTICAM] if it["sourceName"] == H.GAME_INPUT][0]
    check(gk["sceneItemEnabled"], "game audio source is live in Multicram Live")
    await until(lambda: host.splitter.status in ("waiting", "receiving"), what="splitter")
    check(host.splitter._proc is not None and host.splitter._proc.returncode is None, "FFmpeg splitter is running")
    await host.iso_record("start")
    check(host.splitter.recording and not gobs.inputs["Mic/Aux"].get("rec"), "ISO recording happens on the host")
    await host.iso_record("stop")
    check(not host.splitter.recording, "host-side guest recording stops")
    await g5.disconnect()
    tr = {n: all(i["tracks"].values()) for n, i in gobs.inputs.items()}
    check(all(tr.values()) and not gobs.recording and gobs.profile == "Main", "guest tracks, output and profile restored")
    await host.dock_command({"cmd": "settings", "settings": {"audio_layers": False}})
    check(host.splitter.status == "off" and hobs.inputs[H.FEED_INPUT]["settings"]["input"].startswith("srt://0.0.0.0:19000"),
          "turning layers off hands the SRT port back to OBS")

    print("GUEST SETUP GUIDE (builds its own Multicram Guest scene)")
    before = {k: [it["sourceName"] for it in v] for k, v in gobs.scenes.items() if k in ("Gameplay", "Facecam")}
    srv = MG.GuestServer()
    srv.cfg = dict(G.load_config(), obs_port=14456, obs_password="guestpw", invite=host.invite(), name="Ben",
                   game_scene="", cam_scene="", mic_input="", game_inputs=[], guided=True, muted_by_us=[], tracks_backup={})
    srv.core = G.GuestCore(srv.cfg)
    r = await srv.guide_source("game", "game")
    check(not r["error"] and "Multicram Guest" in gobs.scenes, f"gameplay step creates Multicram Guest ({r['error']})")
    r = await srv.guide_source("mic", "mic")
    check([i["name"] for i in r["items"]][:2] == ["Default", "Microphone (Shure MV7)"] and r["value"] == "default",
          "mic step lists recording devices, Default preselected")
    r = await srv.guide_source("mic", "mic", "{mv7}")
    check(gobs.inputs["Multicram Mic"]["settings"]["device_id"] == "{mv7}", "picking a mic sets that device")
    r = await srv.guide_source("audio", "app_audio")
    check(any("Oblivion" in i["name"] for i in r["items"]), "game audio step lists running apps")
    await srv.guide_source("audio", "app_audio", r["items"][0]["value"])
    await srv.guide_source("mic", "mic")  # refreshing the list must keep the pick
    check(gobs.inputs["Multicram Mic"]["settings"]["device_id"] == "{mv7}", "refreshing a list keeps the choice")
    r = await srv.guide_source("cam", "cam")
    check([i["name"] for i in r["items"]][0] == "Logitech C920" and "Multicram Guest - Facecam" in gobs.scenes, "cam step lists cameras")
    await srv.guide_source("cam", "none")
    check("Multicram Guest - Facecam" not in gobs.scenes and srv.cfg["cam_scene"] == "", "cam back to None removes its scene")
    gsc = [it["sourceName"] for it in gobs.scenes["Multicram Guest"]]
    check(gsc == ["Multicram Gameplay", "Multicram Mic", "Multicram Game Audio"], f"Multicram Guest holds gameplay, mic, game audio {gsc}")
    after = {k: [it["sourceName"] for it in v] for k, v in gobs.scenes.items() if k in ("Gameplay", "Facecam")}
    check(before == after, "his own scenes are untouched")
    await srv.probe_host()
    check(srv.probe["state"] == "ok", f"invite check finds the host ({srv.probe['msg']})")
    check(host.guest_ws is None, "invite check doesn't count as the guest connecting")
    bad = dict(srv.cfg, invite=H.make_invite("127.0.0.1", 19000, 19099, "x" * 20, "y" * 20, 300))
    srv2 = MG.GuestServer(); srv2.cfg = bad
    await srv2.probe_host()
    check(srv2.probe["state"] == "fail" and "Can't reach" in srv2.probe["msg"], "invite check explains an unreachable host")
    await host.dock_command({"cmd": "settings", "settings": {"audio_layers": True}})
    await srv.core.connect()
    check(not srv.core.error and gobs.inputs["Mic/Aux"]["muted"] and gobs.inputs["Desktop Audio"]["muted"],
          f"connected; OBS's global mic + desktop audio muted so nothing doubles ({srv.core.error})")
    tr = {n: [k for k, v in i["tracks"].items() if v] for n, i in gobs.inputs.items()}
    check(tr["Multicram Mic"] == ["1"] and tr["Multicram Game Audio"] == ["2"], "guide mic on track 1, guide game audio on track 2")
    check([it["sourceName"] for it in gobs.scenes["Multicram Feed"]] == ["Multicram Guest"], "feed sends the Multicram Guest scene")
    await srv.core.watch_host(True, 8, 480)
    await until(lambda: srv.core.host_frame is not None, what="host preview frame")
    check(srv.core.host_frame[:2] == b"\xff\xd8" and host.state()["guest_watching"], "guest sees an ~8 fps preview of the host's stream")
    await host.dock_command({"cmd": "settings", "settings": {"share_preview": False}})
    await until(lambda: srv.core.preview_off, what="preview off")
    check(srv.core.host_frame is None, "host can turn the guest's preview off")
    await host.dock_command({"cmd": "settings", "settings": {"share_preview": True}})
    await srv.core.watch_host(False)
    await srv.core.disconnect()
    check(not gobs.inputs["Mic/Aux"]["muted"] and not gobs.inputs["Desktop Audio"]["muted"] and gobs.profile == "Main",
          "everything unmuted and restored on disconnect")

    print("HOST SETUP GUIDE")
    r = await host.guide_source("game", "display")
    check(r["items"] and "Multicram Host" in hobs.scenes, "host gameplay step builds Multicram Host")
    await host.guide_source("game", "display", r["items"][0]["value"])
    r = await host.guide_source("cam", "cam", "c920:usb1")
    cam = [it for it in hobs.scenes["Multicram Host"] if it["sourceName"] == "Multicram Host Facecam"][0]
    check(cam["transform"]["positionX"] > 1000 and hobs.scenes["Multicram Host"][-1]["sourceName"] == "Multicram Host Facecam",
          "host cam goes in the corner, on top")
    r = await host.guide_source("mic", "mic", "{arctis}")
    check(host.cfg["host_mic"] == "Multicram Host Mic" and any(it["sourceName"] == "Multicram Host Mic"
          for it in hobs.scenes[H.SCENE_MULTICAM]), "adding a mic device lives in Multicram Live and drives talk detection")
    await host.build_layouts()
    lay = {k: [it["sourceName"] for it in hobs.scenes[v]] for k, v in H.DEFAULT_LAYOUTS.items()}
    B = H.BACKDROP
    check(lay["host"] == [B, "Multicram Host"] and lay["both"] == [B, "Multicram Host", H.SCENE_GUEST_GAME]
          and lay["idle"] == [B, "Multicram Host", H.SCENE_GUEST_GAME] and lay["guest"] == [B, H.SCENE_GUEST_CAM],
          "fill all four: you, guest, side by side (each over a black backdrop)")
    await host.dock_command({"cmd": "layout_style", "key": "both", "style": "me_big", "apply": True})
    both = [it["sourceName"] for it in hobs.scenes[H.DEFAULT_LAYOUTS["both"]]]
    idle = [it["sourceName"] for it in hobs.scenes[H.DEFAULT_LAYOUTS["idle"]]]
    check(both == [B, "Multicram Host", H.SCENE_GUEST_CAM] and idle == [B, "Multicram Host", H.SCENE_GUEST_GAME],
          "apply a style to ONE layout without touching the others")
    await hobs.handle("CreateSceneItem", {"sceneName": H.DEFAULT_LAYOUTS["idle"], "sourceName": "Mic/Aux"})
    await host.dock_command({"cmd": "layout_style", "key": "idle", "style": "custom", "apply": True})
    await host.build_layouts()
    check("Mic/Aux" in [it["sourceName"] for it in hobs.scenes[H.DEFAULT_LAYOUTS["idle"]]],
          "'Leave as is' layouts are never rebuilt")
    hl = H.DEFAULT_LAYOUTS["host"]
    item = [it for it in hobs.scenes[hl] if it["sourceName"] == "Multicram Host"][0]
    await hobs.handle("SetSceneItemTransform", {"sceneName": hl, "sceneItemId": item["sceneItemId"],
                                                "sceneItemTransform": {"positionX": 333}})  # you nudge it in OBS
    await host.build_layouts()
    check(host.cfg["layout_styles"]["host"] == "custom" and
          [it for it in hobs.scenes[hl] if it["sourceName"] == "Multicram Host"][0]["transform"]["positionX"] == 333,
          "a layout you edited in OBS is detected, switched to Leave as is, and not rebuilt")
    async with aiohttp.ClientSession() as s:
        async with s.get("http://127.0.0.1:18787/host/preview?src=layout:both&w=224") as r:
            check(r.status == 200 and (await r.read())[:2] == b"\xff\xd8", "layout thumbnails")
    r = await host.guide_source("audio", "app_audio")
    await host.guide_source("audio", "app_audio", r["items"][0]["value"])
    check(any(it["sourceName"] == "Multicram Host Game Audio" for it in hobs.scenes[H.SCENE_MULTICAM])
          and host.cfg["src_audio_mode"] == "app_audio", "host game audio goes straight into Multicram Live")
    for _ in range(20):
        host.on_meters({"inputs": [{"inputName": host.cfg["host_mic"], "inputLevelsMul": [[.3, .3, .3], [0, 0, 0]]}]})
    check(host.state()["host_mic_side"] == "one_sided", "detects a mic that only plays on one side")
    await host.dock_command({"cmd": "set_program"})
    check(hobs.program == H.SCENE_MULTICAM, "put Multicram Live on Program")
    await host.dock_command({"cmd": "guide_flag", "key": "ports_ok", "value": True})
    check(host.cfg["ports_ok"] and host.state()["guide"]["ports_ok"], "guide progress is saved")

    print("CHAT + SHOW CONTROLS")
    from common.livechat import demo_feed
    if hobs.streaming:
        await host.obs.call("StopStream")
    g6 = G.GuestCore(dict(gcfg, invite=host.invite(), tracks_backup={}, muted_by_us=[]))
    events = []
    g6.chat_listeners.append(events.append)
    await g6.connect()
    await until(lambda: g6.host_status == "connected", what="g6 connected")
    await host.dock_command({"cmd": "chat", "text": "you ready?"})
    await until(lambda: any(m["text"] == "you ready?" for m in g6.chat), what="host->guest chat")
    check(True, "host message reaches the guest")
    await g6.send_chat("ready!")
    await until(lambda: any(m["text"] == "ready!" and m["from"] == "guest" for m in host.chat), what="guest->host chat")
    check(g6.chat[-1]["text"] == "ready!", "guest message reaches the host and comes back to the guest")
    await demo_feed(host.hub, 3)
    await until(lambda: len(g6.vchat) >= 3, what="viewer chat relay")
    check(g6.vchat[0]["platform"] in ("youtube", "twitch") and any(e["type"] == "vchat" for e in events),
          "viewer chat is relayed to the guest")
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("http://127.0.0.1:18787/host/ws") as ws:
            first = [json.loads((await ws.receive()).data) for _ in range(2)]
            check(first[0]["type"] == "chat_history" and len(first[0]["msgs"]) >= 2 and first[1]["type"] == "vchat_history",
                  "the host window gets chat history when it opens")
    await host.dock_command({"cmd": "settings", "settings": {"chat_youtube": "@benpaq", "chat_twitch": "dpear"}})
    st = host.hub.status()
    check(st["youtube"]["target"] == "@benpaq" and st["twitch"]["channel"] == "dpear", "chat sources saved and started")
    await host.dock_command({"cmd": "settings", "settings": {"chat_youtube": "", "chat_twitch": ""}})
    await host.dock_command({"cmd": "countdown", "secs": 3, "go_live": True})
    await until(lambda: g6.countdown_until is not None, what="countdown reaches guest")
    check(host.state()["countdown"] in (2, 3), "countdown shows on both sides")
    await until(lambda: hobs.streaming, 6, what="countdown starts the stream")
    check(True, "countdown ends by starting the stream in OBS")
    await asyncio.sleep(2.3)
    check(g6.live_uptime() is not None and host.state()["uptime"] is not None, "live clock on host and guest")
    host.rtt_avg = 60
    host.cfg["host_delay_ms"] = 0
    check(host.suggested_delay() == 450, "suggested sync = SRT latency 300 + half of 60 ms ping + 120")
    await host.auto_delay_step()
    check(host.cfg["guest_av_delay_ms"] == 450 and host.delay_pending, "while live: cut timing updates now, your delay waits")
    await host.dock_command({"cmd": "stream", "action": "stop"})
    await until(lambda: not hobs.streaming, what="end stream")
    await until(lambda: not host.delay_pending, what="pending delay applied")
    f = hobs.inputs  # Multicram Host is a scene: its Render Delay filter lives on the scene source in real OBS
    check(host.cfg["host_delay_ms"] == 450 and f[host.cfg["host_mic"]]["sync"] == 450,
          "after the stream: your mic (and Multicram Host scene) delayed to match automatically")
    check(host.uptime() is None, "End stream stops OBS streaming")
    await g6.disconnect()

    print("STOP HOSTING")
    await host.stop_hosting()
    check(not host.enabled and host.obs is None and not host.cfg["hosting_enabled"], "turn off hosting cleanly")
    print(f"\nALL {ok_count} CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
