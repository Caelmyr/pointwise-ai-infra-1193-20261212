from dataclasses import replace
import unittest

from blindroll.blind_ballot import Ballot, Mark, assess, latest_marks, merge_ballots, read_ballots
from blindroll.draw_registry import read_draws
from blindroll.experiments import fixture


class TestBlindBallotTests(unittest.TestCase):
    def setUp(self):
        self.draws = read_draws(fixture("blind-draws.json"))
        self.ballots = read_ballots(fixture("blind-returns.json"))

    def test_repeated_agreement_counts_sample_once(self):
        independent = Ballot("c01", "red", 1, Mark.EXTRA)
        row = assess(self.draws, [*self.ballots, independent])[0]
        self.assertEqual(row.status, "decided")
        self.assertTrue(row.extra)
        self.assertEqual(row.reviewers, 2)

    def test_conflicting_ballots_have_no_binary_outcome(self):
        independent = Ballot("c01", "red", 1, Mark.CLEAN)
        row = assess(self.draws, [*self.ballots, independent])[0]
        self.assertEqual(row.status, "conflicting")
        self.assertIsNone(row.extra)

    def test_void_ignores_previous_mark_in_any_order(self):
        latest = replace(self.ballots[0], sequence=7, mark=Mark.VOID)
        before = (self.ballots[0], latest)
        after = latest, self.ballots[0]
        self.assertEqual(latest_marks(before), latest_marks(after))
        self.assertEqual(assess(self.draws, before)[0].status, "pending")

    def test_conflicting_same_sequence_is_rejected(self):
        duplicate = replace(self.ballots[0], mark=Mark.CLEAN)
        with self.assertRaisesRegex(ValueError, "conflicting amendments"):
            merge_ballots(self.ballots, [duplicate], self.draws)

    def test_unknown_draw_is_rejected(self):
        wrong = replace(self.ballots[0], token="others")
        with self.assertRaisesRegex(ValueError, "no draw"):
            merge_ballots(self.ballots, [wrong], self.draws)

    def test_idempotent_receipts_show_pending(self):
        merged, receipt = merge_ballots(self.ballots[:1], self.ballots[:1], self.draws)
        self.assertEqual(merged, self.ballots[:1])
        self.assertEqual(receipt.repeats, 1)
        self.assertEqual(receipt.pending, 3)
        self.assertEqual(receipt.decided, 1)
