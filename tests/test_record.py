"""Record mode end to end: a host + 2 guests, each with their own (fake) OBS."""
import asyncio
import time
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
from record.room import RecordRoom  # noqa
from record.rig import REC_SCENE, REC_PROFILE, SRC  # noqa

TMP = tempfile.mkdtemp()
H.CONFIG_PATH = os.path.join(TMP, "host.json")
G.CONFIG_PATH = os.path.join(TMP, "guest.json")
MC.Shared.path = os.path.join(TMP, "shared.json")
MC.MulticramApp.record_path = os.path.join(TMP, "record.json")
ok = 0


def check(c, what):
    global ok
    if not c:
        raise AssertionError("FAILED: " + what)
    ok += 1
    print("  ok -", what)


async def until(pred, t=10, what=""):
    for _ in range(int(t / 0.05)):
        if pred():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timeout: " + what)


def mk(port, pw, name):
    m = MockOBS(port, pw, name=name)
    m.config_dir = os.path.join(TMP, "obs-" + name)
    m.add_scene("My Scene")
    m.add_input("Mic/Aux", "wasapi_input_capture")
    m.add_input("Desktop Audio", "wasapi_output_capture")
    return m


async def talk(mocks):
    while True:
        for m in mocks:
            await m.meters({SRC["mic"]: 0.3, SRC["game"]: 0.1, SRC["audio"]: 0.1})
        await asyncio.sleep(0.05)


