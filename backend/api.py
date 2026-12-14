
import csv
import os
from collections import Counter

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

INCIDENTS_FILE = os.path.join(DATA_DIR, "incidents.csv")
SUSPECTS_FILE = os.path.join(DATA_DIR, "sleeping_cell_suspects.csv")
KPI_FILE = os.path.join(DATA_DIR, "processed_kpi.csv")

app = FastAPI(title="Night Shift Handover API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def read_csv_file(path):
    if not os.path.exists(path):
        raise HTTPException(
            status_code=500,
            detail=f"Required data file not found: {os.path.basename(path)}"
        )

    with open(path, "r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


@app.get("/")
def home():
    return {
        "message": "Night Shift Handover API is running"
    }


@app.get("/api/summary")
def get_summary():
    incidents = read_csv_file(INCIDENTS_FILE)
    suspects = read_csv_file(SUSPECTS_FILE)

    planned = sum(
        row["classification"] == "planned"
        for row in incidents
    )

    unplanned = sum(
        row["classification"] == "unplanned"
        for row in incidents
    )

    return {
        "total_incidents": len(incidents),
        "planned_incidents": planned,
        "unplanned_incidents": unplanned,
        "sleeping_cell_suspects": len(suspects)
    }


@app.get("/api/incidents")
def get_incidents(
    classification: str = Query(default="all")
):
    incidents = read_csv_file(INCIDENTS_FILE)

    if classification not in ["all", "planned", "unplanned"]:
        raise HTTPException(
            status_code=400,
            detail="Classification must be all, planned or unplanned"
        )

    if classification != "all":
        incidents = [
            row for row in incidents
            if row["classification"] == classification
        ]

    return incidents


@app.get("/api/sleeping-cells")
def get_sleeping_cells(
    vendor: str = Query(default="all")
):
    suspects = read_csv_file(SUSPECTS_FILE)

    if vendor != "all":
        suspects = [
            row for row in suspects
            if row["vendor"].upper() == vendor.upper()
        ]

    return suspects



@app.get("/api/heatmap")
def get_heatmap(
    start: str = Query(default=""),
    end: str = Query(default=""),
    vendor: str = Query(default="all"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):
    # Load cell metadata and keep active, non-decommissioned cells.
    cells = read_csv_file(os.path.join(DATA_DIR, "cells.csv"))

    eligible_cells = [
        row for row in cells
        if row["status"].lower() == "active"
        and not row["decommissioned_at"].strip()
        and (
            vendor == "all"
            or row["vendor"].upper() == vendor.upper()
        )
    ]

    eligible_cells.sort(key=lambda row: row["cell_id"])

    total_cells = len(eligible_cells)
    selected_cells = eligible_cells[offset:offset + limit]

    selected_ids = {
        row["cell_id"] for row in selected_cells
    }

    # Store readings only for the selected page of cells.
    cell_readings = {
        cell_id: {} for cell_id in selected_ids
    }

    timestamps = set()

    with open(KPI_FILE, "r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            cell_id = row["cell_id"]

            if cell_id not in selected_ids:
                continue

            timestamp = row["ts"]

            if start and timestamp < start:
                continue

            if end and timestamp > end:
                continue

            avail_sec = int(row["avail_sec"])

            # 1 = available, 0 = down.
            cell_readings[cell_id][timestamp] = (
                0 if avail_sec == 0 else 1
            )

            timestamps.add(timestamp)

    sorted_timestamps = sorted(timestamps)

    # None represents a missing reading, not a down cell.
    matrix = []

    for cell in selected_cells:
        cell_id = cell["cell_id"]

        values = [
            cell_readings[cell_id].get(timestamp)
            for timestamp in sorted_timestamps
        ]

        matrix.append({
            "cell_id": cell_id,
            "site_id": cell["site_id"],
            "vendor": cell["vendor"],
            "values": values
        })

    return {
        "total_cells": total_cells,
        "returned_cells": len(matrix),
        "offset": offset,
        "limit": limit,
        "timestamps": sorted_timestamps,
        "matrix": matrix
    }
