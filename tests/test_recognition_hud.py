"""Offline checks for recognition QA logs. No client or camera is required."""
import unittest
from unittest.mock import Mock, patch

from tests.check_focus import verify, verify_signal


def samples(layer):
    return "\n".join(
        f"sample={n} before=100.000 after=100.000 ratio=1.0000 tint=False "
        f"layer={layer} world={3*n} ui={3*n}"
        for n in range(1, 4)
    )


def session():
    return "\n".join([
        "Loaded isolated QA system.",
        *(["tML routed G=True"] * 3),
        samples("Recognition"),
        *(f"stage={stage} tint=False" for stage in (4, 6, 8)),
        *(f" {name} seconds={duration} ui=60 world=60 players=60 npcs=60 projectiles=60"
          for name, duration in (("Normal", 2), ("Focus", 4), ("Restored", 2),
                                 ("Repeated", 4), ("AfterRepeat", 1))),
        "End, samples=3, active=False",
    ])


class RecognitionHudTests(unittest.TestCase):
    def test_no_tint_or_lost_world_ticks_in_both_huds(self):
        for layer in ("Recognition", "Practice"):
            log = samples(layer)
            self.assertEqual(verify_signal(log, layer), [1.] * 3)
            for before, after in (
                ("sample=1", "sample=3"), ("before=100", "before=0"),
                ("after=100", "after=62"), ("ratio=1.0000", "ratio=0.6200"),
                ("tint=False", "tint=True"), ("layer=" + layer, "layer=Other"),
                ("world=9", "world=3"),
            ):
                with self.subTest(layer=layer, field=before), self.assertRaises(ValueError):
                    verify_signal(log.replace(before, after, 1), layer)

    @patch("builtins.print")
    def test_repeated_g_neither_cancels_nor_resets_timeout(self, _print):
        log = Mock()
        log.read_text.return_value = session()
        verify(log)
        for before, after in (
            ("Repeated seconds=4", "Repeated seconds=1"),
            ("Repeated seconds=4", "Repeated seconds=5"),
            ("tML routed G=True", "tML routed G=False"),
            ("stage=8 tint=False", "stage=8 tint=True"),
            ("Focus seconds=4 ui=60 world=60", "Focus seconds=4 ui=60 world=15"),
        ):
            with self.subTest(field=after), self.assertRaises(ValueError):
                log.read_text.return_value = session().replace(before, after, 1)
                verify(log)


if __name__ == "__main__":
    unittest.main()
