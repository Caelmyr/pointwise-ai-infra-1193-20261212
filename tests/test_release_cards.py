import unittest

from blindroll.experiments import fixture
from blindroll.release_cards import issue_card, lookup_card, read_card, read_order
from blindroll.traffic_census import fingerprint, read_frame


class TestReleaseCardTests(unittest.TestCase):
    def setUp(self):
        self.frame = read_frame(fixture("launch-frame.json"))
        self.order_doc = fixture("operator-card.json")
        self.order = read_order(self.order_doc)

    def test_card_binds_current_frame_stamp(self):
        receipt = issue_card(self.order, self.frame, 5, {}, None)
        self.assertEqual(receipt.card.frame_digest, fingerprint(self.frame))
        self.assertEqual(receipt.card.issued_generation, 5)
        self.assertTrue(receipt.activated)
        self.assertEqual(read_card(receipt.card.document()), receipt.card)

    def test_replayed_card_keeps_original_stamp_and_does_not_reactivate(self):
        initial = issue_card(self.order, self.frame, 5, {}, None)
        history = {self.order.card_id: initial.card.document()}
        revised = read_frame(fixture("expanded-frame.json"))
        again = issue_card(self.order, revised, 7, history, "second")
        self.assertEqual(again.card, initial.card)
        self.assertEqual(again.active_card_id, "second")
        self.assertFalse(again.activated)

    def test_card_identifier_cannot_be_reused(self):
        initial = issue_card(self.order, self.frame, 5, {}, None)
        self.order_doc["note"] = "Different authorization"
        with self.assertRaisesRegex(ValueError, "already signed"):
            issue_card(read_order(self.order_doc), self.frame, 7, {"launch": initial.card.document()}, "launch")

    def test_active_order_cannot_name_an_inactive_action(self):
        self.order_doc["actions"] = ["notebook"]
        with self.assertRaisesRegex(ValueError, "outside the target"):
            issue_card(read_order(self.order_doc), self.frame, 5, {}, None)

    def test_hold_recognizes_empty_scope(self):
        self.order_doc.update(exposure="hold", actions=[])
        result = issue_card(read_order(self.order_doc), self.frame, 6, {}, None)
        self.assertEqual(result.card.order.actions, ())
        self.assertEqual(result.card.document()["exposure"], "hold")

    def test_lookup_missing_valid_id(self):
        self.assertIsNone(lookup_card("upcoming.release-2", {}))
        with self.assertRaisesRegex(ValueError, "invalid release card id"):
            lookup_card("", {})
