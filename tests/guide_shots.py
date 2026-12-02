"""Screenshots of both setup guides (dev aid)."""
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

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/guide"
os.makedirs(OUT, exist_ok=True)


async def talk(mock, name, mul):
    while True:
        await mock.meters({name: mul})
        await asyncio.sleep(0.05)


async def main():
    hobs, gobs = MockOBS(44455, "a"), MockOBS(44456, "b")
    hobs.add_scene("Just Chatting"); hobs.add_input("Mic/Aux", "wasapi_input_capture")
    gobs.add_scene("My Stream"); gobs.add_input("Mic/Aux", "wasapi_input_capture")
    gobs.add_input("Desktop Audio", "wasapi_output_capture")
    await hobs.start(); await gobs.start()

    tmp1, tmp2 = tempfile.mkdtemp(), tempfile.mkdtemp()
    H.CONFIG_PATH = os.path.join(tmp1, "host.json"); G.CONFIG_PATH = os.path.join(tmp1, "guest.json")
    MC.Shared.path = os.path.join(tmp1, "shared.json")
    host_app = MC.MulticramApp(port=48787)
    host_app.host.cfg.update(obs_port=44455, obs_password="a", public_host="127.0.0.1", srt_port=49000,
                             control_port=49001, audio_layers=False)
    await host_app.start()

    H.CONFIG_PATH = os.path.join(tmp2, "host.json"); G.CONFIG_PATH = os.path.join(tmp2, "guest.json")
    MC.Shared.path = os.path.join(tmp2, "shared.json")
    guest_app = MC.MulticramApp(port=48788)
    guest_app.guest.cfg.update(obs_port=44456, obs_password="b", name="Benpaq")
    guest_app.guest.core.cfg = guest_app.guest.cfg
    await guest_app.start()
    asyncio.create_task(talk(gobs, "Multicram Mic", 0.3))

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await b.new_page(viewport={"width": 1000, "height": 1250}, color_scheme="dark")
        pg.on("pageerror", lambda e: print("PAGE ERROR", e))
        await pg.goto("http://127.0.0.1:48787/"); await pg.wait_for_timeout(800)
        await pg.click("[data-pick=host]"); await pg.wait_for_timeout(3800)
        await pg.screenshot(path=f"{OUT}/1_host_guide_start.png")
        fr = pg.frame_locator("#f_host")
        await fr.locator("#enableHosting").click(); await pg.wait_for_timeout(2500)
        await fr.locator("#hg_mic").select_option("Mic/Aux"); await pg.wait_for_timeout(400)
        await fr.locator("#hostGuide .modes[data-role=game] [data-mode=display]").click(); await pg.wait_for_timeout(900)
        await fr.locator("#hostGuide select.pick[data-role=game]").select_option("0"); await pg.wait_for_timeout(900)
        await pg.screenshot(path=f"{OUT}/2_host_guide_mid.png")
        invite = host_app.host.invite()

        pg2 = await b.new_page(viewport={"width": 560, "height": 1500}, color_scheme="light")
        pg2.on("pageerror", lambda e: print("PAGE ERROR", e))
        await pg2.goto("http://127.0.0.1:48788/"); await pg2.wait_for_timeout(800)
        await pg2.click("[data-pick=guest]"); await pg2.wait_for_timeout(600)
        gf = pg2.frame_locator("#f_guest")
        await gf.locator("[data-tab=setup]").click(); await pg2.wait_for_timeout(3500)
        await pg2.screenshot(path=f"{OUT}/3_guest_guide_start.png")
        await gf.locator("#f_invite").fill(invite); await pg2.wait_for_timeout(2500)
        await gf.locator(".modes[data-role=game] [data-mode=game]").click(); await pg2.wait_for_timeout(900)
        await gf.locator("select.pick[data-role=mic]").select_option("1"); await pg2.wait_for_timeout(1200)
        await pg2.screenshot(path=f"{OUT}/4_guest_guide_mid.png", full_page=True)
        await gf.locator(".modes[data-role=audio] [data-mode=none]").click(); await pg2.wait_for_timeout(800)
        await host_app.host.obs.call("SetCurrentProgramScene", {"sceneName": H.SCENE_MULTICAM})
        await gf.locator("#g_go").click(); await pg2.wait_for_timeout(5000)
        await pg2.set_viewport_size({"width": 560, "height": 1100})
        await pg2.screenshot(path=f"{OUT}/5_guest_live.png")
        await fr.locator("[data-htab=room]").click(); await pg.wait_for_timeout(3500)
        await fr.locator("[data-lrows=room]").scroll_into_view_if_needed(); await pg.wait_for_timeout(1800)
        await pg.screenshot(path=f"{OUT}/6_host_layouts.png")
        await fr.locator("#t_hold").scroll_into_view_if_needed(); await pg.wait_for_timeout(800)
        await pg.screenshot(path=f"{OUT}/7_host_tuning.png")
        from common.livechat import demo_feed
        await host_app.host.dock_command({"cmd": "chat", "text": "you ready? going live in a sec"})
        await guest_app.guest.core.send_chat("ready! mic check one two")
        await demo_feed(host_app.host.hub, 6)
        await host_app.host.dock_command({"cmd": "settings", "settings": {"chat_youtube": "@benpaq"}})
        await pg.wait_for_timeout(800)
        await fr.locator("#chatbox").scroll_into_view_if_needed(); await pg.wait_for_timeout(600)
        await pg.screenshot(path=f"{OUT}/8_host_chat_us.png")
        await fr.locator("#chatbox [data-ct=viewers]").click(); await pg.wait_for_timeout(600)
        await pg.screenshot(path=f"{OUT}/9_host_chat_viewers.png")
        await host_app.host.dock_command({"cmd": "countdown", "secs": 30, "go_live": False})
        await pg2.wait_for_timeout(1500)
        await gf.locator("#chatbox").scroll_into_view_if_needed(); await pg2.wait_for_timeout(500)
        await pg2.screenshot(path=f"{OUT}/10_guest_chat.png", full_page=False)
        await pg2.evaluate("window.scrollTo(0,0)")
        await gf.locator("#tally").scroll_into_view_if_needed(); await pg2.wait_for_timeout(500)
        await pg2.screenshot(path=f"{OUT}/11_guest_countdown.png")
        await b.close()
    print("saved", OUT)


if __name__ == "__main__":
    asyncio.run(main())
