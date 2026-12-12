from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from blindroll.application import ReleaseDesk
from blindroll.experiments import demo, fixture
from blindroll.http_api import dispatch
from blindroll.run_ledger import Ledger


class TestWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.archive = TemporaryDirectory()
        self.addCleanup(self.archive.cleanup)
        self.path = Path(self.archive.name) / "desk.sqlite3"

    def test_new_desk_runs_complete_normal_operator_chain(self):
        with Ledger(self.path) as ledger:
            reports = demo(ReleaseDesk(ledger))
        self.assertEqual(reports["returns"]["decided"], 4)
        self.assertTrue(reports["requested_actions"][0]["enabled"])
        self.assertFalse(reports["requested_actions"][1]["enabled"])
        self.assertEqual(reports["issuance"]["active_card_id"], "launch")

    def test_invalid_batch_rolls_back_even_after_first_candidate(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            desk.load_frame(fixture("launch-frame.json"))
            batch = fixture("blind-draws.json")
            batch[1]["frame_revision"] = 2
            with self.assertRaisesRegex(ValueError, "current frame"):
                desk.load_draws(batch)
            self.assertEqual(desk.reviewer_feed()["queue"], [])
            self.assertEqual(len(desk.history()["events"]), 1)

    def test_http_discovers_routes_and_returns_bad_frame_error(self):
        status, listing = dispatch(self.path, "GET", "/routes")
        self.assertEqual(status, 200)
        self.assertIn("/v1/route", listing["POST"])
        self.assertEqual(dispatch(self.path, "GET", "/healthz"), (200, {"status": "ok"}))
        status, detail = dispatch(self.path, "POST", "/v1/frames", None)
        self.assertEqual(status, 400)
        self.assertIn("expected revision", detail["error"])

    def test_http_and_operator_cli_share_reopened_data(self):
        with Ledger(self.path) as ledger:
            demo(ReleaseDesk(ledger))
        status, answer = dispatch(self.path, "POST", "/v1/route", {"action": "completion", "event": "id-2"})
        self.assertEqual(status, 200)
        self.assertTrue(answer["enabled"])
        self.assertEqual(dispatch(self.path, "GET", "/v1/active-card")[1]["card"]["card_id"], "launch")

    def test_conflicting_card_retry_does_not_advance_ledger(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            demo(desk)
            doc = fixture("operator-card.json")
            receipt = desk.publish(doc)
            self.assertFalse(receipt["activated"])
            doc["note"] = "Changed"
            with self.assertRaisesRegex(ValueError, "already signed"):
                desk.publish(doc)
            self.assertEqual(len(desk.history()["events"]), 4)

    def test_reviewer_feed_hides_design_and_target_traffic(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            desk.load_frame(fixture("launch-frame.json"))
            desk.load_draws(fixture("blind-draws.json"))
            queue = desk.reviewer_feed()["queue"]
        self.assertEqual(len(queue), 4)
        self.assertTrue(all(set(row) == {"token"} for row in queue))

    def test_same_label_actions_acquire_blind_evidence_independently(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            demo(desk)
            desk.load_frame(fixture("expanded-frame.json"))
            self.assertEqual(desk.readout()["missing_actions"], ["notebook"])
            desk.load_draws(fixture("notebook-draws.json"))
            self.assertEqual(desk.readout()["missing_actions"], ["notebook"])
            desk.load_ballots(fixture("notebook-returns.json"))
            dashboard = desk.readout()
        self.assertEqual(dashboard["missing_actions"], [])
        self.assertEqual(dashboard["covered_requests"], 100)
        self.assertEqual(dashboard["target"][2]["raw_extra_share"], "0")

    def test_route_preview_is_a_snapshot_of_multiple_lookups(self):
        requests = [
            {"action": "completion", "event": "id-2"},
            {"action": "inline", "event": "id-3"},
        ]
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            demo(desk)
            reference = [desk.route(row) for row in requests]
        status, result = dispatch(self.path, "POST", "/v1/route-preview", requests)
        self.assertEqual(status, 200)
        self.assertEqual(result["rows"], reference)
        self.assertEqual(result["tally"]["enabled"], 2)
        status, detail = dispatch(self.path, "POST", "/v1/route-preview", requests + requests)
        self.assertEqual(status, 400)
        self.assertIn("duplicate", detail["error"])

    def test_switching_active_card_does_not_rewrite_old_card(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            original = demo(desk)["issuance"]["card"]
            next_doc = fixture("operator-card.json")
            next_doc.update(card_id="cancel", exposure="hold", actions=[])
            desk.publish(next_doc)
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            self.assertEqual(desk.card("launch")["card"], original)
            self.assertEqual(desk.active_card()["card"]["card_id"], "cancel")
            self.assertEqual(desk.card("not-created"), {"card": None})
            archive = desk.cards()["cards"]
            self.assertEqual([item["card_id"] for item in archive], ["cancel", "launch"])
            self.assertEqual([item["active"] for item in archive], [True, False])

    def test_second_client_sees_reviewer_amendment_after_reopen(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            demo(desk)
            desk.load_ballots([
                {"token": "c01", "reviewer": "green", "sequence": 2, "mark": "void"},
                {"token": "c02", "reviewer": "green", "sequence": 3, "mark": "void"},
            ])
        status, answer = dispatch(self.path, "GET", "/v1/readout")
        self.assertEqual(status, 200)
        self.assertEqual(answer["missing_actions"], ["completion"])
        self.assertEqual(answer["covered_requests"], 20)
        self.assertEqual(answer["returns"]["pending"], 2)
