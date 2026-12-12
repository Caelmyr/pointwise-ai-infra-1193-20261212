"""Stable editor actions and their target traffic."""

from dataclasses import dataclass
import re


KEY = re.compile(r"[a-z][a-z0-9._-]{0,47}\Z")
MAX_TRAFFIC = 10**12


def action_key(value: str) -> str:
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise ValueError("expected a stable action key")
    return value


@dataclass(frozen=True, slots=True)
class TrafficCell:
    key: str
    label: str
    requests: int

    def __post_init__(self):
        action_key(self.key)
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("action label is required")
        if len(self.label) > 80:
            raise ValueError("action label exceeds 80 characters")
        if type(self.requests) is not int or not 0 <= self.requests <= MAX_TRAFFIC:
            raise ValueError("requests out of range")

    def document(self):
        return {"key": self.key, "label": self.label, "requests": self.requests}


@dataclass(frozen=True, slots=True)
class TrafficFrame:
    revision: int
    title: str
    cells: tuple[TrafficCell, ...]

    def __post_init__(self):
        if type(self.revision) is not int or not 1 <= self.revision < 2**63:
            raise ValueError("revision must be a positive integer")
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title) > 80:
            raise ValueError("a short frame title is required")
        if tuple(sorted(cell.key for cell in self.cells)) != tuple(cell.key for cell in self.cells):
            raise ValueError("frame actions must be in key order")
        if len(self.by_action) != len(self.cells):
            raise ValueError("duplicate action in frame")
        if len(self.cells) > 5000:
            raise ValueError("frame exceeds 5000 actions")

    @property
    def by_action(self):
        return {cell.key: cell for cell in self.cells}

    @property
    def target(self):
        return tuple(cell for cell in self.cells if cell.requests > 0)

    @property
    def total_requests(self):
        return sum(cell.requests for cell in self.cells)

    def document(self):
        return {
            "revision": self.revision,
            "title": self.title,
            "actions": [cell.document() for cell in self.cells],
        }
