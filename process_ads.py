#!/usr/bin/env python3
"""
Ad Data Aggregator CLI
Processes large CSV files (~1GB) with streaming to aggregate ad metrics by campaign_id.
Outputs Top-10 lists by CTR (Click-Through Rate) and CPA (Cost Per Acquisition).

Usage:
    python process_ads.py --input path/to/ad_data.csv --output path/to/output_dir
"""

import argparse
import csv
import logging
import os
import sys
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


CHUNK_SIZE = 65_536
REQUIRED_COLUMNS = {"campaign_id", "impressions", "clicks", "spend", "conversions"}
TOP_N = 10

def new_campaign():
    """Return a fresh aggregation bucket for one campaign."""
    return {
        "impressions": 0,
        "clicks": 0,
        "spend": Decimal("0"),
        "conversions": 0,
        "bad_rows": 0,
    }



def stream_aggregate(input_path: Path) -> dict:
    """
    Read the CSV line-by-line (no full load into memory).
    Returns a dict: campaign_id → aggregated totals.
    """
    campaigns = defaultdict(new_campaign)
    total_rows = 0
    skipped_rows = 0

    with open(input_path, "r", encoding="utf-8", newline="", buffering=CHUNK_SIZE) as fh:
        reader = csv.DictReader(fh)

    
        if not reader.fieldnames:
            log.error("CSV file appears to be empty or has no header.")
            sys.exit(1)

        header_set = {col.strip().lower() for col in reader.fieldnames}
        missing = REQUIRED_COLUMNS - header_set
        if missing:
            log.error("CSV is missing required columns: %s", missing)
            sys.exit(1)

        # Normalise fieldnames so we can access them case-insensitively
        reader.fieldnames = [f.strip().lower() for f in reader.fieldnames]

    
        log.info("Streaming %s …", input_path)
        report_every = 1_000_000

        for row in reader:
            total_rows += 1

            if total_rows % report_every == 0:
                log.info("  Processed %s M rows …", total_rows // 1_000_000)

        
            cid = row.get("campaign_id", "").strip()
            if not cid:
                skipped_rows += 1
                continue

            try:
                impressions = int(row["impressions"])
                clicks      = int(row["clicks"])
                spend       = Decimal(row["spend"])
                conversions = int(row["conversions"])
            except (ValueError, KeyError, InvalidOperation):
                skipped_rows += 1
                campaigns[cid]["bad_rows"] += 1
                continue

            # Sanity guards (no negative metrics)
            if impressions < 0 or clicks < 0 or conversions < 0 or spend < 0:
                skipped_rows += 1
                campaigns[cid]["bad_rows"] += 1
                continue

        
            bucket = campaigns[cid]
            bucket["impressions"] += impressions
            bucket["clicks"]      += clicks
            bucket["spend"]       += spend
            bucket["conversions"] += conversions

    log.info("Done. Total rows: %d | Skipped: %d | Campaigns: %d",
             total_rows, skipped_rows, len(campaigns))
    return campaigns



def calculate_metrics(campaigns: dict) -> list[dict]:
    """
    Compute CTR and CPA for every campaign.
    CTR  = clicks / impressions         (0 if impressions == 0)
    CPA  = spend / conversions          (None if conversions == 0)
    """
    results = []

    for cid, b in campaigns.items():
        ctr = (b["clicks"] / b["impressions"]) if b["impressions"] > 0 else 0.0
        cpa = (float(b["spend"]) / b["conversions"]) if b["conversions"] > 0 else None

        results.append({
            "campaign_id":  cid,
            "impressions":  b["impressions"],
            "clicks":       b["clicks"],
            "spend":        round(float(b["spend"]), 6),
            "conversions":  b["conversions"],
            "ctr":          round(ctr, 8),
            "cpa":          round(cpa, 6) if cpa is not None else None,
        })

    return results



def top_by_ctr(results: list[dict], n: int = TOP_N) -> list[dict]:
    """Return the Top-N campaigns by CTR (descending)."""
    return sorted(results, key=lambda r: r["ctr"], reverse=True)[:n]


def top_by_cpa(results: list[dict], n: int = TOP_N) -> list[dict]:
    """
    Return the Top-N campaigns by CPA ascending (lowest CPA = most efficient).
    Campaigns with zero conversions (CPA = None) are excluded.
    """
    valid = [r for r in results if r["cpa"] is not None]
    return sorted(valid, key=lambda r: r["cpa"])[:n]



CTR_FIELDNAMES = ["campaign_id", "impressions", "clicks", "ctr"]
CPA_FIELDNAMES = ["campaign_id", "spend", "conversions", "cpa"]


def write_csv(rows: list[dict], fieldnames: list[str], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    log.info("Written → %s (%d rows)", path, len(rows))



def parse_args():
    parser = argparse.ArgumentParser(
        description="Aggregate ad metrics from a large CSV and produce Top-10 CTR/CPA reports.",
    )
    parser.add_argument(
        "--input", "-i",
        required=True,
        metavar="FILE",
        help="Path to the input CSV file (e.g. ad_data.csv)",
    )
    parser.add_argument(
        "--output", "-o",
        required=True,
        metavar="DIR",
        help="Directory where top10_ctr.csv and top10_cpa.csv will be written",
    )
    parser.add_argument(
        "--top", "-n",
        type=int,
        default=TOP_N,
        metavar="N",
        help=f"How many top entries to emit (default: {TOP_N})",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    input_path  = Path(args.input).resolve()
    output_dir  = Path(args.output).resolve()


    if not input_path.exists():
        log.error("Input file not found: %s", input_path)
        sys.exit(1)
    if not input_path.is_file():
        log.error("Input path is not a file: %s", input_path)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)


    t0 = time.perf_counter()

    campaigns = stream_aggregate(input_path)

    if not campaigns:
        log.error("No valid campaign data found in the file.")
        sys.exit(1)

    metrics = calculate_metrics(campaigns)

    ctr_top = top_by_ctr(metrics, args.top)
    cpa_top = top_by_cpa(metrics, args.top)

    write_csv(ctr_top, CTR_FIELDNAMES, output_dir / "top10_ctr.csv")
    write_csv(cpa_top, CPA_FIELDNAMES, output_dir / "top10_cpa.csv")

    elapsed = time.perf_counter() - t0
    log.info("Finished in %.2f seconds.", elapsed)


if __name__ == "__main__":
    main()
