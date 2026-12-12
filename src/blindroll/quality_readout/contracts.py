"""Reviewer return counts displayed to the release operator."""

from dataclasses import dataclass
from fractions import Fraction


def share(count: int, total: int):
    return str(Fraction(count, total)) if total else None


@dataclass(frozen=True, slots=True)
class ReturnCount:
    extra: int = 0
    clean: int = 0
    pending: int = 0
    conflicting: int = 0

    def __post_init__(self):
        if min(self.extra, self.clean, self.pending, self.conflicting) < 0:
            raise ValueError("review counts cannot be negative")

    @property
    def decided(self):
        return self.extra + self.clean

    @property
    def reviewed(self):
        return self.decided + self.conflicting

    @property
    def draws(self):
        return self.reviewed + self.pending

    def __add__(self, other):
        if not isinstance(other, ReturnCount):
            return NotImplemented
        return ReturnCount(
            self.extra + other.extra,
            self.clean + other.clean,
            self.pending + other.pending,
            self.conflicting + other.conflicting,
        )

    def document(self):
        return {
            "draws": self.draws,
            "decided": self.decided,
            "extra": self.extra,
            "clean": self.clean,
            "pending": self.pending,
            "conflicting": self.conflicting,
            "raw_extra_share": share(self.extra, self.decided),
        }


@dataclass(frozen=True, slots=True)
class ActionReadout:
    key: str
    label: str
    target_requests: int
    returns: ReturnCount

    @property
    def covered(self):
        return bool(self.target_requests and self.returns.decided)

    def document(self):
        return {
            "action": self.key,
            "label": self.label,
            "target_requests": self.target_requests,
            "covered": self.covered,
            **self.returns.document(),
        }


@dataclass(frozen=True, slots=True)
class QualityReadout:
    frame_revision: int
    target: tuple[ActionReadout, ...]
    outside: tuple[ActionReadout, ...]
    returns: ReturnCount

    @property
    def missing(self):
        return tuple(item.key for item in self.target if not item.covered)

    @property
    def covered_actions(self):
        return tuple(item.key for item in self.target if item.covered)

    def document(self):
        return {
            "frame_revision": self.frame_revision,
            "target": [item.document() for item in self.target],
            "outside_target": [item.document() for item in self.outside],
            "missing_actions": list(self.missing),
            "covered_actions": list(self.covered_actions),
            "covered_requests": sum(row.target_requests for row in self.target if row.covered),
            "target_requests": sum(row.target_requests for row in self.target),
            "returns": self.returns.document(),
        }
