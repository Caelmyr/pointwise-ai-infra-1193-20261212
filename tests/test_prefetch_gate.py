from itertools import islice
import unittest

from blindroll.experiments import fixture
from blindroll.prefetch_gate import CardGate, GateRequest, canary_bucket, preview_requests, summarize
from blindroll.release_cards import issue_card, read_order
from blindroll.traffic_census import read_frame


class TestPrefetchGateTests(unittest.TestCase):
    def setUp(self):
        self.frame = read_frame(fixture("launch-frame.json"))

    def gate(self, exposure):
        doc = fixture("operator-card.json")
        doc["exposure"] = exposure
        if exposure == "hold":
            doc["actions"] = []
        card = issue_card(read_order(doc), self.frame, 5, {}, None).card
        return CardGate(self.frame, card)

    def test_no_card_disables_prefetch(self):
        decision = CardGate(self.frame, None).decision(GateRequest("completion", "id-1"))
        self.assertFalse(decision.enabled)
        self.assertEqual(decision.reason, "no_card")

    def test_full_card_enables_current_initial_actions(self):
        result = self.gate("full").decision(GateRequest("completion", "id-1"))
        self.assertTrue(result.enabled)
        self.assertEqual(result.card_id, "launch")
        self.assertEqual(result.card_frame_revision, 1)

    def test_unknown_action_is_never_routed(self):
        result = self.gate("full").decision(GateRequest("notebook", "id-1"))
        self.assertFalse(result.enabled)
        self.assertEqual(result.reason, "inactive_action")

    def test_canary_is_stable_across_call_order(self):
        gate = self.gate("canary")
        keys = ("id-1", "id-2", "id-11")
        requests = [GateRequest("completion", key) for key in keys]
        direct = [gate.decision(item) for item in requests]
        reordered = list(gate.decisions(reversed(requests)))
        self.assertEqual(direct, reordered[::-1])
        self.assertEqual([decision.bucket for decision in direct], [0, 6, 0])
        self.assertEqual([decision.enabled for decision in direct], [True, False, True])
        self.assertEqual(canary_bucket("id-11"), 0)

    def test_operator_hold_overrides_known_scope(self):
        result = self.gate("hold").decision(GateRequest("inline", "id-2"))
        self.assertFalse(result.enabled)
        self.assertEqual(result.reason, "operator_hold")

    def test_preview_tally_counts_only_enabled_by_action(self):
        gate = self.gate("canary")
        keys = list(islice(preview_requests(self.frame, "id", 3), 4))
        tally = summarize(gate.decisions(keys)).document()
        self.assertEqual(tally["total"], 4)
        self.assertEqual(tally["enabled"], 1)
        self.assertEqual(tally["by_action"], {"completion": 1})
        self.assertEqual(tally["reasons"], {"canary_partition": 3, "canary_selected": 1})
