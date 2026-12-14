
import csv
from collections import defaultdict


def calculate_traffic(input_path):
    """
    Calculate traffic from cumulative DL byte counters.

    R3:
    - First reading of each cell = 0 traffic.
    - Increasing counter = current - previous.
    - Decreasing counter = restart; traffic = current.
    """

    previous_counters = defaultdict(lambda: None)

    total_traffic_bytes = 0
    restart_count = 0
    first_reading_count = 0
    records_processed = 0

    with open(input_path, "r", newline="", encoding="utf-8") as file:

        reader = csv.DictReader(file)

        for row in reader:

            cell_id = row["cell_id"]
            current_counter = int(row["dl_bytes_total"])

            previous_counter = previous_counters[cell_id]

            if previous_counter is None:

                traffic = 0
                first_reading_count += 1

            elif current_counter >= previous_counter:

                traffic = current_counter - previous_counter

            else:

                traffic = current_counter
                restart_count += 1

            total_traffic_bytes += traffic

            previous_counters[cell_id] = current_counter

            records_processed += 1

    total_traffic_gb = total_traffic_bytes / 1_000_000_000

    print("\n========== TRAFFIC REPORT ==========")
    print(f"Records processed  : {records_processed}")
    print(f"Unique cells       : {len(previous_counters)}")
    print(f"First readings     : {first_reading_count}")
    print(f"Counter restarts   : {restart_count}")
    print(f"Total traffic (GB) : {total_traffic_gb:.6f}")
    print("====================================")

    return {
        "records_processed": records_processed,
        "unique_cells": len(previous_counters),
        "first_readings": first_reading_count,
        "counter_restarts": restart_count,
        "total_traffic_bytes": total_traffic_bytes,
        "total_traffic_gb": total_traffic_gb
    }


if __name__ == "__main__":

    import os

    base_dir = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )

    input_path = os.path.join(
        base_dir, "data", "processed_kpi.csv"
    )

    calculate_traffic(input_path)
