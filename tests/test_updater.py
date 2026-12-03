"""Check for updates: fake GitHub, real download of the installer, refusal of broken downloads."""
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
    files = {"good": b"MZ" + os.urandom(300_000), "bad": b"<html>oops"}
    serve = {"which": "good"}

    async def latest(request):
        body = files["good"]
        return web.json_response({"tag_name": "build-7", "name": "Multicram build 7", "body": "New stuff",
                                  "assets": [{"name": "Multicram-Setup.exe", "size": len(body),
                                              "browser_download_url": "http://127.0.0.1:38771/dl"}]})

    async def dl(request):
        return web.Response(body=files[serve["which"]])

    app = web.Application()
    app.router.add_get("/latest", latest)
    app.router.add_get("/dl", dl)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 38771).start()
    U.API = "http://127.0.0.1:38771/latest"
    U.tempfile.tempdir = tempfile.mkdtemp()
    sys.frozen = True

    U.BUILD = 5
    up = U.Updater()
    s = await up.check()
    check(s["available"] and s["latest"] == 7 and s["notes"] == "New stuff", "newer build found (5 -> 7)")
    cmd = await up.install()
    dest = cmd[0]
    check(open(dest, "rb").read() == files["good"] and dest.endswith("Multicram-Setup.exe"), "installer downloaded intact")
    check(cmd[1:] == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"], "runs silently")
    check(up.state["restarting"] and not up.state["available"] and not os.path.exists(dest + ".part"),
          "state says restarting, temp file gone")
    U.cleanup_old()
    check(not os.path.exists(dest), "next start deletes the downloaded installer")

    U.BUILD = 7
    s = await U.Updater().check()
    check(not s["available"], "same build: up to date")

    U.BUILD = 5
    bad = U.Updater()
    await bad.check()
    serve["which"] = "bad"
    try:
        await bad.install()
        check(False, "broken download refused")
    except RuntimeError as e:
        check("incomplete" in str(e) and not os.path.exists(dest), "broken download refused, nothing run")

    sys.frozen = False
    try:
        await U.Updater().install()
        check(False, "source install blocked")
    except RuntimeError as e:
        check("source" in str(e), "running from source: install points to the downloads page")
    await runner.cleanup()
    print("ALL UPDATER CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED")


asyncio.run(main())
