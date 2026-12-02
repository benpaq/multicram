"""Screenshots of the one-window app (dev aid)."""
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
from playwright.async_api import async_playwright  # noqa

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shell"
os.makedirs(OUT, exist_ok=True)
TMP = tempfile.mkdtemp()
H.CONFIG_PATH = os.path.join(TMP, "host.json")
G.CONFIG_PATH = os.path.join(TMP, "guest.json")
MC.Shared.path = os.path.join(TMP, "shared.json")


async def talk(mock, name, mul):
    while True:
        await mock.meters({name: mul})
        await asyncio.sleep(0.05)


async def main():
    hobs, gobs, mine = MockOBS(34455, "a"), MockOBS(34456, "b"), MockOBS(34457, "c")
    hobs.add_scene("Just Chatting"); hobs.add_input("Mic/Aux", "wasapi_input_capture")
    for m in (gobs, mine):
        for sc in ("Gameplay", "Facecam"):
            m.add_scene(sc)
        m.add_input("Mic/Aux", "wasapi_input_capture"); m.add_input("Game Audio", "wasapi_process_output_capture")
        m.add_input("Desktop Audio", "wasapi_output_capture")
    for m in (hobs, gobs, mine):
        await m.start()
    app = MC.MulticramApp(port=38787)
    app.host.cfg.update(obs_port=34455, obs_password="a", public_host="127.0.0.1", srt_port=39000, control_port=39001)
    app.guest.cfg.update(obs_port=34457, obs_password="c")
    url = await app.start()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await b.new_page(viewport={"width": 1120, "height": 820}, color_scheme="dark")
        pg.on("pageerror", lambda e: print("PAGE ERROR", e))
        await pg.goto(url); await pg.wait_for_timeout(1200)
        await pg.screenshot(path=f"{OUT}/1_first_run.png")
        await pg.click("[data-pick=host]"); await pg.wait_for_timeout(800)
        await pg.screenshot(path=f"{OUT}/2_host_gate.png")
        await app.host.start_hosting(); await asyncio.sleep(1.5)
        await app.host.obs.call("SetCurrentProgramScene", {"sceneName": H.SCENE_MULTICAM})
        gc = G.load_config()
        gc.update(invite=app.host.invite(), name="Benpaq", game_scene="Gameplay", cam_scene="Facecam",
                  game_inputs=["Game Audio"], obs_port=34456, obs_password="b")
        other = G.GuestCore(gc)
        await other.connect()
        await app.host.obs.call("StartStream")
        asyncio.create_task(talk(gobs, "Mic/Aux", 0.4))
        await asyncio.sleep(2)
        await pg.click("[data-theme-btn=light]"); await pg.wait_for_timeout(1200)
        await pg.screenshot(path=f"{OUT}/3_host_light.png")
        fr = pg.frame_locator("#f_host")
        await fr.locator("#layersBox").scroll_into_view_if_needed()
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=f"{OUT}/3b_host_audio.png")
        await pg.click("[data-role=guest]"); await pg.wait_for_timeout(900)
        await pg.click("[data-theme-btn=dark]"); await pg.wait_for_timeout(900)
        await pg.screenshot(path=f"{OUT}/4_guest_dark.png")
        await b.close()
    print("saved", OUT)


if __name__ == "__main__":
    asyncio.run(main())
