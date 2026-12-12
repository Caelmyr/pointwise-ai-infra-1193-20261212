"""Blind return validation and reduction to one outcome per sampled event."""

from collections import Counter, defaultdict
from typing import Iterable

from ..draw_registry import Draw
from .contracts import Assessed, Ballot, BallotReceipt, Mark


def read_ballot(row) -> Ballot:
    if not isinstance(row, dict) or set(row) != {"token", "reviewer", "sequence", "mark"}:
        raise ValueError("blind ballot fields do not match intake schema")
    return Ballot(row["token"], row["reviewer"], row["sequence"], Mark(row["mark"]))


def read_ballots(rows) -> tuple[Ballot, ...]:
    if not isinstance(rows, list):
        raise ValueError("ballots must be a list")
    return tuple(read_ballot(row) for row in rows)


def latest_marks(ballots: Iterable[Ballot]):
    latest = {}
    for row in ballots:
        key = (row.token, row.reviewer)
        old = latest.get(key)
        if old is None or row.sequence > old.sequence:
            latest[key] = row
        elif row.sequence == old.sequence and row != old:
            raise ValueError(f"conflicting amendments for token {row.token}")
    by_token = defaultdict(list)
    for row in latest.values():
        if row.mark != Mark.VOID:
            by_token[row.token].append(row.mark)
    return by_token


def assess(draws: Iterable[Draw], ballots: Iterable[Ballot]) -> tuple[Assessed, ...]:
    current = latest_marks(ballots)
    assessed = []
    for draw in draws:
        marks = current.get(draw.token, ())
        if not marks:
            assessed.append(Assessed(draw, "pending", None, 0))
        elif any(mark != marks[0] for mark in marks):
            assessed.append(Assessed(draw, "conflicting", None, len(marks)))
        else:
            assessed.append(Assessed(draw, "decided", marks[0] == Mark.EXTRA, len(marks)))
    return tuple(assessed)


def assessment_summary(assessments: Iterable[Assessed]):
    total = Counter(item.status for item in assessments)
    return {
        "decided": total["decided"],
        "conflicting": total["conflicting"],
        "pending": total["pending"],
        "received": sum(total.values()) - total["pending"],
    }


def completed_draws(assessments: Iterable[Assessed]):
    return frozenset(item.token for item in assessments if item.decided)


def merge_ballots(
    existing: Iterable[Ballot],
    incoming: Iterable[Ballot],
    draws: Iterable[Draw],
):
    draw_list = tuple(draws)
    tokens = {draw.token for draw in draw_list}
    indexed = {(row.token, row.reviewer, row.sequence): row for row in existing}
    received = inserted = repeats = 0
    for row in incoming:
        received += 1
        if row.token not in tokens:
            raise ValueError(f"no draw registered for token {row.token}")
        key = (row.token, row.reviewer, row.sequence)
        if previous := indexed.get(key):
            if previous != row:
                raise ValueError(f"conflicting amendments for token {row.token}")
            repeats += 1
        else:
            indexed[key] = row
            inserted += 1
    merged = tuple(indexed[key] for key in sorted(indexed))
    counts = assessment_summary(assess(draw_list, merged))
    return merged, BallotReceipt(
        received, inserted, repeats, counts["decided"], counts["conflicting"], counts["pending"]
    )
