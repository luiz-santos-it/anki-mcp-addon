import time
from datetime import date, timedelta

from aqt import mw

from .search import quote_deck


def get_insights(deck: str = None, tag: str = None, days: int = 30) -> dict:
    cutoff_ms = int((time.time() - days * 86400) * 1000)
    today = mw.col.sched.today

    if deck and mw.col.decks.id(deck, create=False) is None:
        raise ValueError(f"Deck '{deck}' not found")

    # Card-level scope via find_cards("deck:..."), not a raw c.did equality:
    # Anki's deck: search already walks subdecks, so a parent-deck query
    # includes cards filed in its children instead of zeroing them out.
    deck_card_ids = set(mw.col.find_cards(f"deck:{quote_deck(deck)}")) if deck else None
    tag_note_ids = set(mw.col.find_notes(f"tag:{tag}")) if tag else None

    clauses = []
    card_params = []
    if deck_card_ids is not None:
        if deck_card_ids:
            clauses.append(f"c.id IN ({','.join('?' for _ in deck_card_ids)})")
            card_params.extend(deck_card_ids)
        else:
            clauses.append("1=0")
    if tag_note_ids is not None:
        if tag_note_ids:
            clauses.append(f"c.nid IN ({','.join('?' for _ in tag_note_ids)})")
            card_params.extend(tag_note_ids)
        else:
            clauses.append("1=0")
    card_clause = " AND ".join(clauses) if clauses else "1=1"

    deck_note_ids = set(mw.col.find_notes(f"deck:{quote_deck(deck)}")) if deck else None
    if deck_note_ids is not None and tag_note_ids is not None:
        note_ids = deck_note_ids & tag_note_ids
    elif tag_note_ids is not None:
        note_ids = tag_note_ids
    elif deck_note_ids is not None:
        note_ids = deck_note_ids
    else:
        note_ids = set(mw.col.find_notes(""))
    total_notes = len(note_ids)

    due_count = _scalar(
        f"SELECT count() FROM cards c WHERE {card_clause} AND queue=2 AND due<=?",
        *card_params,
        today,
    )
    overdue_count = _scalar(
        f"SELECT count() FROM cards c WHERE {card_clause} AND queue=2 AND due<?",
        *card_params,
        today,
    )
    new_count = _scalar(
        f"SELECT count() FROM cards c WHERE {card_clause} AND queue=0",
        *card_params,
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
        f"SELECT ivl, queue FROM cards c WHERE {card_clause} AND queue=2",
        *card_params,
    )

    mature_cards = sum(1 for ivl, _ in card_rows if ivl >= 21)
    young_cards = sum(1 for ivl, _ in card_rows if 0 < ivl < 21)
    intervals = [ivl for ivl, _ in card_rows if ivl > 0]
    avg_interval = round(sum(intervals) / len(intervals)) if intervals else 0

    suspended_count = _scalar(
        f"SELECT count() FROM cards c WHERE {card_clause} AND queue=-1",
        *card_params,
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
            f"SELECT count() FROM cards c WHERE {card_clause} AND queue IN (1,2,3) AND due=?",
            *card_params,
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


def get_card_history(card_id: int) -> list:
    rows = mw.col.db.all(
        "SELECT id, ease, ivl, time FROM revlog WHERE cid=? ORDER BY id",
        card_id,
    )
    return [
        {"timestamp": ts, "ease": ease, "interval": ivl, "timeMs": time_ms}
        for ts, ease, ivl, time_ms in rows
    ]


def _scalar(sql: str, *args) -> int:
    rows = mw.col.db.all(sql, *args)
    return rows[0][0] if rows else 0
