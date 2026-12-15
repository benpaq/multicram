"""Multicram's OBS plugin, app side: install into OBS's plugin folder, detection, dock status,
hotkeys and dock buttons, automatic mono, recording through the plugin's own output, fallback."""
import asyncio
import os
import shutil
import sys
import tempfile
import time

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "guest"))
from tests.mock_obs import MockOBS  # noqa: E402
import host.multicram_host as H  # noqa: E402
import guest_core as G  # noqa: E402
import multicram as MC  # noqa: E402
import common.obs_plugin as P  # noqa: E402
from record.rig import RecordRig, SRC  # noqa: E402

TMP = tempfile.mkdtemp()
H.CONFIG_PATH = os.path.join(TMP, "host.json")
G.CONFIG_PATH = os.path.join(TMP, "guest.json")
MC.Shared.path = os.path.join(TMP, "shared.json")
FAILS = []


def check(ok, what):
    print(("  ok - " if ok else "  FAIL - ") + what)
    if not ok:
        FAILS.append(what)


async def until(fn, secs=5.0, what=""):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        await asyncio.sleep(0.05)
    raise AssertionError("timeout: " + what)


def fake_bundle(version):
    d = os.path.join(TMP, "bundle-" + version, P.PLUGIN)
    os.makedirs(os.path.join(d, "bin", "64bit"), exist_ok=True)
    os.makedirs(os.path.join(d, "data", "locale"), exist_ok=True)
    body = b"MZ" + version.encode() * 1000
    for rel in (f"{P.PLUGIN}.dll", os.path.join("bin", "64bit", f"{P.PLUGIN}.dll")):
        open(os.path.join(d, rel), "wb").write(body)
    open(os.path.join(d, "data", "locale", "en-US.ini"), "w").write('Multicram="Multicram"\n')
    open(os.path.join(d, "version.txt"), "w").write(version)
    return d