async def main():
    ho, ga, gb = mk(35455, "h", "host"), mk(35456, "a", "alice"), mk(35457, "b", "bob")
    for m in (ho, ga, gb):
        await m.start()
    app = MC.MulticramApp(port=38801)
    app.host.cfg.update(public_host="127.0.0.1", control_port=39101)
    app.rcfg.update(obs_port=35455, obs_password="h", obs_config_dir=ho.config_dir)
    await app.start()
    room = app.room
    ws_cmd = lambda c: app.rec_command(None, c)  # noqa: E731

    print("HOST SETUP")
    await ws_cmd({"cmd": "role", "role": "host"})
    await ws_cmd({"cmd": "format", "format": "double", "fps": 60, "quality": "indistinguishable"})
    check(room.rig.format == "double", "host picks double screen (3840x1080)")
    r = await room.rig.source("game", "game")
    check(not r["error"] and REC_SCENE in ho.scenes, "game capture goes into a new Multicram Record scene")
    check(ho.inputs[SRC["game"]]["settings"].get("capture_audio") is True, "game capture records the game's audio")
    r = await room.rig.source("cam", "cam")
    await room.rig.source("cam", "cam", r["items"][0]["value"])
    cam = [i for i in ho.scenes[REC_SCENE] if i["sourceName"] == SRC["cam"]][0]
    check(cam["transform"]["positionX"] == 1920 and cam["sceneItemEnabled"], "webcam fills the right half")
    r = await room.rig.source("mic", "mic", "{mv7}")
    await ws_cmd({"cmd": "settings", "rec_folder": os.path.join(TMP, "host rec"), "rec_name": "Dave"})
    check(room.rig.ready()[0], f"host is ready {room.rig.ready()[1]}")
    for m in (ho, ga, gb):
        check(m.profile == "Main", f"{m.name}'s OBS untouched before recording")

    print("ROOM")
    await ws_cmd({"cmd": "open_room"})
    inv = room.invite()
    check(inv.startswith("MCRR-"), "recording invite")
    guests = []
    for name, port, pw, mock in (("Alice", 35456, "a", ga), ("Bob", 35457, "b", gb)):
        cfg = {"obs_port": port, "obs_password": pw, "rec_folder": os.path.join(TMP, name), "rec_encoder": "AMD",
               "obs_config_dir": mock.config_dir}
        g = RecordRoom(cfg, lambda: None, lambda: ("", 0))
        await g.join(inv, name)
        guests.append((g, mock))
    await until(lambda: len(room.peers) == 2 and all(g.link_status == "in room" for g, _ in guests), what="join")
    check(all(g.rig.format == "double" for g, _ in guests), "guests get the host's format automatically")
    a, b = guests[0][0], guests[1][0]
    await a.rig.source("game", "game")
    await a.rig.source("cam", "none")
    await a.rig.source("mic", "mic", "{arctis}")
    r = await b.rig.source("game", "display")
    await b.rig.source("game", "display", r["items"][0]["value"])
    r = await b.rig.source("audio", "app_audio")
    await b.rig.source("audio", "app_audio", r["items"][0]["value"])
    await b.rig.source("cam", "none")
    check(not b.rig.ready()[0] and "pick your mic" in b.rig.ready()[1], "a guest without a mic isn't ready")
    await b.rig.source("mic", "mic", "default")
    await until(lambda: room.everyone_ready()[0], 8, what="everyone ready")
    check(True, "host sees everyone ready")
    st = room.host_state()
    check(len(st["people"]) == 3 and all(p.get("free_gb") is not None for p in st["people"]), "free disk space shown for all")
    await until(lambda: all(p.rtt is not None for p in room.peers.values()), 6, what="clock sync")
    check(True, "clock offset measured for each guest")

    print("LIVE MODE IS BLOCKED WHILE THE ROOM IS OPEN")
    await app.host.start_hosting()
    check(not app.host.enabled, "can't start live hosting with a recording room open")

    print("RECORD")
    tk = asyncio.create_task(talk([ho, ga, gb]))
    await ws_cmd({"cmd": "record_start"})
    await asyncio.sleep(0.5)
    check(room.session["state"] == "picking" and not any(m.recording for m in (ho, ga, gb)),
          "Record first asks everyone which game they're recording")
    await until(lambda: a.pick_request and b.pick_request, 5, what="guests asked")
    check(a.state()["pick"]["open"] and b.state()["pick"]["open"] and room.state()["pick"]["open"],
          "the question pops up for the host and both guests")
    ch = await room.rig.game_choices()
    exes = [i["exe"] for i in ch["items"]]
    check("obs64.exe" not in exes and "eldenring.exe" in exes and ch["any"], "running games listed (OBS itself left out)")
    await room.pick_game(next(i["value"] for i in ch["items"] if i["exe"] == "eldenring.exe"))
    check(ho.inputs[SRC["game"]]["settings"].get("window", "").endswith("eldenring.exe")
          and ho.inputs[SRC["game"]]["settings"].get("capture_mode") == "window", "host's capture points at the picked game")
    check(room.session["state"] == "picking" and room.still_picking() == ["Alice", "Bob"], "waits for the guests to pick")
    await a.pick_game("any")
    chb = await b.rig.game_choices()
    check(chb["target"] == "app_audio" and not chb["any"], "screen-capture guest picks the game's sound instead")
    await b.pick_game(chb["items"][0]["value"])
    check(gb.inputs[SRC["audio"]]["settings"].get("window", "").endswith("Oblivion.exe"), "guest's game sound points at the picked game")
    await until(lambda: room.session and room.session.get("state") == "countdown", 10, what="countdown")
    cds = [x.state()["countdown_at"] for x in (room, a, b)]
    check(all(cds) and max(cds) - min(cds) < 0.01 and 2.5 < cds[0] - time.time() < 3.7,
          "3-2-1 countdown shown on every PC, all aimed at the same moment")
    check(not any(m.recording for m in (ho, ga, gb)), "nobody records during the countdown")
    check(all(p.clock_err_ms is not None and p.clock_err_ms < 5 for p in room.peers.values()),
          "fresh clock readings taken right before the countdown")
    await until(lambda: all(m.recording for m in (ho, ga, gb)), 10, what="all recording")
    check(True, "recording starts by itself once everyone has picked")
    check(not a.state()["pick"]["open"], "the question closes when recording starts")
    starts = [m.record_started_at for m in (ho, ga, gb)]
    check(max(starts) - min(starts) < 0.02, f"all three started together ({round((max(starts)-min(starts))*1000)} ms apart)")
    for m in (ho, ga, gb):
        prm = m.profiles[REC_PROFILE]["params"]
        check(m.profile == REC_PROFILE and m.program == REC_SCENE and m.video["baseWidth"] == 3840
              and prm[("Output", "Mode")] == "Advanced" and prm[("AdvOut", "RecTracks")] == "3"
              and prm[("AdvOut", "RecFormat2")] == "mp4" and prm[("AdvOut", "RecAudioEncoder")] == "ffmpeg_aac"
              and prm[("AdvOut", "RecRescale")] == "false",
              f"{m.name}: Advanced output, 3840x1080, MP4, AAC, only tracks 1+2, no rescale")
        tr = {n: [k for k, v in i["tracks"].items() if v] for n, i in m.inputs.items()}
        check(tr[SRC["mic"]] == ["1"] and tr["Desktop Audio"] == [] and tr["Mic/Aux"] == [],
              f"{m.name}: MIC on track 1 only; other audio kept off the recording")
        game_tracks = tr.get(SRC["game"], []) + tr.get(SRC["audio"], [])
        check("2" in game_tracks and "1" not in game_tracks, f"{m.name}: GAME on track 2")
    check(ga.profiles[REC_PROFILE]["params"][("AdvOut", "RecEncoder")] == "h264_texture_amf"
          and ho.profiles[REC_PROFILE]["params"][("AdvOut", "RecEncoder")] == "obs_nvenc_h264_tex", "each PC uses its own encoder choice")
    enc = ho.profiles[REC_PROFILE]["record_encoder"] or {}
    check(enc.get("rate_control") == "CQP" and enc.get("cqp") == 18 and enc.get("keyint_sec") == 2
          and enc.get("preset2") == "p5" and enc.get("tune") == "hq" and enc.get("multipass") == "qres"
          and enc.get("profile") == "high" and enc.get("lookahead") is False and enc.get("adaptive_quantization") is True
          and enc.get("bf") == 2, f"host's OBS loaded the exact NVENC settings {enc}")
    enc_a = ga.profiles[REC_PROFILE]["record_encoder"] or {}
    check(enc_a.get("rate_control") == "CQP" and enc_a.get("cqp") == 18, "AMD guest gets the closest match (CQP 18)")
    check(not room.rig.enc_warning and not a.rig.enc_warning, "no encoder warnings")
    check(ga.profiles[REC_PROFILE]["params"][("AdvOut", "RecFilePath")].endswith("Alice"), "each PC records to its own folder")
    await until(lambda: all(p.frame for p in room.peers.values()), 8, what="previews")
    frames = [await room.preview_jpeg(pid) for pid in ["host", *room.peers]]
    check(all(f and f[:2] == b"\xff\xd8" for f in frames), "low-fps previews of everyone")
    await until(lambda: all(p.mic_db > -50 for p in room.peers.values()) and room.rig.mic_db > -50, 5, what="meters")
    check(True, "MIC/GAME meters for everyone including the host")
    async with aiohttp.ClientSession() as s:
        async with s.get("http://127.0.0.1:38801/record/") as r:
            check(r.status == 200 and "Offline multicam recording" in await r.text(), "Record tab page")
        async with s.get("http://127.0.0.1:38801/app/status") as r:
            check((await r.json())["rec_recording"], "shell shows Record tab recording")
    await asyncio.sleep(1.2)
    await ws_cmd({"cmd": "record_stop"})
    check(not any(m.recording for m in (ho, ga, gb)), "Stop ends everyone's recording")
    log = room.session["log"]
    check(len(log["participants"]) == 3 and all(p["file"].endswith(".mp4") for p in log["participants"])
          and os.path.exists(log["log_path"]), "session log saved with every file + start offsets")
    check(log.get("start_spread_ms") is not None and log["start_spread_ms"] < 30
          and all(p.get("clock_error_ms") is not None for p in log["participants"] if p["role"] != "host"),
          f"session log has measured first-frame starts ({log.get('start_spread_ms')} ms spread) and clock accuracy")
    games = {p["name"]: p["game"] for p in log["participants"]}
    check(games == {"Dave": "ELDEN RING (eldenring.exe)", "Alice": "Any full-screen game", "Bob": "Oblivion (Oblivion.exe)"},
          f"session log says which game each person recorded {games}")

    print("SECOND TAKE (still in the room)")
    await ws_cmd({"cmd": "record_start"})
    await until(lambda: a.pick_request and b.pick_request, 5, what="asked again")
    ch = await room.rig.game_choices()
    check(ch["items"][0]["exe"] == "eldenring.exe" and ch["items"][0]["last"], "last game is offered first next time")
    await ws_cmd({"cmd": "record_cancel"})
    await until(lambda: not a.pick_request and not b.pick_request, 5, what="cancel reaches guests")
    check(room.session is None and not any(m.recording for m in (ho, ga, gb)), "host can cancel while people are picking")
    tk.cancel()

    print("CLOSE")
    await ws_cmd({"cmd": "close_room"})
    await until(lambda: all(m.profile == "Main" for m in (ho, ga, gb)), 6, what="restore")
    for m in (ho, ga, gb):
        tr = {n: all(i["tracks"].values()) for n, i in m.inputs.items() if n in ("Mic/Aux", "Desktop Audio")}
        check(all(tr.values()) and m.program == "My Scene", f"{m.name}: OBS back to normal (profile, scene, tracks)")
    print(f"\nALL {ok} RECORD CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
