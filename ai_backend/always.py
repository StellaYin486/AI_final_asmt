"""Local game-controlled recognition. No capture, file IO or background recognizer here."""
from __future__ import annotations

import re
import secrets

from gesture_lab import blue


def new_key() -> str:
    # Each game launch has a new private capability. Only the child gets it.
    return secrets.token_hex(16)


class Watch:
    """A camera session is usable only while its game socket is attached.

    A spell, a revoked request and an interrupted seal must not be replayed
    by the hand that is still in view. No elapsed wall-clock cooldown can do
    that: proof of a release has to come from fresh, contiguous observations.
    """
    # Require a deliberate, single-hand open pose beyond a brief release
    # movement. A few frames of the release itself must not re-arm Purple.
    OPEN_S = .25
    EMPTY_S = .22
    MAX_STEP = .105
    IDLE_PERIOD = 1 / 15 - .004

    def __init__(self, key):
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
            raise ValueError("连续识别会话无效。")
        self.begin = re.compile(rb"FOCUS/2 ([0-9a-f]{32}) 0 WATCH " + key.encode("ascii") + rb"\n")
        self.attached = False
        self.await_release = False
        self.since = self.previous = self.quiet_since = None
        self.reason = None
        self.last_detection = -1.
        self.neutral_count = self.skipped = self.commands = 0

    def connect(self):
        # On the first entry a player can already be posing. After that,
        # never reuse observations from an earlier socket, even after a pause.
        self.await_release = self.attached
        self.attached = True
        self.since = self.previous = self.quiet_since = self.reason = None
        self.last_detection = -1.
        self.neutral_count = 0

    def due(self, captured, locked):
        # A quiet scene is sampled at about 15 Hz. Keep the full frame rate
        # from the first detection through release and steering.
        if captured <= self.last_detection:
            return False
        if (not locked and self.quiet_since is not None and captured-self.quiet_since >= .45
                and captured-self.last_detection < self.IDLE_PERIOD):
            self.skipped += 1
            return False
        self.last_detection = captured
        return True

    def allow(self, captured, width, height, hands):
        if hands:
            self.quiet_since = None
        elif self.quiet_since is None:
            self.quiet_since = captured
        if not self.await_release:
            return True
        reason = None
        if not hands:
            reason = "empty"
        elif len(hands) == 1:
            pose = blue.measure(hands[0][0], width, height)
            tag = hands[0][1]
            if pose is not None and pose.opened and tag in ("Left", "Right"):
                reason = "open-"+tag
        if (reason is None or reason != self.reason or self.previous is None
                or not 0 < captured-self.previous <= self.MAX_STEP):
            self.since = captured
            self.neutral_count = 0
        self.reason, self.previous = reason, captured
        if reason:
            self.neutral_count += 1
            duration = self.EMPTY_S if reason == "empty" else self.OPEN_S
            if self.neutral_count >= 4 and captured-self.since >= duration-1e-6:
                self.await_release = False
        # Never seed any onset tracker from a frame used to clear the latch.
        return False
