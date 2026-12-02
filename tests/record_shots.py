"""Screenshots of the Record tab (dev aid)."""
import asyncio
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "guest"))
from tests.mock_obs import MockOBS  # noqa
import host.multicram_host as H  # noqa
import guest_core as G  # noqa
import multicram as MC  # noqa
from record.rig import SRC  # noqa
from playwright.async_api import async_playwright  # noqa

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/rec"
os.makedirs(OUT, exist_ok=True)


def mk(port, pw, name):
    m = MockOBS(port, pw, name=name)
    m.add_scene("My Scene"); m.add_input("Mic/Aux", "wasapi_input_capture")
    return m


async def talk(ms):
    import math
    t = 0
    while True:
        t += 1
        for i, m in enumerate(ms):
            v = 0.25 + 0.2 * math.sin(t / 3 + i)
            await m.meters({SRC["mic"]: max(0.001, v if i != 2 else 0.002), SRC["game"]: 0.08 + 0.05 * math.cos(t / 4 + i),
                            SRC["audio"]: 0.08})
        await asyncio.sleep(0.1)


async def main():
    mocks = [mk(36455 + i, "p", n) for i, n in enumerate(("host", "alice", "bob"))]
    for m in mocks:
        await m.start()
    apps = []
    for i, name in enumerate(("Dave", "Ben", "Zach")):
        tmp = tempfile.mkdtemp()
        H.CONFIG_PATH = os.path.join(tmp, "h.json"); G.CONFIG_PATH = os.path.join(tmp, "g.json")
        MC.Shared.path = os.path.join(tmp, "s.json"); MC.MulticramApp.record_path = os.path.join(tmp, "r.json")
        a = MC.MulticramApp(port=38901 + i)
        a.host.cfg.update(public_host="127.0.0.1", control_port=39201 + i)
        mocks[i].config_dir = os.path.join(tmp, "obs")
        a.rcfg.update(obs_port=36455 + i, obs_password="p", rec_folder=os.path.join(tmp, "rec"), rec_name=name,
                      obs_config_dir=mocks[i].config_dir)
        await a.start()
        apps.append(a)
    host = apps[0]
    await host.rec_command(None, {"cmd": "role", "role": "host"})
    await host.rec_command(None, {"cmd": "format", "format": "double", "fps": 60, "quality": "indistinguishable"})
    r = host.room.rig
    await r.source("game", "game"); c = await r.source("cam", "cam"); await r.source("cam", "cam", c["items"][0]["value"])
    await r.source("mic", "mic", "{mv7}")
    await host.rec_command(None, {"cmd": "open_room"})
    for a in apps[1:]:
        await a.rec_command(None, {"cmd": "role", "role": "guest"})
        await a.rec_command(None, {"cmd": "join", "invite": host.room.invite(), "name": a.rcfg["rec_name"]})
    await asyncio.sleep(1.5)
    g1 = apps[1].room.rig
    await g1.source("game", "game"); await g1.source("cam", "none"); await g1.source("mic", "mic", "{arctis}")
    asyncio.create_task(talk(mocks))
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await b.new_page(viewport={"width": 1240, "height": 1150}, color_scheme="dark")
        pg.on("pageerror", lambda e: print("PAGE ERROR", e))
        await pg.goto("http://127.0.0.1:38901/"); await pg.wait_for_timeout(600)
        await pg.click("[data-pick=record]"); await pg.wait_for_timeout(4500)
        await pg.screenshot(path=f"{OUT}/1_host_waiting.png")
        g2 = apps[2].room.rig
        await g2.source("game", "game"); await g2.source("cam", "none"); await g2.source("mic", "mic", "default")
        for _ in range(60):
            if host.room.everyone_ready()[0]:
                break
            await asyncio.sleep(0.2)
        await host.rec_command(None, {"cmd": "record_start"})
        pg2 = await b.new_page(viewport={"width": 1000, "height": 1000}, color_scheme="light")
        pg2.on("pageerror", lambda e: print("PAGE ERROR (guest)", e))
        await pg2.goto("http://127.0.0.1:38902/"); await pg2.wait_for_timeout(600)
        await pg2.click("[data-role=record]"); await pg2.wait_for_timeout(3000)
        await pg2.screenshot(path=f"{OUT}/3a_guest_pick.png")
        hf = pg.frame_locator("#f_record")
        await hf.locator("#pick_list button", has_text="ELDEN RING").click(); await pg.wait_for_timeout(2500)
        await pg.screenshot(path=f"{OUT}/2a_host_picking.png")
        await pg2.frame_locator("#f_record").locator("#pick_list button", has_text="Oblivion").click()
        await apps[2].rec_command(None, {"cmd": "pick_game", "value": "any"})
        for _ in range(100):
            if (host.room.session or {}).get("state") == "countdown":
                break
            await asyncio.sleep(0.05)
        await pg2.wait_for_timeout(1700)
        await pg2.screenshot(path=f"{OUT}/3b_guest_countdown.png")
        await pg.wait_for_timeout(5000)
        await pg.screenshot(path=f"{OUT}/2_host_recording.png")
        await pg2.wait_for_timeout(500)
        await pg2.screenshot(path=f"{OUT}/3_guest_recording.png")
        await host.rec_command(None, {"cmd": "record_stop"})
        await pg.wait_for_timeout(1500)
        fr = pg.frame_locator("#f_record")
        await fr.locator("#h_summary").scroll_into_view_if_needed(); await pg.wait_for_timeout(500)
        await pg.screenshot(path=f"{OUT}/4_host_done.png")
        await b.close()
    print("saved", OUT)


if __name__ == "__main__":
    asyncio.run(main())
