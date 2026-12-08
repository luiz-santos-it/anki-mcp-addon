import time
from datetime import date

import pytest
from tools.insights import get_card_history, get_insights


def _db_seq(col, *sequences):
    """Set col.db.all to return each sequence in order."""
    col.db.all.side_effect = list(sequences)


def _full_seq(due=0, overdue=0, new_=0, rev_eases=(), all_reviews=0,
              card_rows=(), suspended=0, lapse=0, avg_time=0,
              forecast=(0,) * 7):
    """Build the full, fixed-order sequence of col.db.all return values
    that one get_insights() call now makes:
    due, overdue, new, rev_eases(type=1), all_reviews, card_rows,
    suspended, lapse, avg_time, then 7 forecast-day counts.
    (leechCount uses find_notes, not db.all, so it has no slot here.)
    """
    seq = [
        [[due]],
        [[overdue]],
        [[new_]],
        [[e] for e in rev_eases],
        [[all_reviews]],
        list(card_rows),
        [[suspended]],
        [[lapse]],
        [[avg_time]],
    ]
    seq.extend([[c]] for c in forecast)
    return seq


class TestGetInsightsDeckScoped:
    def _setup(self, col, *, deck_id=10, today=100,
               due=0, overdue=0, new_=0, note_count=0,
               rev_eases=(), all_reviews=0,
               card_rows=(), suspended=0, lapse=0, avg_time=0,
               forecast=(0,) * 7):
        col.decks.id.return_value = deck_id
        col.sched.today = today
        col.find_notes.return_value = list(range(note_count))
        _db_seq(
            col,
            *_full_seq(
                due=due, overdue=overdue, new_=new_, rev_eases=rev_eases,
                all_reviews=all_reviews, card_rows=card_rows,
                suspended=suspended, lapse=lapse, avg_time=avg_time,
                forecast=forecast,
            ),
        )

    def test_retention_rate_from_type1_reviews(self, col):
        self._setup(col, rev_eases=(3, 1, 4), all_reviews=3)
        result = get_insights("TestDeck")
        # 2 passed (ease>=2) out of 3 → 67%
        assert result["retentionRate"] == 67
        assert result["reviewsLast30Days"] == 3

    def test_retention_rate_zero_when_no_reviews(self, col):
        self._setup(col, rev_eases=(), all_reviews=0)
        result = get_insights("TestDeck")
        assert result["retentionRate"] == 0

    def test_mature_and_young_card_classification(self, col):
        # mature = ivl >= 21, young = 0 < ivl < 21
        self._setup(col, card_rows=[(30, 2), (10, 2), (0, 2)])
        result = get_insights("TestDeck")
        assert result["matureCards"] == 1
        assert result["youngCards"] == 1

    def test_average_interval_excludes_zero(self, col):
        self._setup(col, card_rows=[(10, 2), (20, 2), (0, 2)])
        result = get_insights("TestDeck")
        assert result["averageInterval"] == 15  # (10+20)/2

    def test_counts_due_overdue_new_notes(self, col):
        self._setup(col, due=2, overdue=1, new_=3, note_count=4)
        result = get_insights("TestDeck")
        assert result["dueCount"] == 2
        assert result["overdueCount"] == 1
        assert result["newCount"] == 3
        assert result["totalNotes"] == 4

    def test_raises_when_deck_not_found(self, col):
        col.decks.id.return_value = None
        with pytest.raises(ValueError, match="not found"):
            get_insights("GhostDeck")

    def test_all_zeros_for_empty_deck(self, col):
        self._setup(col)
        result = get_insights("EmptyDeck")
        assert result["retentionRate"] == 0
        assert result["matureCards"] == 0
        assert result["youngCards"] == 0
        assert result["averageInterval"] == 0

    def test_escapes_embedded_quote_in_deck_name(self, col):
        self._setup(col)
        get_insights('Weird "Deck"')
        col.find_notes.assert_any_call('deck:"Weird \\"Deck\\""')

    def test_includes_suspended_and_leech_counts(self, col):
        self._setup(col, suspended=5)
        result = get_insights("TestDeck")
        assert result["suspendedCount"] == 5
        # leechCount comes from a separate find_notes(... tag:leech) call,
        # not a db.all row; the mocked find_notes return_value (note_count
        # notes) stands in for "however many of those notes are leeches".
        col.find_notes.assert_any_call('deck:"TestDeck" tag:leech')


