"""Example workflow and bounded diagnostic workloads."""

from itertools import islice
from pathlib import Path
from random import Random
import json
import math
import time
import tracemalloc

from .blind_ballot import Assessed
from .draw_registry import Chance, Draw
from .quality_readout import count_returns, merge_counts, readout, render_readout
from .traffic_census import TrafficCell, TrafficFrame


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def fixture(name, directory=FIXTURES):
    with (directory / name).open(encoding="utf-8") as source:
        return json.load(source)


def demo(desk, directory=FIXTURES):
    initial = desk.load_frame(fixture("launch-frame.json", directory))
    draws = desk.load_draws(fixture("blind-draws.json", directory))
    masked = desk.reviewer_feed()
    ballots = desk.load_ballots(fixture("blind-returns.json", directory))
    dashboard = desk.readout()
    issue = desk.publish(fixture("operator-card.json", directory))
    completion = desk.route({"action": "completion", "event": "id-1"})
    selected = desk.route({"action": "notebook", "event": "id-1"})
    return {
        "frame": initial,
        "draws": draws,
        "review_queue": masked,
        "returns": ballots,
        "readout": dashboard,
        "issuance": issue,
        "requested_actions": [completion, selected],
    }


def sample_workload(size, seed):
    rng = Random(seed)
    cells = tuple(TrafficCell(f"editor{index}", f"Editor {index}", count * 1000)
                  for index, count in enumerate((5, 2, 1, 1, 1)))
    frame = TrafficFrame(1, "Synthetic editor traffic", cells)
    events = []
    for index in range(size):
        cell = cells[rng.randrange(len(cells))]
        draw = Draw(f"t{index}", cell.key, "monitor", Chance(1, rng.randint(1, 5)), 1)
        outcome = rng.randrange(10)
        if outcome < 8:
            events.append(Assessed(draw, "decided", outcome == 0, 1))
        else:
            events.append(Assessed(draw, "pending", None, 0))
    return frame, events


def benchmark(size=2000, repeats=9):
    if not 1 <= size <= 100000 or not 1 <= repeats <= 100:
        raise ValueError("bench size must be 1–100000 and repeats must be 1–100")
    frame, events = sample_workload(size, 9)
    intervals = []
    tracemalloc.start()
    try:
        for _ in range(repeats):
            started = time.perf_counter()
            summary = readout(frame, events)
            intervals.append(time.perf_counter() - started)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    elapsed = sum(intervals)
    return {
        "samples": size,
        "repeats": repeats,
        "events_per_second": round(size * repeats / elapsed, 2),
        "p95_ms": round(sorted(intervals)[math.ceil(0.95 * repeats) - 1] * 1000, 3),
        "traced_peak_bytes": peak,
        "counted_draws": summary.returns.draws,
    }


def fuzz(seed=34, cases=30):
    if not 1 <= cases <= 2000:
        raise ValueError("fuzz cases must be 1–2000")
    rng = Random(seed)
    for case in range(cases):
        frame, events = sample_workload(rng.randrange(90), rng.randrange(2**48))
        expected = readout(frame, events).document()
        rng.shuffle(events)
        remaining = iter(events)
        summaries = []
        seen = 0
        while seen < len(events):
            segment = tuple(islice(remaining, rng.randrange(1, 20)))
            summaries.append(count_returns(segment))
            seen += len(segment)
        candidate = render_readout(frame, merge_counts(summaries)).document()
        if candidate != expected:
            raise RuntimeError(f"partition inconsistency on seed {seed}, case {case}")
    return {"seed": seed, "partition_cases": cases}
