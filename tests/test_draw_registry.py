from dataclasses import replace
from fractions import Fraction
import unittest

from blindroll.draw_registry import Chance, design_summary, mask_draws, merge_draws, read_draws
from blindroll.experiments import fixture
from blindroll.traffic_census import read_frame


class TestDrawRegistryTests(unittest.TestCase):
    def setUp(self):
        self.data = read_draws(fixture("blind-draws.json"))
        self.frame = read_frame(fixture("launch-frame.json"))
        self.next_frame = read_frame(fixture("expanded-frame.json"))

    def test_exact_probability_is_archived(self):
        sample = self.data[1]
        self.assertEqual(sample.chance.probability, Fraction(1, 4))
        self.assertEqual(read_draws([sample.document()])[0], sample)

    def test_bad_inclusion_counts_rejected(self):
        for hits, trials in [(False, 4), (0, 5), (5, 4), (1, 0), (1, 10**10)]:
            with self.subTest(hits=hits, trials=trials), self.assertRaises(ValueError):
                Chance(hits, trials)

    def test_reordered_retries_after_frame_expansion(self):
        original, receipt = merge_draws((), self.data, self.frame)
        merged, retry = merge_draws(original, reversed(self.data), self.next_frame)
        self.assertEqual(merged, original)
        self.assertEqual(receipt.inserted, 4)
        self.assertEqual(retry.repeats, 4)
        self.assertEqual(retry.inserted, 0)

    def test_draw_identity_cannot_be_relabelled(self):
        bad = replace(self.data[0], action="inline")
        with self.assertRaisesRegex(ValueError, "different draw design"):
            merge_draws(self.data, [bad], self.frame)

    def test_unseen_draw_from_old_frame_cannot_enter(self):
        with self.assertRaisesRegex(ValueError, "current frame"):
            merge_draws((), self.data, self.next_frame)

    def test_newly_enabled_action_accepts_new_draws(self):
        a = read_draws(fixture("notebook-draws.json"))
        merged, receipt = merge_draws(self.data, a, self.next_frame)
        self.assertEqual(len(merged), 5)
        self.assertEqual(receipt.actions, ("notebook",))

    def test_masked_feed_keeps_token_only(self):
        queue = mask_draws(reversed(self.data), {"i02", "c01"})
        self.assertEqual(queue, [{"token": "c02"}, {"token": "i01"}])

    def test_design_summary_counts_and_tracks_revisions(self):
        later = replace(self.data[1], token="c99", frame_revision=2)
        rows = design_summary([*self.data, later])
        target = next(row for row in rows if (row.action, row.design) == ("completion", "regular"))
        self.assertEqual(target.document(), {"action": "completion", "design": "regular", "draws": 2, "revisions": [1, 2], "min_chance": "1/4", "max_chance": "1/4"})
