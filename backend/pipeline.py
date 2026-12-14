
import csv
import hashlib
import json
import os
import sqlite3
import multiprocessing as mp

from time import perf_counter
from datetime import datetime, timedelta

from backend.ingestion import read_kpi_file


QUEUE_SIZE = 2000
BATCH_SIZE = 5000
LATENESS_WINDOW = timedelta(hours=2)


def get_worker_id(cell_id, worker_count):
    """
    Route the same cell to the same worker.
    This ensures all duplicate records for a cell
    are handled by one worker.
    """
    digest = hashlib.sha256(
        cell_id.encode("utf-8")
    ).digest()

    return int.from_bytes(digest[:8], "big") % worker_count


def worker_process(worker_id, input_queue, stats_queue, database_path):
    """
    Process records using an independent SQLite database.
    Deduplicate records using cell_id, timestamp and ingest_seq.
    """

    if os.path.exists(database_path):
        os.remove(database_path)

    connection = sqlite3.connect(database_path)
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE readings (
            cell_id TEXT NOT NULL,
            ts TEXT NOT NULL,
            ingest_seq INTEGER NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (cell_id, ts)
        )
    """)

    total = 0
    duplicates = 0
    replaced = 0

    try:
        while True:

            row = input_queue.get()

            if row is None:
                break

            total += 1

            cell_id = row["cell_id"]
            timestamp = row["ts"]
            sequence = int(row["ingest_seq"])

            cursor.execute("""
                SELECT ingest_seq
                FROM readings
                WHERE cell_id = ? AND ts = ?
            """, (cell_id, timestamp))

            existing = cursor.fetchone()

            if existing is not None:

                duplicates += 1

                # Keep only the record with the highest ingest_seq.
                if sequence > existing[0]:
                    replaced += 1
                else:
                    continue

            cursor.execute("""
                INSERT INTO readings (
                    cell_id, ts, ingest_seq, payload
                )
                VALUES (?, ?, ?, ?)

                ON CONFLICT(cell_id, ts)
                DO UPDATE SET
                    ingest_seq = excluded.ingest_seq,
                    payload = excluded.payload
                WHERE excluded.ingest_seq > readings.ingest_seq
            """, (
                cell_id,
                timestamp,
                sequence,
                json.dumps(row)
            ))

            if total % BATCH_SIZE == 0:
                connection.commit()

        connection.commit()

        stats_queue.put({
            "worker_id": worker_id,
            "total": total,
            "duplicates": duplicates,
            "replaced": replaced
        })

    finally:
        connection.close()


def merge_worker_databases(
    worker_databases,
    output_path,
    master_path
):
    """
    Merge all worker databases into one master database.
    Export the final records in cell and timestamp order.
    """

    if os.path.exists(master_path):
        os.remove(master_path)

    connection = sqlite3.connect(master_path)
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE readings (
            cell_id TEXT NOT NULL,
            ts TEXT NOT NULL,
            ingest_seq INTEGER NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (cell_id, ts)
        )
    """)

    for index, database_path in enumerate(worker_databases):

        alias = f"worker_{index}"

        cursor.execute(
            f"ATTACH DATABASE ? AS {alias}",
            (database_path,)
        )

        cursor.execute(f"""
            INSERT INTO main.readings
            SELECT cell_id, ts, ingest_seq, payload
            FROM {alias}.readings
        """)

        connection.commit()
        cursor.execute(f"DETACH DATABASE {alias}")

    connection.commit()

    fieldnames = [
        "ingest_seq",
        "ts",
        "cell_id",
        "dl_bytes_total",
        "prb_util",
        "rrc_conn",
        "drop_calls",
        "call_attempts",
        "avail_sec"
    ]

    output_count = 0

    cursor.execute("""
        SELECT payload
        FROM readings
        ORDER BY cell_id, ts
    """)

    with open(
        output_path,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()

        for (payload,) in cursor:
            writer.writerow(json.loads(payload))
            output_count += 1

    connection.close()

    return output_count


def run_pipeline(
    input_path,
    output_path,
    database_path,
    workers=4
):

    if workers < 1:
        raise ValueError("Worker count must be at least 1.")

    start_time = perf_counter()

    base_dir = os.path.dirname(database_path)

    worker_databases = [
        os.path.join(
            base_dir,
            f"staging_worker_{index}.sqlite"
        )
        for index in range(workers)
    ]

    context = mp.get_context("spawn")

    queues = [
        context.Queue(maxsize=QUEUE_SIZE)
        for _ in range(workers)
    ]

    stats_queue = context.Queue()
    processes = []

    print(f"Starting ingestion with {workers} workers...")

    # Start all worker processes.
    for index in range(workers):

        process = context.Process(
            target=worker_process,
            args=(
                index,
                queues[index],
                stats_queue,
                worker_databases[index]
            )
        )

        process.start()
        processes.append(process)

    total_input = 0
    max_event_time = None
    too_late_records = 0
    max_observed_lateness = 0.0

    try:

        print("Reading KPI records row by row...")

        # Stream the CSV one record at a time.
        for row in read_kpi_file(input_path):

            total_input += 1

            # Parse the event timestamp.
            event_time = datetime.fromisoformat(
                row["ts"].replace("Z", "+00:00")
            )

            # Check the record against the two-hour watermark.
            if max_event_time is not None:

                observed_lateness = (
                    max_event_time - event_time
                ).total_seconds()

                max_observed_lateness = max(
                    max_observed_lateness,
                    observed_lateness
                )

                watermark = max_event_time - LATENESS_WINDOW

                # Reject records older than the allowed window.
                if event_time < watermark:
                    too_late_records += 1
                    continue

            # Update the maximum event timestamp.
            if (
                max_event_time is None
                or event_time > max_event_time
            ):
                max_event_time = event_time

            # Route each cell consistently to one worker.
            worker_id = get_worker_id(
                row["cell_id"],
                workers
            )

            queues[worker_id].put(row)

            if total_input % 25000 == 0:
                print(f"Rows submitted: {total_input}")

        # Tell every worker that ingestion is complete.
        for input_queue in queues:
            input_queue.put(None)

    except Exception:

        for process in processes:
            if process.is_alive():
                process.terminate()

        raise

    finally:

        for process in processes:
            process.join()

    # Check whether any worker failed.
    failed_workers = [
        index
        for index, process in enumerate(processes)
        if process.exitcode != 0
    ]

    if failed_workers:
        raise RuntimeError(
            f"Worker processes failed: {failed_workers}"
        )

    # Collect statistics from all workers.
    worker_stats = []

    for _ in range(workers):
        worker_stats.append(
            stats_queue.get(timeout=30)
        )

    worker_duplicates = sum(
        item["duplicates"]
        for item in worker_stats
    )

    worker_replaced = sum(
        item["replaced"]
        for item in worker_stats
    )

    print("\nWorker processing summary:")

    for item in sorted(
        worker_stats,
        key=lambda x: x["worker_id"]
    ):

        print(
            f"Worker {item['worker_id']}: "
            f"{item['total']} records, "
            f"{item['duplicates']} duplicates, "
            f"{item['replaced']} replacements"
        )

    print("\nMerging worker databases...")

    output_count = merge_worker_databases(
        worker_databases,
        output_path,
        database_path
    )

    elapsed = perf_counter() - start_time

    print("\n========== PIPELINE REPORT ==========")
    print(f"Workers used        : {workers}")
    print(f"Input records       : {total_input}")
    print(f"Late records rejected: {too_late_records}")
    print(
        f"Max observed lateness: "
        f"{max_observed_lateness / 3600:.4f} hours"
    )
    print("Lateness window     : 2 hours")
    print(f"Finalized records   : {output_count}")
    print(f"Duplicates          : {worker_duplicates}")
    print(f"Replaced records    : {worker_replaced}")
    print(f"Processing time     : {elapsed:.3f} seconds")
    print(
        f"Throughput          : "
        f"{total_input / elapsed:.2f} rows/sec"
    )
    print(f"Output file         : {output_path}")
    print("=====================================")

    for input_queue in queues:
        input_queue.close()

    stats_queue.close()


if __name__ == "__main__":

    base_dir = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )

    data_dir = os.path.join(base_dir, "data")

    input_path = os.path.join(
        data_dir,
        "kpi_5min.csv"
    )

    output_path = os.path.join(
        data_dir,
        "processed_kpi.csv"
    )

    database_path = os.path.join(
        data_dir,
        "staging.sqlite"
    )

    run_pipeline(
        input_path,
        output_path,
        database_path,
        workers=4
    )
