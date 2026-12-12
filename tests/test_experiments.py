import random
import unittest

from blindroll.experiments import benchmark, fuzz, sample_workload


class TestExperimentTests(unittest.TestCase):
    def test_seed_is_local_and_repeatable(self):
        before = random.getstate()
        frame, workload = sample_workload(50, 987)
        self.assertEqual(random.getstate(), before)
        repeated = sample_workload(50, 987)
        self.assertEqual(repeated, (frame, workload))
        self.assertNotEqual(repeated, sample_workload(50, 123))
        self.assertEqual(len(workload), 50)

    def test_bench_reports_actual_workload_and_measurement(self):
        measurement = benchmark(size=25, repeats=3)
        self.assertEqual(measurement["samples"], 25)
        self.assertEqual(measurement["counted_draws"], 25)
        self.assertEqual(measurement["repeats"], 3)
        self.assertGreater(measurement["events_per_second"], 0)
        self.assertGreater(measurement["traced_peak_bytes"], 0)
        self.assertGreaterEqual(measurement["p95_ms"], 0)

    def test_fuzz_can_check_small_slices(self):
        outcome = fuzz(seed=27, cases=6)
        self.assertEqual(outcome, {"seed": 27, "partition_cases": 6})

    def test_experiments_reject_out_of_budget_requests(self):
        with self.assertRaisesRegex(ValueError, "bench size"):
            benchmark(size=0)
        with self.assertRaisesRegex(ValueError, "fuzz cases"):
            fuzz(cases=3000)
