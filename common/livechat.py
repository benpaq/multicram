"""Viewer chat for Multicram (read-only): YouTube and Twitch, merged into one feed.

YouTube: give a channel ID (UC...), an @handle or any channel/video link. Multicram finds
the channel's current live stream by itself and follows its chat, using the same web
endpoints YouTube's own chat window uses (no API key, no quota). When the stream ends
it goes back to watching the channel for the next one.

Twitch: anonymous read-only IRC (no login needed).

Emotes: BTTV and 7TV (global + the channel's own sets where available) are swapped in
for their codes, on top of YouTube's and Twitch's native emojis/emotes.
"""
import asyncio
import re
import time

import aiohttp

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
YT_HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
YT_COOKIES = {"CONSENT": "YES+cb", "SOCS": "CAI"}  # skip the EU consent page


def channel_page(target):
    """Channel ID / @handle / link -> (live page URL, video ID if the link already is one)."""
    t = (target or "").strip()
    if not t:
        return None, None
    m = re.search(r"(?:v=|youtu\.be/|/live/|/shorts/)([A-Za-z0-9_-]{11})", t)
    if m:
        return None, m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", t):
        return None, t
    m = re.search(r"(UC[A-Za-z0-9_-]{22})", t)
    if m:
        return f"https://www.youtube.com/channel/{m.group(1)}/live", None
    m = re.search(r"@([A-Za-z0-9._-]+)", t)
    if m:
        return f"https://www.youtube.com/@{m.group(1)}/live", None
    return f"https://www.youtube.com/@{t.lstrip('@')}/live", None


def find_live_video(html):
    """From a channel's /live page: the video ID if it's live right now, else None
    (a scheduled-but-not-started stream also lands on /live, so that's skipped)."""
    m = re.search(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})"', html)
    if not m:
        return None
    live = '"isLiveNow":true' in html or '"isLive":true' in html
    upcoming = '"isUpcoming":true' in html
    return m.group(1) if live and not upcoming else None


def find_channel_id(html):
    m = re.search(r'"(?:channelId|externalId|browseId)":"(UC[A-Za-z0-9_-]{22})"', html)
    return m.group(1) if m else None


def parse_chat_page(html):
    """From youtube.com/live_chat?v=...: (api key, client version, first continuation)."""
    key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
    ver = re.search(r'"INNERTUBE_CONTEXT_CLIENT_VERSION":"([^"]+)"', html) or \
        re.search(r'"clientVersion":"([^"]+)"', html)
    cont = re.search(r'"continuation":"([^"]+)"', html)
    return (key.group(1) if key else None, ver.group(1) if ver else "2.20240101.00.00",
            cont.group(1) if cont else None)


def _runs(runs):
    out = []
    for r in runs or []:
        if "text" in r:
            out.append({"t": r["text"]})
        elif "emoji" in r:
            e = r["emoji"]
            thumbs = (e.get("image") or {}).get("thumbnails") or []
            alt = (e.get("shortcuts") or [e.get("emojiId", "")])[0]
            if thumbs and e.get("isCustomEmoji"):
                out.append({"e": thumbs[-1]["url"], "alt": alt})
            else:
                out.append({"t": e.get("emojiId", alt)})  # standard unicode emoji
    return out


def _badges(renderer):
    kinds = set()
    for b in renderer.get("authorBadges") or []:
        br = b.get("liveChatAuthorBadgeRenderer", {})
        icon = (br.get("icon") or {}).get("iconType", "")
        tip = br.get("tooltip", "").lower()
        if icon == "OWNER" or "owner" in tip:
            kinds.add("owner")
        elif icon == "MODERATOR" or "moderator" in tip:
            kinds.add("mod")
        elif "member" in tip or br.get("customThumbnail"):
            kinds.add("member")
        elif icon == "VERIFIED":
            kinds.add("verified")
    return sorted(kinds)


