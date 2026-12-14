
import heapq
from datetime import datetime, timedelta, timezone


class StreamDeduplicator:
    """
    Deduplicates incoming KPI records using:
    - cell_id and timestamp as the unique key
    - highest ingest_seq as the winning record
    - a two-hour event-time watermark
    """

    def __init__(self, lateness_hours=2):
        self.lateness = timedelta(hours=lateness_hours)

        self.max_event_time = None
        self.watermark = None

        # Stores the latest winning record for each key.
        self.buffer = {}

        # Tracks keys so timestamps can be finalized efficiently.
        self.timestamp_heap = []

        self.duplicates = 0
        self.replaced_records = 0
        self.too_late_records = 0
        self.finalized_records = 0

    def process(self, row):
        """
        Accept one incoming row and return records
        that are now safe to finalize.
        """

        event_time = datetime.fromisoformat(
            row["ts"].replace("Z", "+00:00")
        )

        if event_time.tzinfo is None:
            raise ValueError("Timestamp must include a timezone")

        key = (row["cell_id"], event_time)

        # A record older than the existing watermark violates
        # the stated maximum-lateness guarantee.
        if self.watermark is not None and event_time < self.watermark:
            self.too_late_records += 1
            raise ValueError(
                f"Record arrived beyond watermark: {row['ts']}"
            )

        sequence = int(row["ingest_seq"])

        # Update the maximum event time observed.
        if (
            self.max_event_time is None
            or event_time > self.max_event_time
        ):
            self.max_event_time = event_time

        if key in self.buffer:
            self.duplicates += 1

            existing_sequence = int(
                self.buffer[key]["ingest_seq"]
            )

            if sequence > existing_sequence:
                self.buffer[key] = row
                self.replaced_records += 1

        else:
            self.buffer[key] = row
            heapq.heappush(
                self.timestamp_heap,
                (event_time, row["cell_id"])
            )

        # Advance the event-time watermark.
        self.watermark = (
            self.max_event_time - self.lateness
        )

        return self._finalize_safe_records()

    def _finalize_safe_records(self):
        """
        Emit records whose timestamps are at or before
        the current watermark.
        """

        finalized = []

        while self.timestamp_heap:

            event_time, cell_id = self.timestamp_heap[0]

            if event_time >= self.watermark:
                break

            heapq.heappop(self.timestamp_heap)

            key = (cell_id, event_time)

            row = self.buffer.pop(key)

            finalized.append(row)
            self.finalized_records += 1

        return finalized

    def flush(self):
        """
        Finalize remaining records after the input file ends.
        """

        remaining = []

        while self.timestamp_heap:
            event_time, cell_id = heapq.heappop(
                self.timestamp_heap
            )

            key = (cell_id, event_time)

            remaining.append(self.buffer.pop(key))
            self.finalized_records += 1

        return remaining

    def get_stats(self):
        return {
            "duplicates": self.duplicates,
            "replaced_records": self.replaced_records,
            "too_late_records": self.too_late_records,
            "finalized_records": self.finalized_records
        }