async def main():
    ho = MockOBS(35555, "h", name="host")
    ho.plugin = True
    ho.add_scene("My Scene")
    ho.add_input("Mic/Aux", "wasapi_input_capture")
    ho.add_input("Desktop Audio", "wasapi_output_capture")
    plain = MockOBS(35556, "p", name="plain")
    for m in (ho, plain):
        await m.start()

    os.environ["PROGRAMDATA"] = os.path.join(TMP, "ProgramData")
    bundle = fake_bundle("1.0.test")
    P.bundled_dir = lambda: bundle
    target = P.target_dir()

    app = MC.MulticramApp(port=38811)
    app.host.cfg.update(public_host="127.0.0.1", control_port=39111)
    app.rcfg.update(obs_port=35555, obs_password="h", rec_folder=os.path.join(TMP, "rec"), rec_name="Dave",
                    rec_encoder="NVIDIA (NVENC)", rec_beeps=False)
    os.makedirs(os.path.join(TMP, "rec"), exist_ok=True)
    await app.start()
    room = app.room
    ws_cmd = lambda c: app.rec_command(None, c)  # noqa: E731

    print("INSTALL + DETECT")
    await until(lambda: os.path.exists(os.path.join(target, f"{P.PLUGIN}.dll")), 5, "plugin copied")
    check(os.path.exists(os.path.join(target, "bin", "64bit", f"{P.PLUGIN}.dll"))
          and os.path.exists(os.path.join(target, "data", "locale", "en-US.ini")),
          "plugin copied into OBS's plugin folder (OBS 33+ layout and bin\\64bit for older OBS)")
    await until(lambda: app.plugin.info is not None, 8, "plugin detected")
    st = app.plugin.state()
    check(st["loaded"] and st["up_to_date"] and not st["restart_obs"] and not st["needs_admin"],
          "OBS has it loaded, up to date, nothing for you to do")
    async with aiohttp.ClientSession() as http:
        async with http.get("http://127.0.0.1:38811/app/status") as r:
            check((await r.json())["plugin"]["loaded"], "the window's status includes the plugin")
    await until(lambda: ho.dock is not None, 3, "dock fed")
    check(ho.dock["title"] == "Multicram is open" and ho.dock["actions"] == [], "OBS dock shows Multicram's state")

    print("RECORD THROUGH THE PLUGIN")
    await ws_cmd({"cmd": "role", "role": "host"})
    await ws_cmd({"cmd": "format", "format": "single", "fps": 60})
    await room.rig.source("game", "game")
    await room.rig.source("mic", "mic", "{mv7}")
    check(room.rig.plugin is not None, "Record mode sees the plugin in its own OBS connection")
    check(SRC["mic"] in ho.mono, "recording mic set to mono automatically")
    await ws_cmd({"cmd": "open_room"})
    await until(lambda: ho.dock and ho.dock["title"] == "Recording room open", 4, "dock: room")
    check(any(a["id"] == "record_start" for a in ho.dock["actions"]), "dock offers Start recording when everyone's ready")

    await ho.vendor_event("action", {"id": "record_start"})
    await until(lambda: (room.session or {}).get("state") == "picking", 4, "dock button started the pick step")
    check(True, "dock's Start recording button works")
    await until(lambda: ho.dock["title"] == "Picking games…", 4, "dock: picking")
    t0 = time.time()
    await room.pick_game("any")
    await until(lambda: room.rig.recording, 12, "recording via plugin")
    req = ho.plugin_req or {}
    vs = req.get("video_settings", {})
    check(req.get("path", "").endswith(".mp4") and os.path.dirname(req["path"]) == os.path.join(TMP, "rec")
          and "Dave" in req["path"], f"plugin records to your folder as MP4 ({os.path.basename(req.get('path', ''))})")
    check([e["id"] for e in req.get("video_encoders", [])][:2] == ["obs_nvenc_h264_tex", "jim_nvenc"]
          and vs.get("rate_control") == "CQP" and vs.get("cqp") == 18 and vs.get("preset2") == "p5"
          and vs.get("multipass") == "qres" and vs.get("bf") == 2 and vs.get("keyint_sec") == 2,
          "your exact NVENC settings go to the plugin's own encoder")
    check([t["mixer"] for t in req.get("tracks", [])] == [0, 1] and req.get("audio_bitrate") == 160,
          "two AAC tracks: 1 MIC, 2 GAME")
    check(req.get("at_epoch_ms", 0) / 1000 - t0 > 2.5, "the plugin is handed the shared start moment ahead of time")
    check(not ho.recording, "OBS's own Record button stays free")
    await until(lambda: room.rig.file_start is not None, 3, "first frame time")
    check(abs(room.rig.file_start - ho.prec["first_frame_epoch_ms"] / 1000) < 0.001,
          "start time is the plugin's first-frame time")
    await until(lambda: ho.dock["title"].startswith("Recording 0:00:"), 4, "dock: recording")
    check(any(a["id"] == "record_stop" for a in ho.dock["actions"]), "dock shows the timer and a Stop button")
    s = await room.rig.stats()
    check(s["dropped_pct"] == 0.5, "dropped frames come from the plugin's output")

    await ho.vendor_event("hotkey", {"action": "record_toggle"})
    await until(lambda: (room.session or {}).get("state") == "done", 12, "hotkey stopped it")
    log = room.session["log"]
    me = log["participants"][0]
    check(me["file"].endswith(".mp4") and me["start_measured_by"] == "OBS plugin (first frame)",
          "OBS hotkey stops the recording; the log says the start was measured by the plugin")

    await ho.vendor_event("hotkey", {"action": "record_toggle"})
    await until(lambda: (room.session or {}).get("state") == "picking", 4, "hotkey start")
    await ho.vendor_event("action", {"id": "record_cancel"})
    await until(lambda: room.session is None, 4, "dock cancel")
    check(True, "hotkey starts the next take; the dock's Cancel backs out")

    print("LIVE SHOW FROM OBS")
    h = app.host
    calls = []

    async def fake_cmd(m):
        calls.append(m)
    real_cmd, h.dock_command = h.dock_command, fake_cmd
    await ws_cmd({"cmd": "close_room"})
    h.enabled, h.streaming, h.visible_layout = True, True, "guest"
    h.cfg["host_mic"] = "Mic/Aux"
    h.switcher.forced = None
    st = app.dock_status()
    check(st["title"] == "Live: the guest" and st["color"] == "red"
          and [a["id"] for a in st["actions"]] == ["show_host", "show_guest", "show_both", "show_idle", "auto"],
          "live: dock shows who's on screen with layout buttons")
    await ho.vendor_event("hotkey", {"action": "show_host"})
    await ho.vendor_event("action", {"id": "auto"})
    await until(lambda: len(calls) >= 2, 3, "live actions")
    check(calls[0] == {"cmd": "force", "layout": "host"} and calls[1] == {"cmd": "auto", "on": True},
          "OBS hotkeys and dock buttons switch layouts and go back to auto")
    await until(lambda: "Mic/Aux" in ho.mono, 4, "host mic mono")
    check(True, "live: your mic is set to mono automatically")
    h.enabled, h.streaming, h.dock_command = False, False, real_cmd

    print("UPDATES, PERMISSIONS, OLD OBS")
    newer = fake_bundle("1.0.newer")
    P.bundled_dir = lambda: newer
    app.plugin.try_install()
    st = app.plugin.state()
    check(st["up_to_date"] and st["restart_obs"], "a newer plugin is copied in and you're asked to restart OBS")
    real_copy = shutil.copy2
    newest = fake_bundle("1.0.newest")
    P.bundled_dir = lambda: newest
    locked = {"n": 0}

    def busy_copy(s, t, *a, **k):
        if t.endswith(".dll") and os.path.exists(t) and not locked["n"]:
            locked["n"] += 1
            raise PermissionError("in use")
        return real_copy(s, t, *a, **k)
    P.shutil.copy2 = busy_copy
    app.plugin.try_install()
    P.shutil.copy2 = real_copy
    check(app.plugin.state()["up_to_date"] and not app.plugin.needs_admin,
          "a plugin file that OBS has open is moved aside and replaced")
    app.plugin.try_install()
    leftovers = [f for _r, _d, fs in os.walk(target) for f in fs if ".old" in f]
    check(not leftovers, "old copies are cleaned up afterwards")

    real_install = P.install

    def denied(*a, **k):
        raise PermissionError("admin needed")
    P.install = denied
    P.bundled_dir = lambda: fake_bundle("1.0.admin")
    app.plugin.try_install()
    check(app.plugin.state()["needs_admin"], "no permission for OBS's folder: the window offers the Windows prompt")
    P.install = real_install
    check(not P.obs_version_ok("30.2.3") and P.obs_version_ok("31.0.0") and P.obs_version_ok("32.1"),
          "OBS older than 31 is flagged")

    print("WITHOUT THE PLUGIN")
    rig = RecordRig({"obs_port": 35556, "obs_password": "p", "rec_mic": "mic"}, lambda: None)
    await rig.ensure_obs()
    check(rig.plugin is None and not await rig.force_mono() and not rig.status()["plugin"],
          "plain OBS: everything falls back to how Multicram worked before")
    await rig.obs.close()

    await app.shutdown()
    print("ALL PLUGIN CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    os._exit(0 if not FAILS else 1)


asyncio.run(main())
