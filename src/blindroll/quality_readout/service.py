"""Assemble a diagnostic dashboard for returned blind assessments."""

from collections import defaultdict
from typing import Iterable

from ..blind_ballot import Assessed
from ..traffic_census import TrafficFrame
from .contracts import ActionReadout, QualityReadout, ReturnCount, share


_FIELDS = ("extra", "clean", "pending", "conflicting")
_INDEX = {name: index for index, name in enumerate(_FIELDS)}


def count_returns(assessments: Iterable[Assessed]) -> dict[str, ReturnCount]:
    by_action = defaultdict(lambda: [0] * len(_FIELDS))
    for item in assessments:
        if item.status == "decided":
            label = "extra" if item.extra else "clean"
        else:
            label = item.status
        by_action[item.draw.action][_INDEX[label]] += 1
    return {key: ReturnCount(*values) for key, values in by_action.items()}


def merge_counts(partitions: Iterable[dict[str, ReturnCount]]):
    result = {}
    for part in partitions:
        for action, counts in part.items():
            result[action] = result.get(action, ReturnCount()) + counts
    return result


def render_readout(frame: TrafficFrame, counts: dict[str, ReturnCount]) -> QualityReadout:
    target = []
    outside = []
    inventory = frame.by_action
    zero = ReturnCount()
    for cell in frame.cells:
        reading = ActionReadout(cell.key, cell.label, cell.requests, counts.get(cell.key, zero))
        if cell.requests:
            target.append(reading)
        elif cell.key in counts:
            outside.append(reading)
    for action in sorted(counts.keys() - inventory.keys()):
        outside.append(ActionReadout(action, action, 0, counts[action]))
    total = sum((row.returns for row in target), zero)
    return QualityReadout(
        frame.revision, tuple(target), tuple(sorted(outside, key=lambda row: row.key)), total
    )


def readout(frame: TrafficFrame, assessments: Iterable[Assessed]) -> QualityReadout:
    return render_readout(frame, count_returns(assessments))


def fleet_counts(readings: Iterable[QualityReadout]):
    """Accumulate collection health across independent editor populations."""
    totals = ReturnCount()
    uncovered = 0
    target_requests = 0
    for reading in readings:
        totals += reading.returns
        uncovered += sum(row.target_requests for row in reading.target if not row.covered)
        target_requests += sum(row.target_requests for row in reading.target)
    return {
        "target_requests": target_requests,
        "uncovered_requests": uncovered,
        "uncovered_share": share(uncovered, target_requests),
        "returns": totals.document(),
    }
