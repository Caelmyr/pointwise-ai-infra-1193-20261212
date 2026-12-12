from dataclasses import replace
import unittest

from blindroll.blind_ballot import Mark, assess, read_ballots
from blindroll.draw_registry import read_draws
from blindroll.experiments import fixture
from blindroll.quality_readout import count_returns, fleet_counts, merge_counts, readout, render_readout
from blindroll.traffic_census import read_frame


class TestQualityReadoutTests(unittest.TestCase):
    def setUp(self):
        self.draws = read_draws(fixture("blind-draws.json"))
        self.ballots = read_ballots(fixture("blind-returns.json"))
        self.event = assess(self.draws, self.ballots)
        self.frame = read_frame(fixture("expanded-frame.json"))

    def test_collecting_unweighted_return_dashboard(self):
        reading = readout(self.frame, self.event).document()
        self.assertEqual(reading["returns"]["raw_extra_share"], "1/4")
        self.assertEqual(reading["returns"]["decided"], 4)
        self.assertEqual(reading["missing_actions"], ["notebook"])

    def test_all_undecided_uses_null_shares(self):
        amended = [replace(self.ballots[0], mark=Mark.VOID)]
        reading = readout(self.frame, assess(self.draws, amended)).document()
        self.assertIsNone(reading["returns"]["raw_extra_share"])
        self.assertEqual(reading["returns"]["pending"], 4)
        self.assertEqual(reading["missing_actions"], ["completion", "inline", "notebook"])

    def test_partition_is_invariant_including_singleton_tail(self):
        groups = self.event[:3], self.event[3:], ()
        counts = merge_counts(count_returns(group) for group in reversed(groups))
        self.assertEqual(render_readout(self.frame, counts).document(), readout(self.frame, self.event).document())

    def test_outside_action_is_visible_without_polluting_target(self):
        document = fixture("expanded-frame.json")
        document["actions"] = [row for row in document["actions"] if row["key"] != "completion"]
        reading = readout(read_frame(document), self.event).document()
        self.assertEqual(reading["returns"]["raw_extra_share"], "0")
        self.assertEqual(reading["outside_target"][0]["raw_extra_share"], "1/2")

    def test_configured_zero_traffic_action_has_no_coverage(self):
        document = fixture("expanded-frame.json")
        document["actions"][0]["requests"] = 0
        reading = readout(read_frame(document), self.event).document()
        self.assertFalse(reading["outside_target"][0]["covered"])
        self.assertEqual(reading["outside_target"][0]["decided"], 2)

    def test_fleet_coverage_tracks_target_mass(self):
        readings = [readout(self.frame, self.event), readout(self.frame, ())]
        summary = fleet_counts(readings)
        self.assertEqual(summary["target_requests"], 200)
        self.assertEqual(summary["uncovered_requests"], 120)
        self.assertEqual(summary["uncovered_share"], "3/5")

    def test_masked_returns_do_not_dilute_share(self):
        conflict = replace(self.ballots[1], reviewer="second", mark=Mark.EXTRA)
        reading = readout(self.frame, assess(self.draws, [*self.ballots, conflict])).document()
        self.assertEqual(reading["returns"]["raw_extra_share"], "1/3")
        self.assertEqual(reading["returns"]["conflicting"], 1)
        self.assertEqual(reading["returns"]["draws"], 4)
        self.assertEqual(reading["covered_requests"], 80)
        self.assertEqual(reading["target_requests"], 100)

    def test_known_clean_is_distinct_from_missing(self):
        missing = readout(self.frame, ()).document()
        reading = readout(self.frame, self.event).document()
        self.assertTrue(all(row["raw_extra_share"] is None for row in missing["target"]))
        inline = next(row for row in reading["target"] if row["action"] == "inline")
        self.assertEqual(inline["raw_extra_share"], "0")
        self.assertTrue(inline["covered"])
