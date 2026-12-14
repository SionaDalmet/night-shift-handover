
import unittest

from backend.deduplication import StreamDeduplicator


def make_row(seq, timestamp, cell="MH4471-2"):
    return {
        "ingest_seq": str(seq),
        "ts": timestamp,
        "cell_id": cell,
        "dl_bytes_total": "1000",
        "prb_util": "20",
        "rrc_conn": "10",
        "drop_calls": "0",
        "call_attempts": "5",
        "avail_sec": "300"
    }


class TestDeduplication(unittest.TestCase):

    def test_highest_ingest_seq_wins(self):
        processor = StreamDeduplicator()

        processor.process(make_row(
            101, "2026-12-07T00:00:00Z"
        ))

        processor.process(make_row(
            105, "2026-12-07T00:00:00Z"
        ))

        remaining = processor.flush()

        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["ingest_seq"], "105")

    def test_different_cells_are_preserved(self):
        processor = StreamDeduplicator()

        processor.process(make_row(
            101, "2026-12-07T00:00:00Z", "MH4471-1"
        ))

        processor.process(make_row(
            102, "2026-12-07T00:00:00Z", "MH4471-2"
        ))

        remaining = processor.flush()

        self.assertEqual(len(remaining), 2)

    def test_duplicate_count(self):
        processor = StreamDeduplicator()

        processor.process(make_row(
            101, "2026-12-07T00:00:00Z"
        ))

        processor.process(make_row(
            105, "2026-12-07T00:00:00Z"
        ))

        processor.flush()

        stats = processor.get_stats()

        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(stats["replaced_records"], 1)


    def test_record_at_two_hour_boundary_is_accepted(self):
        processor = StreamDeduplicator()

        processor.process(make_row(
            101, "2026-12-07T00:00:00Z"
        ))

        processor.process(make_row(
            102, "2026-12-07T02:00:00Z"
        ))

        # Exactly two hours late: still permitted.
        processor.process(make_row(
            105, "2026-12-07T00:00:00Z"
        ))

        remaining = processor.flush()

        original = [
            row for row in remaining
            if row["ts"] == "2026-12-07T00:00:00Z"
        ]

        self.assertEqual(len(original), 1)
        self.assertEqual(original[0]["ingest_seq"], "105")

    def test_record_beyond_watermark_is_rejected(self):
        processor = StreamDeduplicator()

        processor.process(make_row(
            101, "2026-12-07T00:00:00Z"
        ))

        processor.process(make_row(
            102, "2026-12-07T02:05:00Z"
        ))

        with self.assertRaises(ValueError):
            processor.process(make_row(
                103, "2026-12-07T00:00:00Z"
            ))

if __name__ == "__main__":
    unittest.main()
