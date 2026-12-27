"""Synthetic fingertip sequences only. No camera, training or recorded hand data."""
import unittest

import numpy as np

from gesture_lab.protocol import TURN_LENGTH
from gesture_lab.session import observation
from gesture_lab.turn import analyze_turn


WIDTH, HEIGHT = 640, 360
CUE = .80
# Wrist-relative pixel units. Negative z points toward the camera. The wrist
# and four MCPs lie in the yz plane, so the hand is edge-on from the start.
OPEN = np.array([
    [0, 0, 0],
    [-7, -23, -21], [-8, -48, -41], [-7, -66, -57], [-7, -84, -68],
    [0, -31, -78], [-2, -42, -110], [-3, -49, -128], [-4, -56, -144],
    [0, -9, -85], [-1, -10, -120], [-2, -11, -143], [-3, -12, -161],
    [0, 14, -80], [-1, 19, -113], [-2, 22, -133], [-3, 26, -149],
    [0, 33, -67], [-2, 46, -92], [-3, 54, -106], [-4, 61, -119],
], dtype=float)
CHARGE = OPEN.copy()
# Thumb, index and middle tips touch. Ring and little fingers remain extended.
CHARGE[2:5] = [[-21, -41, -47], [-36, -34, -65], [-46, -23, -79]]
CHARGE[6:9] = [[-21, -31, -103], [-41, -29, -100], [-46, -26, -84]]
CHARGE[10:13] = [[-25, -10, -109], [-46, -15, -101], [-46, -19, -83]]


def finger_pose(start, end, u):
    """Interpolate bone directions so curled fingertips follow arcs."""
    if u <= 0 or u >= 1:
        return (start if u <= 0 else end).copy()
    a = start[1:13].reshape(3, 4, 3)
    b = end[1:13].reshape(3, 4, 3)
    v, w = np.diff(a, axis=1), np.diff(b, axis=1)
    lv, lw = (np.linalg.norm(x, axis=2, keepdims=True) for x in (v, w))
    v, w = v / lv, w / lw
    angle = np.arccos(np.clip((v*w).sum(axis=2, keepdims=True), -1, 1))
    angle = np.maximum(angle, 1e-7)
    direction = (np.sin((1-u)*angle)*v + np.sin(u*angle)*w) / np.sin(angle)
    offsets = np.cumsum(direction * ((1-u)*lv + u*lw), axis=1)
    p = start.copy()
    p[1:13].reshape(3, 4, 3)[:, 1:] = a[:, :1] + offsets
    return p


def sequence(kind, fps=30, mirror=False):
    """Build a 2.6-second window, moving only fingers in genuine releases."""
    start, end = CHARGE.copy(), OPEN.copy()
    if kind == 'no_charge':
        start[:] = OPEN
    elif kind == 'index_only':
        start[9:13] = OPEN[9:13]
    elif kind == 'middle_only':
        start[5:9] = OPEN[5:9]
    elif kind == 'compact':
        # All three fingertips project close together even after full extension.
        end[2:5] = [[-8, -30, -52], [-8, -35, -77], [-8, -40, -98]]
        end[6:9, 1] = [-33, -34, -36]
    elif kind in ('hold', 'drop', 'missing', 'rigid'):
        end[:] = CHARGE
    elif kind == 'one_uncurls':
        end[9:13] = CHARGE[9:13]
    elif kind == 'folded':
        start[14:17] = end[14:17] = [[-25, 14, -99], [-42, 14, -86], [-31, 14, -73]]
        start[18:21] = end[18:21] = [[-23, 33, -82], [-35, 33, -71], [-26, 33, -60]]
    elif kind not in ('release', 'slow', 'partial', 'gap', 'jump', 'two_hands', 'away'):
        raise ValueError(kind)

    duration = 1.35 if kind == 'slow' else .40
    rows = []
    for frame in range(round(2.6 * fps)):
        t = frame / fps
        progress = np.clip((t - CUE) / duration, 0., 1.)
        u = progress * progress * (3 - 2 * progress)
        if kind == 'partial':
            u *= .40
        p = finger_pose(start, end, u)
        if mirror:
            p[:, 0] *= -1
        if kind == 'away':
            p[:, 2] *= -1
        p += [320, 180, 0]
        if kind == 'drop':
            p[:, 1] += u * 185
        if kind == 'rigid':
            p[:, 0] += u * 45
        if kind == 'jump':
            p[:, 0] += 135 if t > CUE else -135
        hand = (p / [WIDTH, HEIGHT, WIDTH], "Right" if mirror else "Left")
        hands = [hand]
        if (kind == 'missing' and t > CUE) or (kind == 'drop' and u > .90):
            hands = []
        if CUE < t < CUE + duration:
            if kind == 'gap':
                hands = []
            if kind == 'two_hands':
                hands = [hand, (hand[0] + [.25, 0, 0], "Right")]
        rows.append(observation(t, hands))
    return rows


