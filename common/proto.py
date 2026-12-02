"""Shared bits: invite codes, talk detection, control-channel defaults."""
import base64
import json
import secrets
import time

APP_NAME = "Multicram"
PROTO_VERSION = 1
DEFAULT_SRT_PORT = 9000      # UDP, forward on host
DEFAULT_CONTROL_PORT = 9001  # TCP, forward on host
DEFAULT_DOCK_PORT = 8787     # TCP, localhost only on host
FEED_SCENE = "Multicram Feed"        # scene the guest app builds in HIS OBS
GUEST_PROFILE = "Multicram"          # dedicated OBS profile on guest side
INVITE_PREFIX = "MCR1-"


def make_invite(host, srt_port, control_port, token, passphrase, latency_ms):
    raw = json.dumps({"h": host, "s": srt_port, "c": control_port, "t": token,
                      "p": passphrase, "l": latency_ms}, separators=(",", ":"))
    return INVITE_PREFIX + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def parse_invite(code):
    code = code.strip()
    if not code.startswith(INVITE_PREFIX):
        raise ValueError("That doesn't look like an invite code (should start with MCR1-)")
    body = code[len(INVITE_PREFIX):]
    body += "=" * (-len(body) % 4)
    d = json.loads(base64.urlsafe_b64decode(body.encode()))
    return {"host": d["h"], "srt_port": int(d["s"]), "control_port": int(d["c"]),
            "token": d["t"], "passphrase": d["p"], "latency_ms": int(d.get("l", 300))}


def new_secret(n=18):
    # SRT passphrases must be 10-79 chars; urlsafe so it can sit in a URL query
    return secrets.token_urlsafe(n)


def srt_url(host, port, mode, passphrase, latency_ms, extra=""):
    """OBS/ffmpeg SRT URLs take latency in MICROseconds."""
    url = (f"srt://{host}:{port}?mode={mode}&latency={int(latency_ms) * 1000}"
           f"&passphrase={passphrase}&pbkeylen=16")
    return url + (("&" + extra) if extra else "")


class TalkDetector:
    """Level (dBFS) stream -> talking bool, with attack and release so
    breaths/keyclicks don't trigger and word gaps don't drop out."""

    def __init__(self, threshold_db=-38.0, attack_ms=120, release_ms=700):
        self.threshold_db = threshold_db
        self.attack_ms = attack_ms
        self.release_ms = release_ms
        self.talking = False
        self.level_db = -100.0
        self._above_since = None
        self._last_above = 0.0

    def feed(self, level_db, now=None):
        """Returns True if the talking state changed."""
        now = time.monotonic() if now is None else now
        self.level_db = level_db
        if level_db >= self.threshold_db:
            self._last_above = now
            if self._above_since is None:
                self._above_since = now
            if not self.talking and (now - self._above_since) * 1000 >= self.attack_ms:
                self.talking = True
                return True
        else:
            self._above_since = None
            if self.talking and (now - self._last_above) * 1000 >= self.release_ms:
                self.talking = False
                return True
        return False


def peak_db_from_meter(levels_mul):
    """obs-websocket inputLevelsMul = [[magnitude, peak, inputPeak], ...] per channel.
    Uses post-fader peak so a muted/turned-down mic never counts as talking."""
    from .obsws import mul_to_db
    best = 0.0
    for ch in levels_mul or []:
        if len(ch) >= 2:
            best = max(best, ch[1])
    return mul_to_db(best)


class MonoCheck:
    """Spots a mic that only comes out of one side (common with XLR interfaces like a
    Scarlett, where input 1 is 'left'). OBS's own fix is the Mono checkbox, which
    obs-websocket can't flip, so we detect it and say exactly where to click."""

    def __init__(self, window=40):
        self.window = window
        self.samples = []   # True = lopsided, False = balanced, while there's real sound
        self.state = "unknown"  # unknown | ok | one_sided

    def feed(self, levels_mul):
        from .obsws import mul_to_db
        chans = [ch[1] for ch in (levels_mul or []) if len(ch) >= 2]
        if len(chans) < 2:
            if chans:
                self.state = "ok"
            return self.state
        a, b = mul_to_db(chans[0]), mul_to_db(chans[1])
        if max(a, b) < -42:      # too quiet to judge
            return self.state
        self.samples.append(abs(a - b) > 18)
        self.samples = self.samples[-self.window:]
        if len(self.samples) >= 12:
            ratio = sum(self.samples) / len(self.samples)
            self.state = "one_sided" if ratio > 0.8 else ("ok" if ratio < 0.3 else self.state)
        return self.state
