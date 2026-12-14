import csv
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

KPI_FILE = os.path.join(DATA_DIR, "processed_kpi.csv")
CELLS_FILE = os.path.join(DATA_DIR, "cells.csv")
MAINTENANCE_FILE = os.path.join(DATA_DIR, "maintenance.csv")
OUTPUT_FILE = os.path.join(DATA_DIR, "incidents.csv")

INTERVAL = timedelta(minutes=5)
IST = ZoneInfo("Asia/Kolkata")


def parse_kpi_timestamp(value):
    """Convert a UTC KPI timestamp into a timezone-aware datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_maintenance_timestamp(value):
    """Convert a maintenance timestamp from IST to UTC."""
    ist_time = datetime.strptime(value, "%Y-%m-%d %H:%M")
    ist_time = ist_time.replace(tzinfo=IST)
    return ist_time.astimezone(timezone.utc)


def load_cell_sites():
    """Create a mapping between each cell and its site."""
    cell_sites = {}

    with open(CELLS_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            cell_sites[row["cell_id"]] = row["site_id"]

    return cell_sites


def load_maintenance_windows():
    """Load maintenance windows, converting IST timestamps to UTC."""
    maintenance = defaultdict(list)

    with open(MAINTENANCE_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            site_id = row["site_id"]

            start = parse_maintenance_timestamp(row["start_ist"])
            end = parse_maintenance_timestamp(row["end_ist"])

            maintenance[site_id].append((start, end))

    return maintenance


def detect_cell_outages(cell_sites):
    """
    Detect runs of at least two consecutive five-minute down intervals.

    A missing reading breaks a consecutive run.
    """
    outages_by_site = defaultdict(list)

    current_cell = None
    previous_timestamp = None
    run_start = None
    run_length = 0

    def save_run(cell_id, start, length, last_timestamp):
        if length >= 2:
            site_id = cell_sites[cell_id]

            # The end is exclusive: each KPI reading represents
            # a five-minute interval beginning at its timestamp.
            end = last_timestamp + INTERVAL

            outages_by_site[site_id].append({
                "cell_id": cell_id,
                "start": start,
                "end": end
            })

    with open(KPI_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            cell_id = row["cell_id"]
            timestamp = parse_kpi_timestamp(row["ts"])
            is_down = int(row["avail_sec"]) == 0

            # When the cell changes, finish the previous cell's run.
            if cell_id != current_cell:
                if current_cell is not None and run_length:
                    save_run(
                        current_cell, run_start,
                        run_length, previous_timestamp
                    )

                current_cell = cell_id
                previous_timestamp = None
                run_start = None
                run_length = 0

            consecutive = (
                previous_timestamp is not None
                and timestamp - previous_timestamp == INTERVAL
            )

            # A missing interval or a timestamp gap breaks the run.
            if not consecutive and run_length:
                save_run(
                    cell_id, run_start,
                    run_length, previous_timestamp
                )
                run_start = None
                run_length = 0

            if is_down:
                if run_length == 0:
                    run_start = timestamp

                run_length += 1
            elif run_length:
                save_run(
                    cell_id, run_start,
                    run_length, previous_timestamp
                )
                run_start = None
                run_length = 0

            previous_timestamp = timestamp

    # Finish the final cell's run after reaching EOF.
    if current_cell is not None and run_length:
        save_run(
            current_cell, run_start,
            run_length, previous_timestamp
        )

    return outages_by_site


def merge_site_incidents(outages_by_site):
    """Merge overlapping outages belonging to the same site."""
    merged_incidents = []

    for site_id, outages in outages_by_site.items():
        outages.sort(key=lambda item: item["start"])

        current = None

        for outage in outages:
            if current is None:
                current = {
                    "site_id": site_id,
                    "start": outage["start"],
                    "end": outage["end"],
                    "cells": {outage["cell_id"]}
                }

            elif outage["start"] < current["end"]:
                # These time intervals overlap.
                current["end"] = max(current["end"], outage["end"])
                current["cells"].add(outage["cell_id"])

            else:
                merged_incidents.append(current)

                current = {
                    "site_id": site_id,
                    "start": outage["start"],
                    "end": outage["end"],
                    "cells": {outage["cell_id"]}
                }

        if current is not None:
            merged_incidents.append(current)

    return merged_incidents


def classify_incidents(incidents, maintenance):
    """Classify incidents as planned or unplanned."""
    for incident in incidents:
        site_id = incident["site_id"]

        incident_start = incident["start"]
        incident_end = incident["end"]

        planned = any(
            window_start <= incident_start
            and window_end >= incident_end
            for window_start, window_end in maintenance[site_id]
        )

        incident["classification"] = (
            "planned" if planned else "unplanned"
        )

    return incidents


def save_incidents(incidents):
    """Export merged incidents to a CSV file."""
    fieldnames = [
        "site_id",
        "start_utc",
        "end_utc",
        "duration_minutes",
        "affected_cells",
        "cell_count",
        "classification"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for incident in sorted(
            incidents,
            key=lambda item: (item["start"], item["site_id"])
        ):
            duration = (
                incident["end"] - incident["start"]
            ).total_seconds() / 60

            writer.writerow({
                "site_id": incident["site_id"],
                "start_utc": incident["start"].isoformat(),
                "end_utc": incident["end"].isoformat(),
                "duration_minutes": duration,
                "affected_cells": ";".join(sorted(incident["cells"])),
                "cell_count": len(incident["cells"]),
                "classification": incident["classification"]
            })


def run_incident_detection():
    print("Loading cell and maintenance information...")

    cell_sites = load_cell_sites()
    maintenance = load_maintenance_windows()

    print("Detecting cell-level outages...")
    outages_by_site = detect_cell_outages(cell_sites)

    cell_outage_count = sum(
        len(outages) for outages in outages_by_site.values()
    )

    print("Merging overlapping site incidents...")
    incidents = merge_site_incidents(outages_by_site)

    print("Classifying incidents...")
    incidents = classify_incidents(incidents, maintenance)

    save_incidents(incidents)

    planned_count = sum(
        incident["classification"] == "planned"
        for incident in incidents
    )

    unplanned_count = sum(
        incident["classification"] == "unplanned"
        for incident in incidents
    )

    print("\n========== INCIDENT REPORT ==========")
    print(f"Cell-level outage runs : {cell_outage_count}")
    print(f"Merged site incidents  : {len(incidents)}")
    print(f"Planned incidents      : {planned_count}")
    print(f"Unplanned incidents    : {unplanned_count}")
    print(f"Output file            : {OUTPUT_FILE}")
    print("====================================")


if __name__ == "__main__":
    run_incident_detection()