class TestGetInsightsNoScope:
    def test_collection_wide_uses_no_deck_filter(self, col):
        col.sched.today = 100
        col.find_notes.return_value = []
        _db_seq(col, *_full_seq())

        result = get_insights()  # no deck arg

        assert result["dueCount"] == 0
        col.decks.id.assert_not_called()
        col.find_notes.assert_any_call("")


class TestGetCardHistory:
    def test_returns_revlog_entries_in_order(self, col):
        col.db.all.return_value = [
            (1000, 1, 0, 5000),
            (2000, 3, 1, 3000),
        ]

        result = get_card_history(42)

        col.db.all.assert_called_once_with(
            "SELECT id, ease, ivl, time FROM revlog WHERE cid=? ORDER BY id", 42
        )
        assert result == [
            {"timestamp": 1000, "ease": 1, "interval": 0, "timeMs": 5000},
            {"timestamp": 2000, "ease": 3, "interval": 1, "timeMs": 3000},
        ]

    def test_empty_history(self, col):
        col.db.all.return_value = []
        assert get_card_history(42) == []


class TestGetInsightsExtensions:
    def test_suspended_and_leech_counts_collection_wide(self, col):
        col.sched.today = 100
        col.find_notes.side_effect = [[], [1, 2]]  # note_ids(""), then leech query
        col.db.all.side_effect = _full_seq(suspended=5)

        result = get_insights()

        assert result["suspendedCount"] == 5
        assert result["leechCount"] == 2
        col.find_notes.assert_any_call("tag:leech")

    def test_lapse_count_and_avg_time_per_card(self, col):
        col.sched.today = 100
        col.find_notes.return_value = []
        col.db.all.side_effect = _full_seq(lapse=4, avg_time=1500)

        result = get_insights()

        assert result["lapseCount"] == 4
        assert result["avgTimePerCardMs"] == 1500

    def test_avg_time_per_card_zero_when_no_reviews(self, col):
        col.sched.today = 100
        col.find_notes.return_value = []
        col.db.all.side_effect = _full_seq(avg_time=None)

        result = get_insights()

        assert result["avgTimePerCardMs"] == 0

    def test_review_forecast_has_seven_days_with_counts(self, col):
        col.sched.today = 100
        col.find_notes.return_value = []
        forecast_counts = (1, 2, 3, 4, 5, 6, 7)
        col.db.all.side_effect = _full_seq(forecast=forecast_counts)

        result = get_insights()
        forecast = result["reviewForecast"]

        assert len(forecast) == 7
        assert [f["count"] for f in forecast] == list(forecast_counts)
        assert all({"date", "count"} <= f.keys() for f in forecast)
        assert forecast[0]["date"] == date.today().isoformat()
        # dates strictly increase, one calendar day apart
        parsed = [date.fromisoformat(f["date"]) for f in forecast]
        assert all((b - a).days == 1 for a, b in zip(parsed, parsed[1:]))

    def test_filters_by_tag(self, col):
        col.sched.today = 100
        col.find_notes.return_value = [1, 2]
        col.db.all.side_effect = _full_seq()

        result = get_insights(tag="direito")

        col.find_notes.assert_any_call("tag:direito")
        col.decks.id.assert_not_called()
        assert result["totalNotes"] == 2

    def test_tag_and_deck_intersect_note_ids(self, col):
        col.sched.today = 100
        col.decks.id.return_value = 7
        col.find_notes.side_effect = [
            [1, 2, 3],   # deck query
            [2, 3, 4],   # tag query
            [],          # leech query
        ]
        col.db.all.side_effect = _full_seq()

        result = get_insights(deck="Spanish", tag="direito")

        assert result["totalNotes"] == 2  # intersection {2, 3}

    def test_days_param_changes_cutoff_window(self, col):
        col.sched.today = 100
        col.find_notes.return_value = []
        col.db.all.side_effect = _full_seq()

        before = time.time()
        get_insights(days=7)

        # lapseCount is the 8th db.all call (index 7); its first bound
        # param is the cutoff_ms computed from `days`.
        lapse_call = col.db.all.call_args_list[7]
        cutoff_arg = lapse_call.args[1]
        expected_cutoff = int((before - 7 * 86400) * 1000)
        assert abs(cutoff_arg - expected_cutoff) < 5000
