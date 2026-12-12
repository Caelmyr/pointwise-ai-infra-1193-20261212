"""Deterministic prefetch assignment from the live operator card."""

from collections import Counter
from typing import Iterable
from zlib import crc32

from ..release_cards import Exposure, ReleaseCard
from ..traffic_census import TrafficFrame
from .contracts import CANARY_DIVISOR, Decision, GateRequest, GateTally


def read_request(document):
    if not isinstance(document, dict) or set(document) != {"action", "event"}:
        raise ValueError("gate requests need action and event")
    return GateRequest(document["action"], document["event"])


def canary_bucket(event: str) -> int:
    return crc32(event.encode("ascii")) % CANARY_DIVISOR


class CardGate:
    def __init__(self, frame: TrafficFrame, card: ReleaseCard | None):
        self.revision = frame.revision
        self.active_actions = frozenset(cell.key for cell in frame.target)
        self.card = card
        self.card_actions = frozenset() if card is None else frozenset(card.order.actions)

    def decision(self, req: GateRequest) -> Decision:
        if req.action not in self.active_actions:
            return self._result(req, Exposure.HOLD, False, "inactive_action")
        if self.card is None:
            return self._result(req, Exposure.HOLD, False, "no_card")
        mode = self.card.order.exposure
        if mode == Exposure.HOLD:
            return self._result(req, mode, False, "operator_hold")
        if req.action not in self.card_actions:
            return self._result(req, Exposure.HOLD, False, "outside_card_scope")
        if mode == Exposure.FULL:
            return self._result(req, mode, True, "operator_full")
        bucket = canary_bucket(req.event)
        enabled = bucket == 0
        reason = "canary_selected" if enabled else "canary_partition"
        return self._result(req, Exposure.CANARY, enabled, reason, bucket)

    def _result(self, req, mode, enabled, reason, bucket=None):
        card = self.card
        return Decision(
            req, mode, enabled, reason, card.order.card_id if card is not None else None,
            self.revision, card.frame_revision if card is not None else None, bucket,
        )

    def decisions(self, records: Iterable[GateRequest]):
        return (self.decision(req) for req in records)


def summarize(decisions: Iterable[Decision]) -> GateTally:
    modes = Counter()
    reasons = Counter()
    actions = Counter()
    total = enabled = 0
    for item in decisions:
        total += 1
        enabled += int(item.allowed)
        modes[item.exposure.value] += 1
        reasons[item.reason] += 1
        if item.enabled:
            actions[item.request.action] += 1
    return GateTally(total, enabled, dict(modes), dict(reasons), dict(actions))


def validate_preview(payload):
    if not isinstance(payload, list):
        raise ValueError("a gate preview requires a list of requests")
    if len(payload) > 512:
        raise ValueError("a gate preview can inspect at most 512 requests")
    requests = []
    unique = set()
    for record in payload:
        request = read_request(record)
        if request in unique:
            raise ValueError("duplicate action and event in gate preview")
        unique.add(request)
        requests.append(request)
    return tuple(requests)


def render_preview(gate: CardGate, requests: Iterable[GateRequest]):
    decisions = tuple(gate.decisions(requests))
    return {
        "frame_revision": gate.revision,
        "rows": [result.document() for result in decisions],
        "tally": summarize(decisions).document(),
    }


def preview_requests(frame: TrafficFrame, prefix: str, size: int):
    if not 0 <= size <= 10000:
        raise ValueError("preview size must be between zero and 10000")
    return (
        GateRequest(cell.key, f"{prefix}-{index}")
        for cell in frame.target
        for index in range(size)
    )
