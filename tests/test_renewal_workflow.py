"""End-to-end renewal: calibration evidence, scoped card and restart-safe routing."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from blindroll.application import ReleaseDesk
from blindroll.experiments import fixture
from blindroll.http_api import dispatch
from blindroll.run_ledger import Ledger


class RenewalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.archive = TemporaryDirectory()
        self.addCleanup(self.archive.cleanup)
        self.path = Path(self.archive.name) / "renewal.sqlite3"

    def _seed_initial_run(self, desk):
        desk.load_frame(fixture("launch-frame.json"))
        desk.load_draws(fixture("renewal-draws.json"))
        desk.load_ballots(fixture("renewal-returns.json"))
        launch = desk.publish(fixture("operator-card.json"))
        return launch["card"]

    def test_calibration_and_scoped_renewal_hold_the_new_action(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            launch_card = self._seed_initial_run(desk)
            desk.load_frame(fixture("expanded-frame.json"))
            report = desk.calibration()
            # Report side: notebook positive traffic is an uncovered mass.
            self.assertEqual(report["weighted_correction_share"], "3/20")
            self.assertEqual(report["covered_impact_share"], "3/25")
            self.assertEqual(report["conservative_interval"], {"lower": "3/25", "upper": "8/25"})
            self.assertEqual(report["uncovered_requests"], 20)
            self.assertEqual(report["actions"][2]["action"], "notebook")
            self.assertFalse(report["actions"][2]["covered"])
            # Boundary: the legacy full card must not silently open notebook.
            legacy = desk.route({"action": "notebook", "event": "id-1"})
            self.assertEqual(legacy["card_id"], "launch")
            self.assertFalse(legacy["enabled"])
            self.assertEqual(legacy["reason"], "outside_card_scope")
            renewal = desk.publish(fixture("renewal-scoped-card.json"))
            self.assertTrue(renewal["activated"])
            routes = {
                action: desk.route({"action": action, "event": "id-1"})
                for action in ("completion", "inline", "notebook")
            }
        self.assertTrue(routes["completion"]["enabled"])
        self.assertTrue(routes["inline"]["enabled"])
        self.assertEqual(routes["completion"]["exposure"], "full")
        notebook = routes["notebook"]
        self.assertFalse(notebook["enabled"])
        self.assertEqual(notebook["exposure"], "hold")
        self.assertEqual(notebook["reason"], "outside_card_scope")
        self.assertEqual(notebook["card_id"], "renewal-scoped-full")
        self.assertEqual(notebook["frame_revision"], 2)
        # The historical card is returned byte-for-byte, with no frame 2 scope write-back.
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            self.assertEqual(desk.card("launch")["card"], launch_card)
            self.assertEqual(desk.card("launch")["card"]["frame_revision"], 1)
            self.assertEqual(desk.card("launch")["card"]["actions"], ["completion", "inline"])
            self.assertEqual(desk.active_card()["card"]["card_id"], "renewal-scoped-full")
            reopened = {
                action: desk.route({"action": action, "event": "id-1"})
                for action in ("completion", "inline", "notebook")
            }
        self.assertEqual(reopened, routes)

    def test_http_calibration_and_route_share_the_same_archive(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            self._seed_initial_run(desk)
            desk.load_frame(fixture("expanded-frame.json"))
            desk.publish(fixture("renewal-scoped-card.json"))
        status, report = dispatch(self.path, "GET", "/v1/calibration")
        self.assertEqual(status, 200)
        self.assertEqual(report["conservative_interval"], {"lower": "3/25", "upper": "8/25"})
        self.assertIn("/v1/calibration", dispatch(self.path, "GET", "/routes")[1]["GET"])
        status, notebook = dispatch(self.path, "POST", "/v1/route", {"action": "notebook", "event": "id-4"})
        self.assertEqual(status, 200)
        self.assertFalse(notebook["enabled"])
        self.assertEqual(notebook["reason"], "outside_card_scope")
        status, completion = dispatch(self.path, "POST", "/v1/route", {"action": "completion", "event": "id-4"})
        self.assertTrue(completion["enabled"])
        self.assertEqual(completion["exposure"], "full")

    def test_no_evidence_archive_reports_unavailable_rather_than_zero(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            desk.load_frame(fixture("expanded-frame.json"))
            report = desk.calibration()
        self.assertEqual(report["status"], "unavailable")
        self.assertIsNone(report["weighted_correction_share"])
        self.assertIsNone(report["conservative_interval"])
        self.assertEqual(report["target_requests"], 100)

    def test_idempotent_ballot_resend_keeps_the_calibration_ratio(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            desk.load_frame(fixture("launch-frame.json"))
            desk.load_draws(fixture("renewal-draws.json"))
            desk.load_ballots(fixture("renewal-returns.json"))
            before = desk.calibration()
            desk.load_ballots(fixture("renewal-returns.json"))
            after = desk.calibration()
        self.assertEqual(after["weighted_correction_share"], before["weighted_correction_share"])
        self.assertEqual(after["decided_samples"], 20)
        self.assertEqual(after["extra_samples"], 2)

    def test_route_preview_enforces_the_frozen_scope(self):
        with Ledger(self.path) as ledger:
            desk = ReleaseDesk(ledger)
            self._seed_initial_run(desk)
            desk.load_frame(fixture("expanded-frame.json"))
            desk.publish(fixture("renewal-scoped-card.json"))
            preview = desk.route_preview(fixture("route-preview.json"))
        reasons = {(row["action"], row["event"]): (row["enabled"], row["reason"]) for row in preview["rows"]}
        self.assertTrue(reasons[("completion", "id-1")][0])
        self.assertTrue(reasons[("completion", "id-2")][0])
        self.assertEqual(reasons[("notebook", "id-1")], (False, "outside_card_scope"))
        self.assertEqual(reasons[("notebook", "id-2")], (False, "outside_card_scope"))
        self.assertEqual(preview["tally"]["enabled"], 2)


if __name__ == "__main__":
    unittest.main()
