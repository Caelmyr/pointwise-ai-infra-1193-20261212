"""Correction evidence reduced from decided blind assessments only."""

from dataclasses import dataclass
from fractions import Fraction


def ratio(numerator: int, denominator: int):
    """Exact fraction text, with JSON null for an undefined zero denominator."""
    if not denominator:
        return None
    return str(Fraction(numerator, denominator))


@dataclass(frozen=True, slots=True)
class CorrectionCount:
    """Per stable action key; pending and conflicted draws never enter decided."""

    draws: int = 0
    extra: int = 0
    clean: int = 0
    pending: int = 0
    conflicting: int = 0

    def __post_init__(self):
        if min(self.draws, self.extra, self.clean, self.pending, self.conflicting) < 0:
            raise ValueError("correction counts cannot be negative")
        if self.extra + self.clean + self.pending + self.conflicting > self.draws:
            raise ValueError("correction status counts exceed the registered draws")

    @property
    def decided(self):
        return self.extra + self.clean

    @property
    def correction_share(self):
        return ratio(self.extra, self.decided)

    def __add__(self, other):
        if not isinstance(other, CorrectionCount):
            return NotImplemented
        return CorrectionCount(
            self.draws + other.draws,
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
            "correction_share": self.correction_share,
        }


@dataclass(frozen=True, slots=True)
class ActionCorrection:
    key: str
    label: str
    target_requests: int
    counts: CorrectionCount
    in_target: bool

    @property
    def covered(self):
        return bool(self.in_target and self.target_requests and self.counts.decided)

    def document(self):
        return {
            "action": self.key,
            "label": self.label,
            "target_requests": self.target_requests,
            "covered": self.covered,
            **self.counts.document(),
        }


@dataclass(frozen=True, slots=True)
class CalibrationReport:
    frame_revision: int
    target: tuple[ActionCorrection, ...]
    outside: tuple[ActionCorrection, ...]
    target_requests: int
    covered_requests: int
    uncovered_requests: int
    decided_samples: int
    extra_samples: int

    @property
    def available(self):
        return self.decided_samples > 0

    @property
    def covered_rows(self):
        return tuple(row for row in self.target if row.covered)

    @property
    def weighted_correction(self):
        """Traffic-weighted mean of the covered actions' correction ratios.

        The denominator is the covered segment's own traffic mass, so the
        figure is the correction ratio that could actually be signed for
        renewal; it is independent of how much of the target stays uncovered.
        """
        if not self.covered_rows or not self.covered_requests:
            return None
        weighted = sum(
            Fraction(
                row.target_requests * row.counts.extra,
                row.counts.decided,
            )
            for row in self.covered_rows
        )
        return weighted / self.covered_requests

    @property
    def raw_correction(self):
        return Fraction(self.extra_samples, self.decided_samples) if self.decided_samples else None

    @property
    def covered_share(self):
        return ratio(self.covered_requests, self.target_requests) if self.covered_requests else None

    @property
    def uncovered_share(self):
        return ratio(self.uncovered_requests, self.target_requests)

    @property
    def covered_impact(self):
        weighted = self.weighted_correction
        if weighted is None or not self.target_requests:
            return None
        return weighted * Fraction(self.covered_requests, self.target_requests)

    @property
    def conservative_interval(self):
        lower = self.covered_impact
        if lower is None or not self.target_requests:
            return None
        upper = lower + Fraction(self.uncovered_requests, self.target_requests)
        return {"lower": str(lower), "upper": str(upper)}

    def document(self):
        weighted = self.weighted_correction
        impact = self.covered_impact
        return {
            "frame_revision": self.frame_revision,
            "status": "available" if self.available else "unavailable",
            "target_requests": self.target_requests,
            "covered_requests": self.covered_requests,
            "uncovered_requests": self.uncovered_requests,
            "covered_share": self.covered_share,
            "uncovered_share": self.uncovered_share,
            "decided_samples": self.decided_samples,
            "extra_samples": self.extra_samples,
            "raw_correction_share": str(self.raw_correction) if self.raw_correction is not None else None,
            "weighted_correction_share": str(weighted) if weighted is not None else None,
            "covered_impact_share": str(impact) if impact is not None else None,
            "conservative_interval": self.conservative_interval,
            "actions": [row.document() for row in self.target],
            "outside_target": [row.document() for row in self.outside],
        }
