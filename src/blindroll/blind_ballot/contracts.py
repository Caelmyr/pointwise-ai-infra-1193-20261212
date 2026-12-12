"""Blind judgments and administrative amendments."""

from dataclasses import dataclass
from enum import StrEnum
import re

from ..draw_registry import Draw, draw_token


REVIEWER = re.compile(r"[a-z][a-z0-9_-]{0,47}\Z")


class Mark(StrEnum):
    EXTRA = "extra"
    CLEAN = "clean"
    VOID = "void"


@dataclass(frozen=True, slots=True)
class Ballot:
    token: str
    reviewer: str
    sequence: int
    mark: Mark

    def __post_init__(self):
        draw_token(self.token)
        if not isinstance(self.reviewer, str) or not REVIEWER.fullmatch(self.reviewer):
            raise ValueError("expected an anonymous reviewer identifier")
        if type(self.sequence) is not int or not 1 <= self.sequence < 2**63:
            raise ValueError("invalid amendment sequence")
        if not isinstance(self.mark, Mark):
            raise ValueError("unknown blind mark")

    def document(self):
        return {
            "token": self.token,
            "reviewer": self.reviewer,
            "sequence": self.sequence,
            "mark": self.mark.value,
        }


@dataclass(frozen=True, slots=True)
class Assessed:
    draw: Draw
    status: str
    extra: bool | None
    reviewers: int

    @property
    def token(self):
        return self.draw.token

    @property
    def decided(self):
        return self.status == "decided"

    @property
    def undecided(self):
        return not self.decided


@dataclass(frozen=True, slots=True)
class BallotReceipt:
    received: int
    inserted: int
    repeats: int
    decided: int
    conflicting: int
    pending: int

    def document(self):
        return {
            "received": self.received,
            "inserted": self.inserted,
            "repeats": self.repeats,
            "decided": self.decided,
            "conflicting": self.conflicting,
            "pending": self.pending,
        }
