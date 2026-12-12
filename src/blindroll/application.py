"""Compose the release workflow on one consistent run snapshot."""

from .blind_ballot import assess, assessment_summary, completed_draws, merge_ballots, read_ballots
from .calibration import calibration
from .draw_registry import design_summary, mask_draws, merge_draws, read_draws
from .prefetch_gate import CardGate, read_request, render_preview, validate_preview
from .quality_readout import readout
from .release_cards import issue_card, lookup_card, read_card, read_order, recent_cards
from .run_ledger import Change
from .traffic_census import frame_receipt, read_frame, select_revision


def current_frame(state):
    if state.frame is None:
        raise ValueError("load a traffic frame first")
    return read_frame(state.frame)


def sampled_events(state):
    return read_draws(list(state.draws))


def review_events(state):
    return read_ballots(list(state.ballots))


def frame_upload(payload):
    def install(state):
        frame, delta, updated = select_revision(payload, state.frame)
        return Change(state.change(frame=frame.document()) if updated else state, frame_receipt(frame, delta, updated))
    return install


def draw_upload(draws):
    def install(state):
        merged, receipt = merge_draws(sampled_events(state), draws, current_frame(state))
        updated = state.change(draws=tuple(row.document() for row in merged)) if receipt.inserted else state
        return Change(updated, receipt.document())
    return install


def ballot_upload(ballots):
    def install(state):
        merged, receipt = merge_ballots(review_events(state), ballots, sampled_events(state))
        updated = state.change(ballots=tuple(row.document() for row in merged)) if receipt.inserted else state
        return Change(updated, receipt.document())
    return install


def manual_card(order):
    def install(state):
        receipt = issue_card(order, current_frame(state), state.generation + 1, state.cards, state.active_card_id)
        if not receipt.activated:
            return Change(state, receipt.document())
        cards = {**state.cards, order.card_id: receipt.card.document()}
        updated = state.change(cards=cards, active_card_id=order.card_id)
        return Change(updated, receipt.document())
    return install


class ReleaseDesk:
    def __init__(self, ledger):
        self.ledger = ledger

    def load_frame(self, payload):
        return self.ledger.write("frame", frame_upload(payload))

    def load_draws(self, payload):
        return self.ledger.write("draws", draw_upload(read_draws(payload)))

    def load_ballots(self, payload):
        return self.ledger.write("ballots", ballot_upload(read_ballots(payload)))

    def readout(self):
        state = self.ledger.read()
        drawings = sampled_events(state)
        assessments = assess(drawings, review_events(state))
        dashboard = readout(current_frame(state), assessments).document()
        dashboard["designs"] = [row.document() for row in design_summary(drawings)]
        dashboard["generation"] = state.generation
        return dashboard

    def calibration(self):
        state = self.ledger.read()
        drawings = sampled_events(state)
        report = calibration(current_frame(state), assess(drawings, review_events(state))).document()
        report["generation"] = state.generation
        return report

    def reviewer_feed(self):
        state = self.ledger.read()
        drawings = sampled_events(state)
        assessments = assess(drawings, review_events(state))
        return {
            "queue": mask_draws(drawings, completed_draws(assessments)),
            "queue_status": assessment_summary(assessments),
        }

    def publish(self, payload):
        return self.ledger.write("card", manual_card(read_order(payload)))

    def active_card(self):
        state = self.ledger.read()
        if state.active_card_id is None:
            return {"card": None}
        return {"card": read_card(state.cards[state.active_card_id]).document()}

    def cards(self):
        state = self.ledger.read()
        return {"cards": recent_cards(state.cards, state.active_card_id)}

    def card(self, card_id):
        card = lookup_card(card_id, self.ledger.read().cards)
        return {"card": card.document() if card is not None else None}

    def _gate(self):
        state = self.ledger.read()
        card = None if state.active_card_id is None else read_card(state.cards[state.active_card_id])
        return CardGate(current_frame(state), card)

    def route(self, payload):
        req = read_request(payload)
        return self._gate().decision(req).document()

    def route_preview(self, payload):
        return render_preview(self._gate(), validate_preview(payload))

    def history(self, after=0, limit=50):
        return {"events": [event.document() for event in self.ledger.history(after=after, limit=limit)]}
