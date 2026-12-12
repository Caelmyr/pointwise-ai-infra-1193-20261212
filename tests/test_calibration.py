from dataclasses import replace
from itertools import islice
from random import Random
import unittest

from blindroll.blind_ballot import Mark, assess, read_ballots
from blindroll.calibration import calibration, count_corrections, merge_corrections, render_calibration
from blindroll.draw_registry import read_draws
from blindroll.experiments import fixture
from blindroll.traffic_census import read_frame


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.frame_v1 = read_frame(fixture("launch-frame.json"))
        self.frame_v2 = read_frame(fixture("expanded-frame.json"))
        self.draws = read_draws(fixture("renewal-draws.json"))
        self.ballots = read_ballots(fixture("renewal-returns.json"))
        self.assessments = assess(self.draws, self.ballots)

    def test_renewal_figures_match_the_brief_on_the_expanded_target(self):
        report = calibration(self.frame_v2, self.assessments).document()
        self.assertEqual(report["status"], "available")
        self.assertEqual(report["frame_revision"], 2)
        self.assertEqual(report["target_requests"], 100)
        self.assertEqual(report["covered_requests"], 80)
        self.assertEqual(report["uncovered_requests"], 20)
        self.assertEqual(report["covered_share"], "4/5")
        self.assertEqual(report["uncovered_share"], "1/5")
        self.assertEqual(report["decided_samples"], 20)
        self.assertEqual(report["extra_samples"], 2)
        self.assertEqual(report["weighted_correction_share"], "3/20")
        self.assertEqual(report["covered_impact_share"], "3/25")
        self.assertEqual(report["conservative_interval"], {"lower": "3/25", "upper": "8/25"})

    def test_per_action_correction_uses_decided_samples_only(self):
        report = calibration(self.frame_v2, self.assessments).document()
        rows = {row["action"]: row for row in report["actions"]}
        self.assertEqual(rows["completion"]["correction_share"], "1/5")
        self.assertEqual(rows["completion"]["decided"], 10)
        self.assertEqual(rows["inline"]["correction_share"], "0")
        self.assertTrue(rows["completion"]["covered"] and rows["inline"]["covered"])
        notebook = rows["notebook"]
        self.assertFalse(notebook["covered"])
        self.assertEqual(notebook["decided"], 0)
        self.assertIsNone(notebook["correction_share"])

    def test_new_action_is_never_backfilled_from_old_generation_evidence(self):
        report = calibration(self.frame_v2, self.assessments).document()
        notebook = next(row for row in report["actions"] if row["action"] == "notebook")
        self.assertEqual(notebook["draws"], 0)
        self.assertFalse(notebook["covered"])
        self.assertEqual(report["uncovered_requests"], 20)
        # The shared display label must not merge notebook evidence into completion.
        completion = next(row for row in report["actions"] if row["action"] == "completion")
        self.assertEqual(completion["label"], notebook["label"])
        self.assertEqual(completion["draws"], 10)

    def test_report_without_decided_samples_is_explicitly_unavailable(self):
        report = calibration(self.frame_v2, ()).document()
        self.assertEqual(report["status"], "unavailable")
        self.assertIsNone(report["weighted_correction_share"])
        self.assertIsNone(report["raw_correction_share"])
        self.assertIsNone(report["covered_impact_share"])
        self.assertIsNone(report["conservative_interval"])
        self.assertEqual(report["decided_samples"], 0)
        self.assertEqual(report["uncovered_requests"], 100)
        self.assertIsNone(report["covered_share"])
        self.assertEqual(report["uncovered_share"], "1")

    def test_pending_and_conflicting_draws_are_not_decided_evidence(self):
        conflict = replace(self.ballots[0], reviewer="second", mark=Mark.CLEAN)
        amended = [*self.ballots, conflict]
        pending_only = replace(self.ballots[2], sequence=9, mark=Mark.VOID)
        amended.append(pending_only)
        report = calibration(self.frame_v2, assess(self.draws, amended)).document()
        rows = {row["action"]: row for row in report["actions"]}
        # rc01 is now conflicting and rc03 voided to pending; neither enters the ratio.
        self.assertEqual(rows["completion"]["conflicting"], 1)
        self.assertEqual(rows["completion"]["pending"], 1)
        self.assertEqual(rows["completion"]["decided"], 8)
        self.assertEqual(rows["completion"]["extra"], 1)
        self.assertEqual(rows["completion"]["correction_share"], "1/8")

    def test_repeated_ballot_upload_does_not_dilute_the_ratio(self):
        once = calibration(self.frame_v2, self.assessments).document()
        repeated = calibration(
            self.frame_v2,
            assess(self.draws, [*self.ballots, *self.ballots, *self.ballots]),
        ).document()
        self.assertEqual(repeated["weighted_correction_share"], once["weighted_correction_share"])
        self.assertEqual(repeated["decided_samples"], once["decided_samples"])
        self.assertEqual(repeated["extra_samples"], once["extra_samples"])

    def test_sharding_order_and_empty_tail_leave_the_report_unchanged(self):
        rng = Random(7)
        expected = calibration(self.frame_v2, self.assessments).document()
        for _ in range(5):
            shuffled = list(self.assessments)
            rng.shuffle(shuffled)
            partitions = []
            remaining = iter(shuffled)
            while part := tuple(islice(remaining, rng.randrange(1, 6))):
                partitions.append(count_corrections(part))
            partitions.append(count_corrections(()))
            candidate = render_calibration(
                self.frame_v2, merge_corrections(reversed(partitions))
            ).document()
            self.assertEqual(candidate, expected)

    def test_same_label_actions_stay_separate_in_counters(self):
        counts = count_corrections(self.assessments)
        self.assertNotIn("notebook", counts)
        self.assertEqual(counts["completion"].decided, 10)
        self.assertEqual(counts["inline"].decided, 10)
        merged = merge_corrections([counts, count_corrections(self.assessments), count_corrections(())])
        self.assertEqual(merged["completion"].decided, 20)

    def test_retired_action_evidence_survives_outside_the_target(self):
        document = fixture("expanded-frame.json")
        document["actions"] = [row for row in document["actions"] if row["key"] != "inline"]
        frame = read_frame(document)
        report = calibration(frame, self.assessments).document()
        self.assertEqual([row["action"] for row in report["actions"]], ["completion", "notebook"])
        outside = {row["action"]: row for row in report["outside_target"]}
        self.assertEqual(outside["inline"]["decided"], 10)
        self.assertFalse(outside["inline"]["covered"])
        self.assertEqual(report["target_requests"], 80)
        self.assertEqual(report["covered_requests"], 60)
        self.assertEqual(report["uncovered_requests"], 20)

    def test_zero_traffic_target_has_null_shares(self):
        document = fixture("expanded-frame.json")
        for row in document["actions"]:
            row["requests"] = 0
        report = calibration(read_frame(document), self.assessments).document()
        self.assertEqual(report["status"], "unavailable")
        self.assertIsNone(report["weighted_correction_share"])
        self.assertIsNone(report["conservative_interval"])

    def test_full_coverage_collapses_the_conservative_interval(self):
        report = calibration(self.frame_v1, self.assessments).document()
        self.assertEqual(report["covered_requests"], 80)
        self.assertEqual(report["uncovered_requests"], 0)
        self.assertEqual(report["weighted_correction_share"], "3/20")
        self.assertEqual(report["covered_impact_share"], "3/20")
        self.assertEqual(report["conservative_interval"], {"lower": "3/20", "upper": "3/20"})


if __name__ == "__main__":
    unittest.main()
