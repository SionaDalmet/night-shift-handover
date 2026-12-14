
import csv
import os
from collections import Counter


# Required columns in the KPI dataset
REQUIRED_COLUMNS = {
    "ingest_seq",
    "ts",
    "cell_id",
    "dl_bytes_total",
    "prb_util",
    "rrc_conn",
    "drop_calls",
    "call_attempts",
    "avail_sec"
}


def read_kpi_file(file_path):
    """
    Read the KPI CSV file one row at a time.
    This avoids loading the complete dataset into memory.
    """

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        # Validate CSV headers
        if not reader.fieldnames:
            raise ValueError("The CSV file is empty or has no header.")

        missing_columns = REQUIRED_COLUMNS - set(reader.fieldnames)

        if missing_columns:
            raise ValueError(
                f"Missing required columns: {missing_columns}"
            )

        # Stream records one at a time
        for row in reader:
            yield row


def inspect_kpi_file(file_path):
    """
    Perform an initial inspection of the incoming data.
    """

    total_rows = 0
    invalid_rows = 0
    cell_counts = Counter()

    for row in read_kpi_file(file_path):

        total_rows += 1

        try:
            int(row["ingest_seq"])
            int(row["dl_bytes_total"])
            int(row["avail_sec"])

            if not row["ts"] or not row["cell_id"]:
                raise ValueError("Missing timestamp or cell ID")

            cell_counts[row["cell_id"]] += 1

        except (ValueError, TypeError):
            invalid_rows += 1

    print("\n========== KPI INGESTION REPORT ==========")
    print(f"Total records processed : {total_rows}")
    print(f"Valid records            : {total_rows - invalid_rows}")
    print(f"Invalid records          : {invalid_rows}")
    print(f"Unique cells             : {len(cell_counts)}")
    print("==========================================\n")

    return total_rows, invalid_rows


if __name__ == "__main__":

    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    file_path = os.path.join(
        BASE_DIR, "data", "kpi_5min.csv"
    )

    inspect_kpi_file(file_path)
