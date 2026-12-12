"""Masked sample keys and design-time inclusion frequencies."""

from dataclasses import dataclass
from fractions import Fraction
import re

from ..traffic_census import action_key


TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
MAX_RATIO = 10**9


def draw_token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("expected a draw token")
    return value


@dataclass(frozen=True, slots=True)
class Chance:
    hits: int
    trials: int

    def __post_init__(self):
        if type(self.hits) is not int or type(self.trials) is not int:
            raise ValueError("inclusion counts must be integers")
        if not 1 <= self.hits <= self.trials <= MAX_RATIO:
            raise ValueError("inclusion counts outside supported range")

    @property
    def probability(self):
        return Fraction(self.hits, self.trials)

    def document(self):
        return {"hits": self.hits, "trials": self.trials}


@dataclass(frozen=True, slots=True)
class Draw:
    token: str
    action: str
    design: str
    chance: Chance
    frame_revision: int

    def __post_init__(self):
        draw_token(self.token)
        action_key(self.action)
        action_key(self.design)
        if type(self.frame_revision) is not int or not 1 <= self.frame_revision < 2**63:
            raise ValueError("invalid sampling frame revision")

    def document(self):
        return {
            "token": self.token,
            "action": self.action,
            "design": self.design,
            "chance": self.chance.document(),
            "frame_revision": self.frame_revision,
        }


@dataclass(frozen=True, slots=True)
class IntakeReceipt:
    received: int
    inserted: int
    repeats: int
    actions: tuple[str, ...]

    def document(self):
        return {
            "received": self.received,
            "inserted": self.inserted,
            "repeats": self.repeats,
            "actions": list(self.actions),
        }


def read_chance(payload) -> Chance:
    if not isinstance(payload, dict) or set(payload) != {"hits", "trials"}:
        raise ValueError("expected inclusion hits and trials")
    return Chance(payload["hits"], payload["trials"])