class PurpleFingerTests(unittest.TestCase):
    def test_fixture_keeps_palm_ring_and_little_fingers_fixed(self):
        points = np.array([r['points'] for r in sequence('release')])
        fixed = [0, 1, 5, 9, *range(13, 21)]
        self.assertTrue(np.all(points[:, fixed] == points[0, fixed]))
        self.assertTrue(np.all(points[:, [0, 5, 9, 13, 17], 0] == .5))
        self.assertTrue(np.all(points[-1, [8, 12], 2] < points[0, [8, 12], 2]))

    def test_fast_and_slow_opening_without_palm_motion(self):
        for kind in ('release', 'slow', 'compact'):
            for fps, mirror in ((15, False), (24, True), (30, False), (30, True), (60, False)):
                with self.subTest(kind=kind, fps=fps, mirror=mirror):
                    rows = sequence(kind, fps=fps, mirror=mirror)
                    event = analyze_turn(rows, WIDTH, HEIGHT)
                    self.assertTrue(event['armed'])
                    self.assertTrue(event['fired'])
                    self.assertLess(event['armed_at'], CUE)
                    self.assertGreater(event['fired_at'], CUE)
                    self.assertLessEqual(event['fired_at'], rows[-1]['t'])

    def test_requires_both_contacts(self):
        for kind in ('no_charge', 'index_only', 'middle_only'):
            with self.subTest(kind=kind):
                event = analyze_turn(sequence(kind), WIDTH, HEIGHT)
                self.assertFalse(event['armed'])
                self.assertFalse(event['fired'])

    def test_alternating_pinches_do_not_prove_simultaneous_contact(self):
        first = sequence('index_only')
        second = sequence('middle_only')
        rows = [r if i % 2 else second[i] for i, r in enumerate(first)]
        event = analyze_turn(rows, WIDTH, HEIGHT)
        self.assertFalse(event['armed'])
        self.assertFalse(event['fired'])

    def test_requires_a_complete_opening_toward_camera(self):
        for kind in ('hold', 'partial', 'one_uncurls', 'rigid', 'away'):
            with self.subTest(kind=kind):
                event = analyze_turn(sequence(kind), WIDTH, HEIGHT)
                self.assertTrue(event['armed'])
                self.assertFalse(event['fired'])

    def test_folded_ring_and_little_fingers_do_not_qualify(self):
        event = analyze_turn(sequence('folded'), WIDTH, HEIGHT)
        self.assertFalse(event['armed'])
        self.assertFalse(event['fired'])

    def test_movement_ambiguity_or_loss_is_not_a_release(self):
        for kind in ('drop', 'missing', 'two_hands', 'gap', 'jump'):
            with self.subTest(kind=kind):
                event = analyze_turn(sequence(kind), WIDTH, HEIGHT)
                self.assertTrue(event['armed'])
                self.assertFalse(event['fired'])

    def test_complete_motion_after_deadline_is_ignored(self):
        rows = sequence('release')
        for row in rows:
            row['t'] += TURN_LENGTH - CUE
        event = analyze_turn(rows, WIDTH, HEIGHT)
        self.assertTrue(event['armed'])
        self.assertFalse(event['fired'])

    def test_slow_opening_paused_partway_does_not_fire(self):
        rows = sequence("slow")
        # Stop at 60% of the opening time, with both fingers still bent.
        cut = next(i for i,r in enumerate(rows) if r["t"] >= CUE + 1.35*.60)
        stalled = rows[:cut] + [dict(rows[cut], t=r["t"]) for r in rows[cut:]]
        self.assertFalse(analyze_turn(stalled,WIDTH,HEIGHT)["fired"])
        self.assertTrue(analyze_turn(rows,WIDTH,HEIGHT)["fired"])

    def test_gap_never_counts_as_confirmation(self):
        rows = sequence("release")
        opened = analyze_turn(rows, WIDTH, HEIGHT)["first_candidate"]
        i = next(i for i,r in enumerate(rows) if r["t"] > opened)
        rows[i] = observation(rows[i]["t"], [None, None])
        self.assertFalse(analyze_turn(rows[:i+2], WIDTH, HEIGHT)["fired"])
        result = analyze_turn(rows, WIDTH, HEIGHT)
        self.assertTrue(result["fired"])
        self.assertGreaterEqual(result["fired_at"], rows[i+1]["t"]+.045)
        changed = [dict(r, points=(np.array(r["points"])+[.07,0,0]).tolist())
                   for r in rows[i+1:]]
        self.assertFalse(analyze_turn(rows[:i+1]+changed, WIDTH, HEIGHT)["fired"])
        rows[i+1] = observation(rows[i+1]["t"], [None, None])
        self.assertFalse(analyze_turn(rows, WIDTH, HEIGHT)["fired"])

    def test_multiple_hands_before_opening_require_a_new_charge(self):
        rows = sequence("release")
        i = next(i for i,r in enumerate(rows) if r["t"] > CUE+.10)
        rows[i] = observation(rows[i]["t"], [None, None])
        event = analyze_turn(rows, WIDTH, HEIGHT)
        self.assertFalse(event["fired"])
        self.assertIn("multi",event["reset_reasons"])

    def test_first_confirmation_is_final_in_one_window(self):
        rows = sequence("release")
        result = analyze_turn(rows, WIDTH, HEIGHT)
        first = result["fired_at"]
        again = rows[:45] + [dict(r,t=r["t"]+1.5) for r in rows]
        self.assertEqual(analyze_turn(again,WIDTH,HEIGHT)["fired_at"],first)

    def test_single_open_frame_cannot_trigger(self):
        rows = sequence('hold')
        i = len(rows) - 3
        rows[i] = sequence('release')[i]
        self.assertFalse(analyze_turn(rows, WIDTH, HEIGHT)['fired'])
