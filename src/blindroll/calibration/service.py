"""Weighted calibration from adopted blind evidence for renewal decisions.

Only draws reduced to a decided assessment carry evidence: pending draws and
conflicting reviews stay out of the decided sample. Every figure is keyed by
the stable action key, so actions sharing a display label never exchange
evidence and draws kept from an older frame generation cannot backfill a newly
introduced action.
"""

from collections import defaultdict
from typing import Iterable

from ..blind_ballot import Assessed
from ..traffic_census import TrafficFrame
from .contracts import ActionCorrection, CalibrationReport, CorrectionCount


_STATUS_FIELDS = ("extra", "clean", "pending", "conflicting")


def count_corrections(assessments: Iterable[Assessed]) -> dict[str, CorrectionCount]:
    """Per-action counters that can be merged across shards or re-runs."""
    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"draws": 0, **dict.fromkeys(_STATUS_FIELDS, 0)}
    )
    for item in assessments:
        bucket = buckets[item.draw.action]
        bucket["draws"] += 1
        if item.status == "decided":
            bucket["extra" if item.extra else "clean"] += 1
        else:
            bucket[item.status] += 1
    return {
        action: CorrectionCount(
            values["draws"],
            values["extra"],
            values["clean"],
            values["pending"],
            values["conflicting"],
        )
        for action, values in buckets.items()
    }


def merge_corrections(partitions: Iterable[dict[str, CorrectionCount]]):
    """Associate, commutative merge so upload order and shard tails cannot move results."""
    result: dict[str, CorrectionCount] = {}
    for partition in partitions:
        for action, counts in partition.items():
            result[action] = result.get(action, CorrectionCount()) + counts
    return result


def render_calibration(
    frame: TrafficFrame,
    counts: dict[str, CorrectionCount],
) -> CalibrationReport:
    target: list[ActionCorrection] = []
    outside: list[ActionCorrection] = []
    blank = CorrectionCount()
    for cell in frame.cells:
        reading = ActionCorrection(cell.key, cell.label, cell.requests, counts.get(cell.key, blank), True)
        if cell.requests:
            target.append(reading)
        elif cell.key in counts:
            outside.append(reading)
    for action in sorted(counts.keys() - frame.by_action.keys()):
        outside.append(ActionCorrection(action, action, 0, counts[action], False))
    covered_rows = tuple(row for row in target if row.covered)
    return CalibrationReport(
        frame.revision,
        tuple(target),
        tuple(sorted(outside, key=lambda row: row.key)),
        frame.total_requests,
        sum(row.target_requests for row in covered_rows),
        frame.total_requests - sum(row.target_requests for row in covered_rows),
        sum(row.counts.decided for row in covered_rows),
        sum(row.counts.extra for row in covered_rows),
    )


def calibration(frame: TrafficFrame, assessments: Iterable[Assessed]) -> CalibrationReport:
    return render_calibration(frame, count_corrections(assessments))
