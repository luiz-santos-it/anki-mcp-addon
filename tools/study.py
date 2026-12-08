import time
from aqt import mw

from .search import quote_deck

# Cache queued card states from get_due_cards for use in submit_answer (v3 scheduler).
# Maps card_id -> QueuedCard protobuf object.
_queued_states: dict = {}


def get_due_cards(deck: str, limit: int = 20) -> list:
    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")

    query = f"deck:{quote_deck(deck)} is:due" if deck else "is:due"
    card_ids = list(mw.col.find_cards(query))[:limit]

    if not card_ids:
        return []

    use_v3 = _is_v3()
    if use_v3:
        queued = mw.col.sched.get_queued_cards(fetch_limit=max(limit, 100))
        # Merge, don't clear: an earlier call for another deck may have cards still pending answer.
        for qc in queued.cards:
            _queued_states[qc.card.id] = qc

    cards = []
    for cid in card_ids:
        card = mw.col.get_card(cid)
        note = card.note()
        cards.append({
            "cardId": cid,
            "noteId": card.nid,
            "deckName": mw.col.decks.name(card.did),
            "modelName": note.note_type()["name"],
            "fields": dict(note.items()),
            "tags": list(note.tags),
            "due": card.due,
            "interval": card.ivl,
            "ease": card.factor,
        })

    return cards


def submit_answer(card_id: int, ease: int) -> None:
    if ease not in (1, 2, 3, 4):
        raise ValueError(f"ease must be 1-4, got {ease}")

    if _is_v3():
        qc = _queued_states.pop(card_id, None)
        if qc is None:
            raise ValueError(
                f"Card {card_id} not in queue. Call get_due_cards first."
            )
        ease_to_state = {
            1: qc.states.again,
            2: qc.states.hard,
            3: qc.states.good,
            4: qc.states.easy,
        }
        from anki.scheduler.v3 import CardAnswer, Rating

        rating_map = {
            1: Rating.Again,
            2: Rating.Hard,
            3: Rating.Good,
            4: Rating.Easy,
        }
        answer = CardAnswer(
            card_id=card_id,
            current_state=qc.states.current,
            new_state=ease_to_state[ease],
            rating=rating_map[ease],
            answered_at_millis=int(time.time() * 1000),
            milliseconds_taken=0,
        )
        mw.col.sched.answer_card(answer)
    else:
        card = mw.col.get_card(card_id)
        mw.col.sched.answerCard(card, ease)


def reschedule_cards(card_ids: list, days: int) -> None:
    mw.col.sched.set_due_date(card_ids, str(days))


def suspend_cards(card_ids: list = None, suspend: bool = True, query: str = None) -> dict:
    if card_ids and query:
        raise ValueError("Pass either cardIds or query, not both")
    if query:
        card_ids = list(mw.col.find_cards(query))
    elif not card_ids:
        raise ValueError("Either cardIds or query is required")

    if suspend:
        mw.col.sched.suspend_cards(card_ids)
    else:
        mw.col.sched.unsuspend_cards(card_ids)
    return {"cardCount": len(card_ids)}


def forget_cards(card_ids: list) -> None:
    mw.col.sched.schedule_cards_as_new(card_ids)


def _is_v3() -> bool:
    return bool(
        hasattr(mw.col, "v3_scheduler") and mw.col.v3_scheduler()
    )


def create_filtered_deck(
    name: str, search: str, limit: int = 100, reschedule: bool = True
) -> dict:
    deck_id = mw.col.decks.new_filtered(name)
    deck = mw.col.sched.get_or_create_filtered_deck(deck_id)
    deck.config.reschedule = reschedule
    if len(deck.config.search_terms) == 0:
        deck.config.search_terms.add()
    deck.config.search_terms[0].search = search
    deck.config.search_terms[0].limit = limit
    mw.col.sched.add_or_update_filtered_deck(deck)
    return {"deckId": deck_id, "name": name}


def reset_queue() -> None:
    """Drop cached queue state. Call when the underlying collection changes
    (e.g. profile switch) so stale QueuedCards from a different collection
    can't be fed into submit_answer."""
    _queued_states.clear()
