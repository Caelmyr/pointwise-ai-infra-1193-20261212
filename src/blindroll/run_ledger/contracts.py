"""Persisted release state and revision identifiers."""

from dataclasses import dataclass, replace
from hashlib import sha256
import json


ARCHIVE_VERSION = 1


def canonical_document(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def state_digest(encoded):
    return sha256(encoded.encode("utf-8")).hexdigest()


class LedgerError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RunState:
    generation: int
    frame: dict | None
    draws: tuple[dict, ...]
    ballots: tuple[dict, ...]
    cards: dict[str, dict]
    active_card_id: str | None

    @classmethod
    def empty(cls):
        return cls(0, None, (), (), {}, None)

    def change(self, **fields):
        return replace(self, **fields)

    def document(self):
        return {
            "archive_version": ARCHIVE_VERSION,
            "generation": self.generation,
            "frame": self.frame,
            "draws": list(self.draws),
            "ballots": list(self.ballots),
            "cards": self.cards,
            "active_card_id": self.active_card_id,
        }

    @classmethod
    def from_document(cls, data):
        if not isinstance(data, dict) or data.get("archive_version") != ARCHIVE_VERSION:
            raise LedgerError("unsupported run archive")
        keys = {"archive_version", "generation", "frame", "draws", "ballots", "cards", "active_card_id"}
        if set(data) != keys or type(data["generation"]) is not int or data["generation"] < 0:
            raise LedgerError("invalid release archive fields")
        if not isinstance(data["draws"], list) or not isinstance(data["ballots"], list):
            raise LedgerError("invalid inbox collection in the run archive")
        if not isinstance(data["cards"], dict):
            raise LedgerError("invalid card index in the run archive")
        if data["frame"] is not None and not isinstance(data["frame"], dict):
            raise LedgerError("invalid traffic frame in the run archive")
        card_id = data["active_card_id"]
        if card_id is not None and (not isinstance(card_id, str) or card_id not in data["cards"]):
            raise LedgerError("run archive refers to a missing active card")
        return cls(
            data["generation"], data["frame"], tuple(data["draws"]), tuple(data["ballots"]),
            data["cards"], data["active_card_id"],
        )


@dataclass(frozen=True, slots=True)
class LedgerReceipt:
    generation: int
    event: str
    digest: str

    def document(self):
        return {"generation": self.generation, "event": self.event, "digest": self.digest}


@dataclass(frozen=True, slots=True)
class Change:
    state: RunState
    response: dict


