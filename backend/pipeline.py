
import os
from time import perf_counter

from backend.ingestion import read_kpi_file
from backend.deduplication import StreamDeduplicator


def run_pipeline(file_path):

    processor = StreamDeduplicator()

    start_time = perf_counter()
    total_input = 0
    total_output = 0

    for row in read_kpi_file(file_path):
        total_input += 1

        finalized = processor.process(row)
        total_output += len(finalized)

    # Finalize remaining buffered records at end of file.
    remaining = processor.flush()
    total_output += len(remaining)

    elapsed = perf_counter() - start_time

    stats = processor.get_stats()

    print("\n========== PIPELINE REPORT ==========")
    print(f"Input records       : {total_input}")
    print(f"Finalized records   : {total_output}")
    print(f"Duplicates          : {stats['duplicates']}")
    print(f"Replaced records    : {stats['replaced_records']}")
    print(f"Rejected late rows  : {stats['too_late_records']}")
    print(f"Processing time     : {elapsed:.3f} seconds")
    print(f"Throughput          : {total_input / elapsed:.2f} rows/sec")
    print("=====================================")


if __name__ == "__main__":

    base_dir = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )

    csv_path = os.path.join(
        base_dir, "data", "kpi_5min.csv"
    )

    run_pipeline(csv_path)
