"""Speaker-based layout switcher. Pure logic, no OBS calls, so it's testable.

Layout keys: "host", "guest", "both", "idle".
"""
import time
from collections import deque


class Switcher:
    def __init__(self, hold_ms=1500, both_min_ms=900, idle_ms=5000,
                 guest_delay_ms=400, host_delay_ms=0, enabled_layouts=("host", "guest", "both", "idle")):
        self.hold_ms = hold_ms
        self.both_min_ms = both_min_ms
        self.idle_ms = idle_ms
        self.guest_delay_ms = guest_delay_ms
        self.host_delay_ms = host_delay_ms
        self.enabled_layouts = set(enabled_layouts)
        self.auto = True
        self.forced = None
        self.current = None
        self.last_switch = -1e9
        self.host_talk = False
        self.guest_talk = False
        self.last_starter = "host"
        self._both_since = None
        self._silence_since = None
        self._queue = deque()  # (apply_at, who, talking)

    # raw talk events (from meters / control channel)
    def set_host(self, talking, now=None):
        now = time.monotonic() if now is None else now
        self._queue.append((now + self.host_delay_ms / 1000, "host", talking))

    def set_guest(self, talking, now=None):
        now = time.monotonic() if now is None else now
        self._queue.append((now + self.guest_delay_ms / 1000, "guest", talking))

    def note_external(self, key, now=None):
        """Someone toggled a layout by hand in OBS; treat it as the current one."""
        self.current = key
        self.last_switch = time.monotonic() if now is None else now

    def force(self, key):
        self.forced = key

    def release(self):
        self.forced = None

    def _apply_due(self, now):
        # events are appended in time order per source; delays may differ, so scan all
        keep = deque()
        for ev in self._queue:
            at, who, talking = ev
            if at <= now:
                if who == "host":
                    if talking and not self.host_talk:
                        self.last_starter = "host"
                    self.host_talk = talking
                else:
                    if talking and not self.guest_talk:
                        self.last_starter = "guest"
                    self.guest_talk = talking
            else:
                keep.append(ev)
        self._queue = keep

    def _ok(self, key):
        return key in self.enabled_layouts

    def tick(self, now=None):
        """Returns the layout key to switch to, or None for no change."""
        now = time.monotonic() if now is None else now
        self._apply_due(now)

        if self.forced:
            desired = self.forced
            if desired != self.current:
                self.current, self.last_switch = desired, now
                return desired
            return None
        if not self.auto:
            return None

        h, g = self.host_talk, self.guest_talk
        desired = self.current
        if h or g:
            self._silence_since = None
        if h and g:
            if self._both_since is None:
                self._both_since = now
            if self._ok("both") and (now - self._both_since) * 1000 >= self.both_min_ms:
                desired = "both"
            elif self.current in ("host", "guest", "both"):
                desired = self.current
            else:
                desired = self.last_starter
        else:
            self._both_since = None
            if h:
                desired = "host"
            elif g:
                desired = "guest"
            else:
                if self._silence_since is None:
                    self._silence_since = now
                if self._ok("idle") and (now - self._silence_since) * 1000 >= self.idle_ms:
                    desired = "idle"

        if desired is None or not self._ok(desired) or desired == self.current:
            return None
        if self.current is not None and (now - self.last_switch) * 1000 < self.hold_ms:
            return None
        self.current, self.last_switch = desired, now
        return desired
