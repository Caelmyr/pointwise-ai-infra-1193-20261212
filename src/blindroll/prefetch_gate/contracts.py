"""Request and live gate response documents."""

from dataclasses import dataclass
import re

from ..release_cards import Exposure
from ..traffic_census import action_key


EVENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}\Z")
CANARY_DIVISOR = 10


@dataclass(frozen=True, slots=True)
class GateRequest:
    action: str
    event: str

    def __post_init__(self):
        action_key(self.action)
        if not isinstance(self.event, str) or not EVENT.fullmatch(self.event):
            raise ValueError("invalid anonymized event key")


@dataclass(frozen=True, slots=True)
class Decision:
    request: GateRequest
    exposure: Exposure
    enabled: bool
    reason: str
    card_id: str | None
    frame_revision: int
    card_frame_revision: int | None
    bucket: int | None

    @property
    def allowed(self):
        return self.enabled and self.exposure is not Exposure.HOLD

    def document(self):
        return {
            "action": self.request.action,
            "event": self.request.event,
            "exposure": self.exposure.value,
            "enabled": self.enabled,
            "reason": self.reason,
            "card_id": self.card_id,
            "frame_revision": self.frame_revision,
            "card_frame_revision": self.card_frame_revision,
            "bucket": self.bucket,
        }


@dataclass(frozen=True, slots=True)
class GateTally:
    total: int
    enabled: int
    by_mode: dict[str, int]
    reasons: dict[str, int]
    by_action: dict[str, int]

    def document(self):
        return {
            "total": self.total,
            "enabled": self.enabled,
            "by_mode": dict(sorted(self.by_mode.items())),
            "reasons": dict(sorted(self.reasons.items())),
            "by_action": dict(sorted(self.by_action.items())),
        }
