"""Immutable evidence card documents."""

from dataclasses import dataclass
from enum import StrEnum
import re

from ..traffic_census import action_key


class Exposure(StrEnum):
    FULL = "full"
    CANARY = "canary"
    HOLD = "hold"


CARD_KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,59}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def text_field(value, length, field):
    if not isinstance(value, str) or not value.strip() or len(value) > length:
        raise ValueError(f"{field} must be text of 1 to {length} characters")
    return value


def validate_card_id(value):
    if not isinstance(value, str) or not CARD_KEY.fullmatch(value):
        raise ValueError("invalid release card id")
    return value


@dataclass(frozen=True, slots=True)
class CardOrder:
    card_id: str
    approver: str
    note: str
    exposure: Exposure
    actions: tuple[str, ...]

    def __post_init__(self):
        validate_card_id(self.card_id)
        text_field(self.approver, 60, "approver")
        text_field(self.note, 300, "note")
        if not isinstance(self.exposure, Exposure):
            raise ValueError("invalid exposure mode")
        if tuple(sorted(set(self.actions))) != self.actions:
            raise ValueError("card action keys must be unique and sorted")
        if (self.exposure == Exposure.HOLD) != (not self.actions):
            raise ValueError("an active card requires actions and a hold card has none")
        for action in self.actions:
            action_key(action)

    def document(self):
        return {
            "card_id": self.card_id,
            "approver": self.approver,
            "note": self.note,
            "exposure": self.exposure.value,
            "actions": list(self.actions),
        }


@dataclass(frozen=True, slots=True)
class ReleaseCard:
    order: CardOrder
    frame_revision: int
    frame_digest: str
    issued_generation: int

    def __post_init__(self):
        if min(self.frame_revision, self.issued_generation) < 1:
            raise ValueError("invalid release card chronology")
        if not isinstance(self.frame_digest, str) or not DIGEST.fullmatch(self.frame_digest):
            raise ValueError("invalid release frame digest")

    def document(self):
        return {
            **self.order.document(),
            "frame_revision": self.frame_revision,
            "frame_digest": self.frame_digest,
            "issued_generation": self.issued_generation,
        }
