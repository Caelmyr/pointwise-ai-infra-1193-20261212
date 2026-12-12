"""Issue and restore immutable operations-approved release cards."""

from dataclasses import dataclass

from ..traffic_census import TrafficFrame, fingerprint
from .contracts import CardOrder, Exposure, ReleaseCard, validate_card_id


_ORDER_KEYS = {"card_id", "approver", "note", "exposure", "actions"}
_ISSUE_KEYS = {"frame_revision", "frame_digest", "issued_generation"}


def read_order(document) -> CardOrder:
    if not isinstance(document, dict) or set(document) != _ORDER_KEYS:
        raise ValueError("release order fields do not match the schema")
    keys = document["actions"]
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        raise ValueError("release actions must be a list of text keys")
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate release action")
    return CardOrder(
        document["card_id"],
        document["approver"],
        document["note"],
        Exposure(document["exposure"]),
        tuple(sorted(keys)),
    )


def read_card(document) -> ReleaseCard:
    if not isinstance(document, dict) or set(document) != (_ORDER_KEYS | _ISSUE_KEYS):
        raise ValueError("release card fields do not match the archive schema")
    return ReleaseCard(
        read_order({key: document[key] for key in _ORDER_KEYS}),
        document["frame_revision"],
        document["frame_digest"],
        document["issued_generation"],
    )


@dataclass(frozen=True, slots=True)
class IssueReceipt:
    card: ReleaseCard
    activated: bool
    active_card_id: str | None

    def document(self):
        return {
            "card": self.card.document(),
            "activated": self.activated,
            "active_card_id": self.active_card_id,
        }


def lookup_card(card_id, archive) -> ReleaseCard | None:
    validate_card_id(card_id)
    row = archive.get(card_id)
    return read_card(row) if row is not None else None


def recent_cards(archive, active_card_id, limit=50):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("card listing limit must be between one and 200")
    chronological = sorted(
        (read_card(doc) for doc in archive.values()),
        key=lambda card: (card.issued_generation, card.order.card_id),
        reverse=True,
    )
    return [
        {
            "card_id": card.order.card_id,
            "frame_revision": card.frame_revision,
            "exposure": card.order.exposure.value,
            "action_count": len(card.order.actions),
            "active": card.order.card_id == active_card_id,
        }
        for card in chronological[:limit]
    ]


def issue_card(
    order: CardOrder,
    frame: TrafficFrame,
    upcoming_generation: int,
    archive: dict,
    active_card_id: str | None,
) -> IssueReceipt:
    previous = lookup_card(order.card_id, archive)
    if previous is not None:
        if previous.order != order:
            raise ValueError("card id already signed with different instructions")
        return IssueReceipt(previous, False, active_card_id)
    current_keys = {cell.key for cell in frame.target}
    if outside := set(order.actions) - current_keys:
        raise ValueError("card contains actions outside the target: " + ", ".join(sorted(outside)))
    card = ReleaseCard(order, frame.revision, fingerprint(frame), upcoming_generation)
    return IssueReceipt(card, True, order.card_id)
