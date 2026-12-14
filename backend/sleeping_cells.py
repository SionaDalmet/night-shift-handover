
import csv
import os
from collections import defaultdict
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

KPI_FILE = os.path.join(DATA_DIR, "processed_kpi.csv")
CELLS_FILE = os.path.join(DATA_DIR, "cells.csv")
OUTPUT_FILE = os.path.join(DATA_DIR, "sleeping_cell_suspects.csv")

INTERVAL = timedelta(minutes=5)
MINIMUM_STREAK = 12


def parse_timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load_cells():
    cells = {}

    with open(CELLS_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            cells[row["cell_id"]] = row

    return cells


def normalize_prb(raw_value, vendor):
    if raw_value is None or not raw_value.strip():
        return None

    value = float(raw_value)

    # CHARLIE reports PRB as a ratio between 0 and 1.
    # ALPHA and BRAVO already report percentages.
    if vendor.upper() == "CHARLIE":
        value *= 100

    return value


def detect_sleeping_cells():
    cells = load_cells()

    evidence = defaultdict(lambda: {
        "zero_traffic_intervals": 0,
        "max_zero_streak": 0,
        "current_zero_streak": 0,
        "current_streak_start": None,
        "max_streak_start": None,
        "max_streak_end": None,
        "zero_rrc_intervals": 0,
        "zero_rrc_during_zero_traffic": 0,
        "counter_restarts": 0,
        "prb_total": 0.0,
        "prb_valid_count": 0,
        "available_intervals": 0
    })

    previous_counter = {}
    previous_timestamp = {}

    with open(KPI_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            cell_id = row["cell_id"]
            timestamp = parse_timestamp(row["ts"])
            current_counter = int(row["dl_bytes_total"])
            avail_sec = int(row["avail_sec"])

            # First reading establishes the counter baseline.
            if cell_id not in previous_counter:
                previous_counter[cell_id] = current_counter
                previous_timestamp[cell_id] = timestamp
                continue

            stats = evidence[cell_id]

            time_is_consecutive = (
                timestamp - previous_timestamp[cell_id] == INTERVAL
            )

            # A missing interval breaks a continuous streak.
            if not time_is_consecutive:
                stats["current_zero_streak"] = 0
                stats["current_streak_start"] = None

            previous_value = previous_counter[cell_id]

            if current_counter < previous_value:
                # Counter restarted.
                traffic = current_counter
                stats["counter_restarts"] += 1
            else:
                traffic = current_counter - previous_value

            if avail_sec > 0:
                stats["available_intervals"] += 1

                if int(row["rrc_conn"]) == 0:
                    stats["zero_rrc_intervals"] += 1

            # Only available intervals can indicate a sleeping cell.
            if traffic == 0 and avail_sec > 0:

                stats["zero_traffic_intervals"] += 1

                if int(row["rrc_conn"]) == 0:
                    stats["zero_rrc_during_zero_traffic"] += 1

                # Track the current consecutive zero-traffic streak.
                if stats["current_zero_streak"] == 0:
                    stats["current_streak_start"] = timestamp

                stats["current_zero_streak"] += 1

                # Save the longest streak and its timestamps.
                if stats["current_zero_streak"] > stats["max_zero_streak"]:
                    stats["max_zero_streak"] = stats["current_zero_streak"]
                    stats["max_streak_start"] = (
                        stats["current_streak_start"]
                    )
                    stats["max_streak_end"] = timestamp

                # Collect PRB values only for zero-traffic intervals.
                vendor = cells.get(cell_id, {}).get("vendor", "")
                prb = normalize_prb(row["prb_util"], vendor)

                if prb is not None:
                    stats["prb_total"] += prb
                    stats["prb_valid_count"] += 1

            else:
                stats["current_zero_streak"] = 0
                stats["current_streak_start"] = None

            previous_counter[cell_id] = current_counter
            previous_timestamp[cell_id] = timestamp

    suspects = []

    for cell_id, stats in evidence.items():
        cell = cells.get(cell_id)

        if not cell:
            continue

        # Exclude inactive and decommissioned cells.
        if cell.get("status", "").lower() != "active":
            continue

        if cell.get("decommissioned_at", "").strip():
            continue

        if stats["max_zero_streak"] < MINIMUM_STREAK:
            continue

        available = stats["available_intervals"]
        zero_traffic = stats["zero_traffic_intervals"]
        zero_rrc = stats["zero_rrc_intervals"]

        average_prb = (
            stats["prb_total"] / stats["prb_valid_count"]
            if stats["prb_valid_count"] > 0 else None
        )

        zero_traffic_percentage = (
            (zero_traffic / available) * 100
            if available else 0
        )

        zero_rrc_percentage = (
            (zero_rrc / available) * 100
            if available else 0
        )

        suspects.append({
            "cell_id": cell_id,
            "site_id": cell.get("site_id", ""),
            "vendor": cell.get("vendor", ""),
            "status": cell.get("status", ""),
            "zero_traffic_intervals": zero_traffic,
            "zero_traffic_percentage": round(
                zero_traffic_percentage, 2
            ),
            "max_zero_streak": stats["max_zero_streak"],
            "streak_start": (
                stats["max_streak_start"].isoformat()
                if stats["max_streak_start"] else ""
            ),
            "streak_end": (
                stats["max_streak_end"].isoformat()
                if stats["max_streak_end"] else ""
            ),
            "zero_rrc_intervals": zero_rrc,
            "zero_rrc_percentage": round(
                zero_rrc_percentage, 2
            ),
            "zero_rrc_during_zero_traffic": (
                stats["zero_rrc_during_zero_traffic"]
            ),
            "counter_restarts": stats["counter_restarts"],
            "average_prb_util": (
                round(average_prb, 2)
                if average_prb is not None else ""
            ),
            "valid_prb_readings": stats["prb_valid_count"],
            "available_intervals": available
        })

    suspects.sort(
        key=lambda item: (
            -item["max_zero_streak"],
            -item["zero_traffic_intervals"]
        )
    )

    return suspects


def save_suspects(suspects):
    fieldnames = [
        "cell_id",
        "site_id",
        "vendor",
        "status",
        "zero_traffic_intervals",
        "zero_traffic_percentage",
        "max_zero_streak",
        "streak_start",
        "streak_end",
        "zero_rrc_intervals",
        "zero_rrc_percentage",
        "zero_rrc_during_zero_traffic",
        "counter_restarts",
        "average_prb_util",
        "valid_prb_readings",
        "available_intervals"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(suspects)


def run_sleeping_cell_detection():
    print("Analysing traffic patterns for sleeping cells...")

    suspects = detect_sleeping_cells()
    save_suspects(suspects)

    print("\n========== SLEEPING CELL REPORT ==========")
    print(f"Suspected sleeping cells : {len(suspects)}")

    for suspect in suspects[:10]:
        print(
            f"{suspect['cell_id']} | "
            f"Streak: {suspect['max_zero_streak']} intervals | "
            f"Zero traffic: {suspect['zero_traffic_percentage']}% | "
            f"Zero RRC: {suspect['zero_rrc_percentage']}% | "
            f"Counter restarts: {suspect['counter_restarts']} | "
            f"Average PRB: {suspect['average_prb_util']}"
        )

    print(f"\nOutput file: {OUTPUT_FILE}")
    print("==========================================")


if __name__ == "__main__":
    run_sleeping_cell_detection()
