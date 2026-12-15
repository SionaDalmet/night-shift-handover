# NightWatch – Night Shift Handover

A telecom network monitoring and analytics system that processes 5-minute cell-level KPI data to identify network incidents, analyze traffic, detect potential sleeping cells, and visualize network performance through a web dashboard.

## Overview

NightWatch processes telecom KPI records from a CSV file and provides insights into network availability and performance.

The system includes:
- Row-by-row CSV ingestion.
- Multi-worker data processing.
- Duplicate detection using cell ID, timestamp, and ingestion sequence.
- Traffic calculation with counter-reset handling.
- Network outage and incident detection.
- Maintenance-window-based incident classification.
- Sleeping cell identification with supporting evidence.
- REST APIs for accessing processed data.
- A React dashboard with incident summaries, sleeping cell suspects, and a cell-by-time heatmap.

## Tech Stack

**Backend:** Python, FastAPI, Pandas, SQLite  
**Frontend:** React, Vite, CSS  
**Data Processing:** Multiprocessing, CSV streaming, event-time deduplication  
**API Documentation:** FastAPI Swagger UI

## Project Structure

```text
night-shift-handover/
│
├── backend/
│   ├── api.py
│   ├── ingestion.py
│   ├── pipeline.py
│   ├── deduplication.py
│   ├── traffic.py
│   ├── incidents.py
│   └── sleeping_cells.py
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── App.css
│   │   └── index.css
│   ├── package.json
│   └── index.html
│
├── data/
│   ├── kpi_5min.csv
│   ├── cells.csv
│   └── maintenance.csv
│
├── tests/
│   └── test_deduplication.py
│
├── .gitignore
└── README.md
```

## Setup and Installation

### 1. Clone the repository

```bash
git clone https://github.com/SionaDalmet/night-shift-handover.git
cd night-shift-handover
```

### 2. Set up the Python environment

```bash
python3 -m venv venv
source venv/bin/activate
```

Install the required backend dependencies:

```bash
pip install -r requirements.txt
```

### 3. Run the data processing pipeline

From the project root:

```bash
python3 -m backend.pipeline
```

The pipeline processes the input KPI records and generates the processed output used by the backend.

### 4. Start the backend

```bash
python3 -m uvicorn backend.api:app --reload
```

Backend: `http://127.0.0.1:8000`

API documentation: `http://127.0.0.1:8000/docs`

### 5. Start the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

## Main Features

### 1. Data Ingestion and Processing
- Reads KPI records incrementally from the CSV file.
- Uses multiple worker processes for parallel processing.
- Handles duplicate cell-interval records by retaining the record with the highest `ingest_seq`.
- Uses SQLite for disk-backed intermediate processing.

### 2. Traffic Analysis
- Calculates traffic using differences in the cumulative `dl_bytes_total` counter.
- Handles counter resets.
- Converts traffic measurements into GB.

### 3. Incident Detection
- Identifies consecutive cell downtime intervals.
- Merges overlapping incidents at the site level.
- Classifies incidents as planned or unplanned based on maintenance windows.

### 4. Sleeping Cell Detection
- Identifies cells showing prolonged periods of zero traffic and zero RRC connections.
- Provides supporting evidence such as zero-traffic intervals and maximum streak duration.

### 5. Dashboard and APIs
- Displays incident summaries and classifications.
- Lists suspected sleeping cells.
- Provides a cell-by-time network availability heatmap.
- Exposes processed information through FastAPI endpoints.

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /api/summary` | Returns overall monitoring statistics. |
| `GET /api/incidents` | Returns incidents, with optional classification filtering. |
| `GET /api/sleeping-cells` | Returns suspected sleeping cells, with optional vendor filtering. |
| `GET /api/heatmap` | Returns cell availability data over selected time intervals. |

## Testing

Run the deduplication unit tests from the project root:

```bash
python3 -m unittest tests.test_deduplication
```

## Implementation Notes

NightWatch currently processes a finite CSV dataset through a multi-worker pipeline. It provides APIs and a dashboard for viewing the processed results. It is not connected to a continuously running live telecom data feed.

The standalone watermark-based deduplication component is implemented and tested, but its watermark-based finalization is not fully integrated into the main multi-worker pipeline.

---

**Developed as part of the DigiPlus IT technical assessment.**
