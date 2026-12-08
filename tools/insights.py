import time
from datetime import date, timedelta

from aqt import mw

from .search import quote_deck


def get_insights(deck: str = None, tag: str = None, days: int = 30) -> dict:
    cutoff_ms = int((time.time() - days * 86400) * 1000)
    today = mw.col.sched.today

    deck_id = None
    if deck:
        deck_id = mw.col.decks.id(deck, create=False)
        if deck_id is None:
            raise ValueError(f"Deck '{deck}' not found")

    deck_note_ids = None
    if deck:
        deck_note_ids = list(mw.col.find_notes(f"deck:{quote_deck(deck)}"))

    tag_note_ids = None
    if tag:
        tag_note_ids = list(mw.col.find_notes(f"tag:{tag}"))

    if deck_note_ids is not None and tag_note_ids is not None:
        note_ids = sorted(set(deck_note_ids) & set(tag_note_ids))
    elif tag_note_ids is not None:
        note_ids = tag_note_ids
    elif deck_note_ids is not None:
        note_ids = deck_note_ids
    else:
        note_ids = list(mw.col.find_notes(""))
    total_notes = len(note_ids)

    if tag:
        # Tag membership is a note-level property, not a card/deck one, so it
        # can't be expressed as "c.did = ?" like the deck-only filter below.
        # Build an explicit note-id clause instead (already intersected with
        # the deck filter above when both deck and tag are given).
        if note_ids:
            placeholders = ",".join("?" for _ in note_ids)
            card_clause = f"c.nid IN ({placeholders})"
            card_params = list(note_ids)
            plain_clause = f"nid IN ({placeholders})"
            plain_params = list(note_ids)
        else:
            card_clause = "1=0"
            card_params = []
            plain_clause = "1=0"
            plain_params = []
    elif deck:
        card_clause = "c.did = ?"
        card_params = [deck_id]
        plain_clause = "did = ?"
        plain_params = [deck_id]
    else:
        card_clause = "1=1"
        card_params = []
        plain_clause = "1=1"
        plain_params = []

    due_count = _scalar(
        f"SELECT count() FROM cards c WHERE {plain_clause} AND queue=2 AND due<=?",
        *plain_params,
        today,
    )
    overdue_count = _scalar(
        f"SELECT count() FROM cards c WHERE {plain_clause} AND queue=2 AND due<?",
        *plain_params,
        today,
    )
    new_count = _scalar(
        f"SELECT count() FROM cards c WHERE {plain_clause} AND queue=0",
        *plain_params,
    )

    rev_rows = mw.col.db.all(
        f"SELECT r.ease FROM revlog r JOIN cards c ON r.cid=c.id "
        f"WHERE r.id >= ? AND r.type=1 AND {card_clause}",
        cutoff_ms,
        *card_params,
    )
    reviews_count = _scalar(
        f"SELECT count() FROM revlog r JOIN cards c ON r.cid=c.id "
        f"WHERE r.id >= ? AND {card_clause}",
        cutoff_ms,
        *card_params,
    )

    scheduled_eases = [r[0] for r in rev_rows]
    if scheduled_eases:
        passed = sum(1 for e in scheduled_eases if e >= 2)
        retention_rate = round(passed / len(scheduled_eases) * 100)
    else:
        retention_rate = 0

    card_rows = mw.col.db.all(
        f"SELECT ivl, queue FROM cards c WHERE {plain_clause} AND queue=2",
        *plain_params,
    )

    mature_cards = sum(1 for ivl, _ in card_rows if ivl >= 21)
    young_cards = sum(1 for ivl, _ in card_rows if 0 < ivl < 21)
    intervals = [ivl for ivl, _ in card_rows if ivl > 0]
    avg_interval = round(sum(intervals) / len(intervals)) if intervals else 0

    suspended_count = _scalar(
        f"SELECT count() FROM cards c WHERE {plain_clause} AND queue=-1",
        *plain_params,
    )

    # leechCount: the subset of suspendedCount that Anki itself flagged via
    # its built-in "leech" tag, not just any manually-suspended card. Reuse
    # the same deck/tag search scope that drove the SQL filters above.
    scope_parts = []
    if deck:
        scope_parts.append(f"deck:{quote_deck(deck)}")
    if tag:
        scope_parts.append(f"tag:{tag}")
    scope_clause = " ".join(scope_parts)
    leech_query = f"{scope_clause} tag:leech".strip()
    leech_count = len(mw.col.find_notes(leech_query))

    lapse_count = _scalar(
        f"SELECT count() FROM revlog r JOIN cards c ON r.cid=c.id "
        f"WHERE r.id >= ? AND r.ease=1 AND {card_clause}",
        cutoff_ms,
        *card_params,
    )

    avg_time_raw = _scalar(
        f"SELECT avg(time) FROM revlog r JOIN cards c ON r.cid=c.id "
        f"WHERE r.id >= ? AND r.type=1 AND {card_clause}",
        cutoff_ms,
        *card_params,
    )
    avg_time_per_card_ms = round(avg_time_raw) if avg_time_raw else 0

    review_forecast = []
    for offset in range(7):
        due_day = today + offset
        forecast_count = _scalar(
            f"SELECT count() FROM cards c WHERE {plain_clause} AND queue IN (1,2,3) AND due=?",
            *plain_params,
            due_day,
        )
        forecast_date = date.today() + timedelta(days=offset)
        review_forecast.append({"date": forecast_date.isoformat(), "count": forecast_count})

    return {
        "dueCount": due_count,
        "overdueCount": overdue_count,
        "newCount": new_count,
        "totalNotes": total_notes,
        "retentionRate": retention_rate,
        "reviewsLast30Days": reviews_count,
        "matureCards": mature_cards,
        "youngCards": young_cards,
        "averageInterval": avg_interval,
        "suspendedCount": suspended_count,
        "leechCount": leech_count,
        "lapseCount": lapse_count,
        "avgTimePerCardMs": avg_time_per_card_ms,
        "reviewForecast": review_forecast,
    }


def _scalar(sql: str, *args) -> int:
    rows = mw.col.db.all(sql, *args)
    return rows[0][0] if rows else 0
