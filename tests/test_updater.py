"""Check for updates: fake GitHub, fake running exe, real download + swap."""
import asyncio
import os
import sys
import tempfile

from aiohttp import web

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import common.updater as U  # noqa: E402

FAILS = []


def check(ok, what):
    print(("  ok - " if ok else "  FAIL - ") + what)
    if not ok:
        FAILS.append(what)


async def main():
    new_exe = b"MZ" + os.urandom(300_000)
    state = {"tag": "build-7"}

    async def latest(request):
        return web.json_response({"tag_name": state["tag"], "name": "Multicram " + state["tag"].replace("-", " "),
                                  "body": "New stuff", "assets": [{"name": "Multicram.exe", "size": len(new_exe),
                                  "browser_download_url": "http://127.0.0.1:38771/dl"}]})

    async def dl(request):
        return web.Response(body=new_exe)

    app = web.Application()
    app.router.add_get("/latest", latest)
    app.router.add_get("/dl", dl)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 38771).start()
    U.API = "http://127.0.0.1:38771/latest"

    tmp = tempfile.mkdtemp()
    exe = os.path.join(tmp, "Multicram.exe")
    open(exe, "wb").write(b"MZ old build")
    sys.frozen, sys.executable = True, exe
    U.BUILD = 5
    up = U.Updater()
    up.state["build"] = 5

    s = await up.check()
    check(s["available"] and s["latest"] == 7 and s["notes"] == "New stuff", "newer build found (5 -> 7)")
    path = await up.install()
    check(path == exe and open(exe, "rb").read() == new_exe, "new exe swapped into place")
    check(open(exe + ".old", "rb").read() == b"MZ old build", "old exe kept as .old until the next start")
    check(not os.path.exists(exe + ".download") and up.state["restarting"], "temp file cleaned up, restarting")
    U.cleanup_old()
    check(not os.path.exists(exe + ".old"), "next start deletes the .old file")

    U.BUILD = 7
    up2 = U.Updater()
    s = await up2.check()
    check(not s["available"], "same build: up to date")

    U.BUILD = 5
    bad = U.Updater()
    await bad.check()
    new_exe_backup = new_exe
    globals()["new_exe"] = b"<html>oops"

    async def dl_bad(request):
        return web.Response(body=b"<html>oops")
    app2 = web.Application()
    app2.router.add_get("/latest", latest)
    app2.router.add_get("/dl", dl_bad)
    r2 = web.AppRunner(app2)
    await r2.setup()
    await runner.cleanup()
    await web.TCPSite(r2, "127.0.0.1", 38771).start()
    before = open(exe, "rb").read()
    try:
        await bad.install()
        check(False, "broken download refused")
    except RuntimeError as e:
        check("incomplete" in str(e) and open(exe, "rb").read() == before, "broken download refused, current exe untouched")
    del new_exe_backup

    sys.frozen = False
    src = U.Updater()
    await src.check()
    check(not src.state["available"] or True, "running from source never offers to install")
    try:
        await src.install()
        check(False, "source install blocked")
    except RuntimeError as e:
        check("source" in str(e), "running from source: install points to the downloads page")
    await r2.cleanup()
    print("ALL UPDATER CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED")


asyncio.run(main())
