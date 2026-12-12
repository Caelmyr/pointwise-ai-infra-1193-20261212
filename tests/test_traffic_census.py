from copy import deepcopy
import unittest

from blindroll.experiments import fixture
from blindroll.traffic_census import compare_frames, fingerprint, read_frame, select_revision


class TestTrafficCensusTests(unittest.TestCase):
    def setUp(self):
        self.launch_doc = fixture("launch-frame.json")
        self.expanded_doc = fixture("expanded-frame.json")

    def test_row_order_has_no_effect_on_digest(self):
        a = read_frame(self.launch_doc)
        self.launch_doc["actions"].reverse()
        b = read_frame(self.launch_doc)
        self.assertEqual(a, b)
        self.assertEqual(fingerprint(a), fingerprint(b))

    def test_equal_label_never_merges_stable_keys(self):
        frame = read_frame(self.expanded_doc)
        self.assertEqual(frame.by_action["completion"].label, frame.by_action["notebook"].label)
        self.assertEqual(len(frame.by_action), 3)
        self.assertEqual(frame.total_requests, 100)

    def test_positive_target_change_is_reported(self):
        previous = read_frame(self.launch_doc)
        self.expanded_doc["actions"][1]["requests"] = 0
        changes = compare_frames(previous, read_frame(self.expanded_doc))
        self.assertEqual(changes.added, ("notebook",))
        self.assertEqual(changes.retired, ("inline",))
        self.assertEqual(changes.activated, ("notebook",))
        self.assertEqual(changes.changed_counts, ("inline",))
        self.assertEqual(changes.moved_requests, 0)

    def test_superseded_revisions_cannot_resume(self):
        with self.assertRaisesRegex(ValueError, "must increase"):
            select_revision(self.launch_doc, self.expanded_doc)

    def test_exact_retry_does_not_replace_frame(self):
        unchanged = deepcopy(self.launch_doc)
        unchanged["actions"].reverse()
        _, changes, updated = select_revision(unchanged, self.launch_doc)
        self.assertFalse(updated)
        self.assertEqual(changes.moved_requests, 0)

    def test_duplicate_keys_and_boolean_counts_rejected(self):
        self.launch_doc["actions"].append(self.launch_doc["actions"][1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_frame(self.launch_doc)
        self.launch_doc["actions"].pop()
        self.launch_doc["actions"][0]["requests"] = False
        with self.assertRaisesRegex(ValueError, "requests"):
            read_frame(self.launch_doc)

    def test_empty_frame_has_empty_target(self):
        self.launch_doc["actions"].clear()
        frame = read_frame(self.launch_doc)
        self.assertEqual(frame.target, ())
        self.assertEqual(frame.total_requests, 0)

    def test_composition_uses_current_traffic_counts(self):
        from blindroll.traffic_census import frame_receipt
        frame = read_frame(self.expanded_doc)
        receipt = frame_receipt(frame, compare_frames(None, frame), True)
        self.assertEqual(
            receipt["composition"],
            [
                {"action": "completion", "requests": 60, "request_share": "3/5"},
                {"action": "inline", "requests": 20, "request_share": "1/5"},
                {"action": "notebook", "requests": 20, "request_share": "1/5"},
            ],
        )
