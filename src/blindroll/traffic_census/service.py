"""Normalize traffic snapshots and describe changes by action identity."""

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json

from .contracts import TrafficCell, TrafficFrame


def read_frame(payload) -> TrafficFrame:
    if not isinstance(payload, dict) or set(payload) != {"revision", "title", "actions"}:
        raise ValueError("expected revision, title and actions")
    if not isinstance(payload["actions"], list):
        raise ValueError("actions must be a list")
    cells = []
    for row in payload["actions"]:
        if not isinstance(row, dict) or set(row) != {"key", "label", "requests"}:
            raise ValueError("expected key, label and requests for each action")
        cells.append(TrafficCell(row["key"], row["label"], row["requests"]))
    return TrafficFrame(payload["revision"], payload["title"], tuple(sorted(cells, key=lambda cell: cell.key)))


def fingerprint(frame: TrafficFrame) -> str:
    payload = json.dumps(frame.document(), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class TrafficChange:
    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed_counts: tuple[str, ...]
    changed_labels: tuple[str, ...]
    activated: tuple[str, ...]
    retired: tuple[str, ...]
    moved_requests: int

    def document(self):
        return {
            "added": list(self.added),
            "removed": list(self.removed),
            "changed_counts": list(self.changed_counts),
            "changed_labels": list(self.changed_labels),
            "activated": list(self.activated),
            "retired": list(self.retired),
            "moved_requests": self.moved_requests,
        }


def compare_frames(before: TrafficFrame | None, after: TrafficFrame) -> TrafficChange:
    old = before.by_action if before is not None else {}
    new = after.by_action
    shared = sorted(old.keys() & new.keys())
    before_target = {key for key, cell in old.items() if cell.requests}
    after_target = {key for key, cell in new.items() if cell.requests}
    return TrafficChange(
        tuple(sorted(new.keys() - old.keys())),
        tuple(sorted(old.keys() - new.keys())),
        tuple(key for key in shared if old[key].requests != new[key].requests),
        tuple(key for key in shared if old[key].label != new[key].label),
        tuple(sorted(after_target - before_target)),
        tuple(sorted(before_target - after_target)),
        after.total_requests - (before.total_requests if before is not None else 0),
    )


def select_revision(document, base):
    candidate = read_frame(document)
    previous = read_frame(base) if base is not None else None
    if previous is not None and candidate.revision <= previous.revision:
        if candidate == previous:
            return previous, compare_frames(previous, previous), False
        raise ValueError("frame revision must increase")
    return candidate, compare_frames(previous, candidate), True


def traffic_composition(frame: TrafficFrame):
    total = frame.total_requests
    return [
        {
            "action": cell.key,
            "requests": cell.requests,
            "request_share": str(Fraction(cell.requests, total)),
        }
        for cell in frame.target
    ]


def frame_receipt(frame: TrafficFrame, changes: TrafficChange, updated: bool):
    active = frame.target
    return {
        "revision": frame.revision,
        "frame_digest": fingerprint(frame),
        "total_requests": frame.total_requests,
        "configured_actions": len(frame.cells),
        "target_actions": len(active),
        "composition": traffic_composition(frame),
        "changes": changes.document(),
        "updated": updated,
    }
