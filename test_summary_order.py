"""Exercise the generated summary tool with formatted MeetStream responses."""
import unittest

from test_relevance import BOT, trigger, upstream


def summarize(rows):
    with upstream([("GET", f"/bots/{BOT}/get_transcript", None, 200, rows)]):
        return trigger("get_meeting_summary", {"bot_id": BOT})["result"]


def word(text, at):
    return {"text": text, "start_timestamp": {"relative": at}}


class SummaryOrder(unittest.TestCase):
    def test_interleaved_participant_rows_use_sentence_starts(self):
        result = summarize([
            {"participant": {"name": "Ari"}, "words": [
                word("We", 2), word("agreed.", 2.5), word("I will send an update.", 30)]},
            {"participant": {"name": "Dee"}, "words": [word("I approved it.", 12)]},
        ])
        self.assertEqual(result["summary"], "Ari: We agreed.\nDee: I approved it.\nAri: I will send an update.")
        self.assertEqual([h["speaker"] for h in result["highlights"]], ["Ari", "Dee", "Ari"])
        self.assertEqual(result["excerpt_order"], "timestamp")

    def test_segment_starts_sort_stably_including_zero(self):
        result = summarize([
            {"speaker": "Later", "transcript": "Last.", "start_time": 6},
            {"speaker": "First", "transcript": "Hello.", "start_time": 0},
            {"speaker": "Tie", "transcript": "Hi.", "start_time": 0},
        ])
        self.assertEqual(result["summary"], "First: Hello.\nTie: Hi.\nLater: Last.")
        self.assertEqual(result["excerpt_order"], "timestamp")

    def test_missing_or_invalid_start_preserves_source_order_and_text(self):
        for start in (None, False, -1, float("nan"), float("inf"), "3", {"absolute": 3}):
            with self.subTest(start=start):
                result = summarize([
                    {"speaker": "Late", "transcript": "Last.", "start_time": 10},
                    {"speaker": "Unknown", "transcript": "Untimed.", "start_time": start},
                    {"speaker": "Early", "transcript": "First.", "start_time": 1},
                ])
                self.assertEqual(result["summary"], "Late: Last.\nUnknown: Untimed.\nEarly: First.")
                self.assertEqual(result["excerpt_order"], "source")

    def test_second_sentence_in_same_chunk_does_not_inherit_first_timestamp(self):
        result = summarize([
            {"participant": {"name": "Ari"}, "words": [word("First. Also later.", 2)]},
            {"participant": {"name": "Dee"}, "words": [word("Middle.", 12)]},
        ])
        self.assertEqual(result["excerpt_order"], "source")
        self.assertEqual([h["text"] for h in result["highlights"]], ["First.", "Also later.", "Middle."])

    def test_skipped_first_run_does_not_rule_out_later_runs(self):
        with upstream([("GET", f"/bots/{BOT}/get_transcript", None, 202, {"transcript_status": "Skipped"})]):
            result = trigger("get_meeting_summary", {"bot_id": BOT})["result"]
        self.assertEqual(result["code"], "transcript_skipped")
        self.assertIn("first", result["message"].lower())
        self.assertNotIn("this meeting has no transcript", result["message"].lower())
