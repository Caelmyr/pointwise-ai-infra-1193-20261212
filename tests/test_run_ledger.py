from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from blindroll.run_ledger import Change, Ledger, LedgerError


class TestRunLedgerTests(unittest.TestCase):
    def test_no_change_does_not_advance_history(self):
        with Ledger(":memory:") as database:
            database.write("read-receipt", lambda state: Change(state, {"generation": state.generation}))
            self.assertEqual(database.read().generation, 0)
            self.assertEqual(database.history(), ())

    def test_inactive_snapshots_are_readable(self):
        with Ledger(":memory:") as database:
            for marker in ("a", "b"):
                database.write("frame", lambda state: Change(state.change(frame={"marker": marker}), {}))
            self.assertEqual(database.read(1).frame, {"marker": "a"})
            self.assertEqual(database.read().frame, {"marker": "b"})
            self.assertEqual([row.generation for row in database.history(1)], [2])

    def test_failed_mutation_never_leaves_partial_state(self):
        with Ledger(":memory:") as database:
            def fail(state):
                raise ValueError("interrupted")
            with self.assertRaisesRegex(ValueError, "interrupted"):
                database.write("discarded", fail)
            self.assertEqual(database.read().generation, 0)
            self.assertEqual(database.history(), ())

    def test_bad_checksum_is_rejected(self):
        with Ledger(":memory:") as database:
            database.database.execute("UPDATE run_state SET payload = '{}' WHERE generation = 0")
            with self.assertRaisesRegex(LedgerError, "checksum mismatch"):
                database.read()

    def test_cold_open_reads_same_active_card_and_pointer(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "release.sqlite3"
            with Ledger(path) as database:
                database.write("card", lambda basis: Change(
                    basis.change(cards={"c1": {"marker": 17}}, active_card_id="c1"),
                    {"receipt": "c1"},
                ))
            with Ledger(path) as reopened:
                result = reopened.read()
                self.assertEqual(result.active_card_id, "c1")
                self.assertEqual(result.cards["c1"]["marker"], 17)
                self.assertEqual(result.generation, 1)

    def test_concurrent_transactions_serialize_read_modify_write(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "release.sqlite3"
            with Ledger(path):
                pass

            def increment():
                with Ledger(path) as database:
                    return database.write("increment", lambda state: Change(
                        state.change(frame={"count": (state.frame or {}).get("count", 0) + 1}),
                        {"basis": state.generation},
                    ))

            with ThreadPoolExecutor(max_workers=4) as workers:
                bases = list(workers.map(lambda _: increment(), range(12)))
            with Ledger(path) as database:
                self.assertEqual(database.read().frame["count"], 12)
                self.assertEqual(database.read().generation, 12)
            self.assertEqual(sorted(response["basis"] for response in bases), list(range(12)))

    def test_foreign_active_card_pointer_is_not_loaded(self):
        with Ledger(":memory:") as database:
            database.write("invalid-pointer", lambda before: Change(before.change(active_card_id="missing"), {}))
            with self.assertRaisesRegex(LedgerError, "missing active card"):
                database.read()