def parse_yt_actions(actions):
    """innertube live chat actions -> Multicram messages."""
    msgs = []
    for a in actions or []:
        item = (a.get("addChatItemAction") or {}).get("item") or {}
        for kind, r in item.items():
            if kind not in ("liveChatTextMessageRenderer", "liveChatPaidMessageRenderer",
                            "liveChatMembershipItemRenderer", "liveChatPaidStickerRenderer"):
                continue
            m = {"id": r.get("id", ""), "platform": "youtube",
                 "author": (r.get("authorName") or {}).get("simpleText", ""),
                 "runs": _runs((r.get("message") or {}).get("runs")),
                 "badges": _badges(r), "ts": int(r.get("timestampUsec", 0)) // 1000 or int(time.time() * 1000)}
            if kind in ("liveChatPaidMessageRenderer", "liveChatPaidStickerRenderer"):
                m["kind"] = "superchat"
                m["amount"] = (r.get("purchaseAmountText") or {}).get("simpleText", "")
            elif kind == "liveChatMembershipItemRenderer":
                m["kind"] = "member"
                sub = _runs((r.get("headerSubtext") or {}).get("runs")) or \
                    [{"t": (r.get("headerSubtext") or {}).get("simpleText", "New member")}]
                m["runs"] = sub + ([{"t": " "}] + m["runs"] if m["runs"] else [])
            else:
                m["kind"] = "text"
            msgs.append(m)
    return msgs


def next_continuation(data):
    lcc = ((data.get("continuationContents") or {}).get("liveChatContinuation")) or {}
    for c in lcc.get("continuations") or []:
        for k in ("invalidationContinuationData", "timedContinuationData", "reloadContinuationData"):
            if k in c:
                return c[k].get("continuation"), int(c[k].get("timeoutMs", 3000))
    return None, 0


def parse_twitch_line(line):
    """One IRC PRIVMSG line (with tags) -> Multicram message, else None."""
    if " PRIVMSG " not in line:
        return None
    tags = {}
    rest = line
    if line.startswith("@"):
        raw, rest = line[1:].split(" ", 1)
        for kv in raw.split(";"):
            k, _, v = kv.partition("=")
            tags[k] = v.replace("\\s", " ")
    m = re.match(r":(\w+)!\S+ PRIVMSG #\S+ :(.*)", rest)
    if not m:
        return None
    text = m.group(2).rstrip("\r\n")
    if text.startswith("\x01ACTION ") and text.endswith("\x01"):
        text = text[8:-1]
    # native Twitch emotes: emotes=25:0-4,12-16/1902:6-10
    spans = []
    for part in filter(None, tags.get("emotes", "").split("/")):
        eid, _, ranges = part.partition(":")
        for rg in ranges.split(","):
            a, _, b = rg.partition("-")
            if a.isdigit() and b.isdigit():
                spans.append((int(a), int(b), eid))
    spans.sort()
    runs, pos, chars = [], 0, list(text)  # Twitch counts code points, Python strings do too
    for a, b, eid in spans:
        if a > pos:
            runs.append({"t": "".join(chars[pos:a])})
        runs.append({"e": f"https://static-cdn.jtvnw.net/emoticons/v2/{eid}/default/dark/1.0",
                     "alt": "".join(chars[a:b + 1])})
        pos = b + 1
    if pos < len(chars):
        runs.append({"t": "".join(chars[pos:])})
    badges = set()
    for b in tags.get("badges", "").split(","):
        name = b.split("/")[0]
        if name == "broadcaster":
            badges.add("owner")
        elif name == "moderator":
            badges.add("mod")
        elif name in ("subscriber", "founder"):
            badges.add("member")
        elif name == "vip":
            badges.add("vip")
    msg = {"id": tags.get("id", f"tw{time.time()}"), "platform": "twitch",
           "author": tags.get("display-name") or m.group(1), "color": tags.get("color", ""),
           "runs": runs, "badges": sorted(badges), "ts": int(tags.get("tmi-sent-ts", 0)) or int(time.time() * 1000),
           "kind": "text"}
    if tags.get("bits"):
        msg["kind"], msg["amount"] = "superchat", f"{tags['bits']} bits"
    return msg


def apply_emotes(runs, emotes):
    """Swap BTTV/7TV codes inside text runs for images."""
    if not emotes:
        return runs
    out = []
    for r in runs:
        if "t" not in r:
            out.append(r)
            continue
        words = re.split(r"(\s+)", r["t"])
        buf = ""
        for w in words:
            if w in emotes:
                if buf:
                    out.append({"t": buf})
                    buf = ""
                out.append({"e": emotes[w], "alt": w})
            else:
                buf += w
        if buf:
            out.append({"t": buf})
    return out


class ChatHub:
    """Runs the chat sources and keeps the last messages for both windows."""

    def __init__(self, on_message=None, note=print):
        self.on_message = on_message or (lambda m: None)
        self.note = note
        self.messages = []
        self.youtube = {"target": "", "state": "off", "detail": "", "video": "", "title": ""}
        self.twitch = {"channel": "", "state": "off", "detail": ""}
        self._tasks = {}
        self._seen = set()
        self.emotes = {}
        self._emote_sources = set()

    # ------------------------------------------------------------ control
    def configure(self, youtube_target, twitch_channel):
        yt, tw = (youtube_target or "").strip(), (twitch_channel or "").strip().lstrip("#").lower()
        if yt != self.youtube["target"] or (yt and "youtube" not in self._tasks):
            self._stop("youtube")
            self.youtube = {"target": yt, "state": "off", "detail": "", "video": "", "title": ""}
            if yt:
                self._tasks["youtube"] = asyncio.create_task(self._youtube_loop(yt))
        if tw != self.twitch["channel"] or (tw and "twitch" not in self._tasks):
            self._stop("twitch")
            self.twitch = {"channel": tw, "state": "off", "detail": ""}
            if tw:
                self._tasks["twitch"] = asyncio.create_task(self._twitch_loop(tw))
        if "emotes" not in self._tasks:
            self._tasks["emotes"] = asyncio.create_task(self._load_emotes("global", None))

    def _stop(self, name):
        t = self._tasks.pop(name, None)
        if t:
            t.cancel()

    def stop(self):
        for name in list(self._tasks):
            self._stop(name)

    def push(self, m):
        if not m or m["id"] in self._seen:
            return
        self._seen.add(m["id"])
        if len(self._seen) > 5000:
            self._seen = set(list(self._seen)[-2000:])
        m["runs"] = apply_emotes(m.get("runs", []), self.emotes)
        self.messages = (self.messages + [m])[-200:]
        try:
            self.on_message(m)
        except Exception:
            pass

    def status(self):
        return {"youtube": dict(self.youtube), "twitch": dict(self.twitch)}

    # ------------------------------------------------------------ YouTube
    async def _youtube_loop(self, target):
        page, direct_vid = channel_page(target)
        async with aiohttp.ClientSession(headers=YT_HEADERS, cookies=YT_COOKIES,
                                         timeout=aiohttp.ClientTimeout(total=20)) as s:
            while True:
                vid = direct_vid
                try:
                    if not vid:
                        self.youtube.update(state="waiting", detail="Waiting for the channel to go live")
                        async with s.get(page) as r:
                            html = await r.text()
                        cid = find_channel_id(html)
                        if cid and ("yt", cid) not in self._emote_sources:
                            asyncio.create_task(self._load_emotes("youtube", cid))
                        vid = find_live_video(html)
                        if not vid:
                            await asyncio.sleep(30)
                            continue
                    await self._youtube_follow(s, vid)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    net = isinstance(e, (aiohttp.ClientConnectionError, asyncio.TimeoutError))
                    self.youtube.update(state="error", detail="Can't reach YouTube right now, retrying" if net
                                        else f"YouTube chat hiccup ({type(e).__name__}), retrying")
                if direct_vid:  # a fixed video: retry a bit slower once its chat ends
                    await asyncio.sleep(30)
                else:
                    await asyncio.sleep(10)

    async def _youtube_follow(self, s, vid):
        async with s.get(f"https://www.youtube.com/live_chat?is_popout=1&v={vid}") as r:
            html = await r.text()
        key, ver, cont = parse_chat_page(html)
        if not cont:
            self.youtube.update(state="waiting", detail="That video has no live chat right now")
            return
        title = re.search(r'"title":\{"runs":\[\{"text":"([^"]+)"', html) or re.search(r"<title>([^<]+)</title>", html)
        self.youtube.update(state="live", video=vid, title=(title.group(1) if title else ""),
                            detail="Connected to the live chat")
        self.note(f"YouTube chat connected (video {vid})")
        url = "https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?prettyPrint=false" + (f"&key={key}" if key else "")
        first = True
        misses = 0
        while cont:
            body = {"context": {"client": {"clientName": "WEB", "clientVersion": ver, "hl": "en"}}, "continuation": cont}
            async with s.post(url, json=body) as r:
                if r.status != 200:
                    misses += 1
                    if misses > 5:
                        break
                    await asyncio.sleep(3)
                    continue
                data = await r.json(content_type=None)
            misses = 0
            actions = ((data.get("continuationContents") or {}).get("liveChatContinuation") or {}).get("actions")
            for m in parse_yt_actions(actions):
                if first:
                    m["backlog"] = True
                self.push(m)
            first = False
            cont, wait_ms = next_continuation(data)
            await asyncio.sleep(max(1.0, min(wait_ms / 1000, 8)))
        self.youtube.update(state="waiting", video="", detail="The stream ended. Watching for the next one")
        self.note("YouTube chat ended")

    # ------------------------------------------------------------ Twitch
    async def _twitch_loop(self, channel):
        while True:
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.ws_connect("wss://irc-ws.chat.twitch.tv:443", heartbeat=60) as ws:
                        await ws.send_str("CAP REQ :twitch.tv/tags")
                        await ws.send_str("PASS SCHMOOPIIE")
                        await ws.send_str(f"NICK justinfan{int(time.time()) % 100000}")
                        await ws.send_str(f"JOIN #{channel}")
                        self.twitch.update(state="live", detail=f"Reading #{channel}")
                        self.note(f"Twitch chat connected (#{channel})")
                        async for msg in ws:
                            if msg.type != aiohttp.WSMsgType.TEXT:
                                break
                            for line in msg.data.split("\r\n"):
                                if line.startswith("PING"):
                                    await ws.send_str("PONG :tmi.twitch.tv")
                                elif "ROOMSTATE" in line and "room-id=" in line:
                                    rid = re.search(r"room-id=(\d+)", line).group(1)
                                    if ("tw", rid) not in self._emote_sources:
                                        asyncio.create_task(self._load_emotes("twitch", rid))
                                else:
                                    self.push(parse_twitch_line(line))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                net = isinstance(e, (aiohttp.ClientConnectionError, asyncio.TimeoutError))
                self.twitch.update(state="error", detail="Can't reach Twitch right now, retrying" if net
                                   else f"Twitch chat hiccup ({type(e).__name__}), retrying")
            await asyncio.sleep(5)

    # ------------------------------------------------------------ BTTV / 7TV emotes
    async def _load_emotes(self, platform, ident):
        key = {"global": ("g", None), "youtube": ("yt", ident), "twitch": ("tw", ident)}[platform]
        self._emote_sources.add(key)
        urls = {
            "global": ["https://api.betterttv.net/3/cached/emotes/global", "https://7tv.io/v3/emote-sets/global"],
            "youtube": [f"https://api.betterttv.net/3/cached/users/youtube/{ident}", f"https://7tv.io/v3/users/youtube/{ident}"],
            "twitch": [f"https://api.betterttv.net/3/cached/users/twitch/{ident}", f"https://7tv.io/v3/users/twitch/{ident}"],
        }[platform]
        found = {}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                for u in urls:
                    try:
                        async with s.get(u) as r:
                            if r.status == 200:
                                found.update(emotes_from_json(await r.json(content_type=None)))
                    except Exception:
                        continue
        except Exception:
            pass
        self.emotes.update(found)


def emotes_from_json(data):
    """BTTV (list / {channelEmotes, sharedEmotes}) and 7TV (emote set / user) -> {code: image url}."""
    out = {}
    if isinstance(data, list):  # BTTV global
        for e in data:
            if e.get("code") and e.get("id"):
                out[e["code"]] = f"https://cdn.betterttv.net/emote/{e['id']}/1x"
        return out
    if "channelEmotes" in data or "sharedEmotes" in data:  # BTTV user
        for e in (data.get("channelEmotes") or []) + (data.get("sharedEmotes") or []):
            if e.get("code") and e.get("id"):
                out[e["code"]] = f"https://cdn.betterttv.net/emote/{e['id']}/1x"
        return out
    emote_set = data.get("emote_set") if "emote_set" in data else data  # 7TV user or set
    for e in (emote_set or {}).get("emotes") or []:
        host = ((e.get("data") or {}).get("host") or {}).get("url")
        if e.get("name") and host:
            out[e["name"]] = ("https:" + host if host.startswith("//") else host) + "/1x.webp"
    return out


async def demo_feed(hub, n=6):
    """Fake viewer messages for screenshots/tests."""
    samples = [("youtube", "LeftyLucy", "that save was insane", []), ("twitch", "dpearfan", "Kappa lmao", []),
               ("youtube", "GrayFox", "first time here, love the split screen", ["member"]),
               ("youtube", "Moddy", "please keep it PG chat", ["mod"]),
               ("twitch", "spud", "OMEGALUL he fell", []), ("youtube", "BigTipper", "for the froggy fund", [])]
    for i, (p, a, t, b) in enumerate(samples[:n]):
        m = {"id": f"demo{i}{time.time()}", "platform": p, "author": a, "runs": [{"t": t}], "badges": b,
             "ts": int(time.time() * 1000), "kind": "text"}
        if a == "BigTipper":
            m["kind"], m["amount"] = "superchat", "$5.00"
        hub.push(m)
        await asyncio.sleep(0.05)


__all__ = ["ChatHub", "parse_yt_actions", "parse_twitch_line", "channel_page", "find_live_video",
           "parse_chat_page", "next_continuation", "apply_emotes", "emotes_from_json", "demo_feed"]
