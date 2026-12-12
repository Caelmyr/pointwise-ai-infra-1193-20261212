"""Validate draw imports and protect stable blind token identity."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable

from ..traffic_census import TrafficFrame
from .contracts import Draw, IntakeReceipt, read_chance


FIELDS = {"token", "action", "design", "chance", "frame_revision"}


def read_draw(row) -> Draw:
    if not isinstance(row, dict) or set(row) != FIELDS:
        raise ValueError("draw fields do not match the intake schema")
    return Draw(row["token"], row["action"], row["design"], read_chance(row["chance"]), row["frame_revision"])


def read_draws(rows) -> tuple[Draw, ...]:
    if not isinstance(rows, list):
        raise ValueError("draws must be a list")
    return tuple(read_draw(row) for row in rows)


def merge_draws(
    existing: Iterable[Draw],
    incoming: Iterable[Draw],
    frame: TrafficFrame,
) -> tuple[tuple[Draw, ...], IntakeReceipt]:
    inventory = {row.token: row for row in existing}
    allowed = frame.by_action
    received = inserted = repeats = 0
    touched = set()
    for row in incoming:
        received += 1
        touched.add(row.action)
        if previous := inventory.get(row.token):
            if previous != row:
                raise ValueError(f"token {row.token} already has a different draw design")
            repeats += 1
            continue
        if row.frame_revision != frame.revision:
            raise ValueError(f"new draw {row.token} must cite the current frame")
        if row.action not in allowed or not allowed[row.action].requests:
            raise ValueError(f"draw {row.token} does not identify an active action")
        inventory[row.token] = row
        inserted += 1
    merged = tuple(sorted(inventory.values(), key=lambda row: row.token))
    return merged, IntakeReceipt(received, inserted, repeats, tuple(sorted(touched)))


@dataclass(frozen=True, slots=True)
class DesignSummary:
    action: str
    design: str
    draws: int
    revisions: tuple[int, ...]
    min_chance: Fraction
    max_chance: Fraction

    def document(self):
        return {
            "action": self.action,
            "design": self.design,
            "draws": self.draws,
            "revisions": list(self.revisions),
            "min_chance": str(self.min_chance),
            "max_chance": str(self.max_chance),
        }


def design_summary(draws: Iterable[Draw]) -> tuple[DesignSummary, ...]:
    counts = Counter()
    revisions = {}
    extremes = {}
    for row in draws:
        key = (row.action, row.design)
        counts[key] += 1
        revisions.setdefault(key, set()).add(row.frame_revision)
        current = row.chance.probability
        least, most = extremes.get(key, (current, current))
        extremes[key] = min(least, current), max(most, current)
    return tuple(
        DesignSummary(*key, count, tuple(sorted(revisions[key])), *extremes[key])
        for key, count in sorted(counts.items())
    )


def mask_draws(draws: Iterable[Draw], completed: set[str] | frozenset[str]):
    """Reviewer feed exposes the draw token only."""
    return [{"token": row.token} for row in sorted(draws, key=lambda row: row.token) if row.token not in completed]
