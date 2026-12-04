"""Collect a dated snapshot of the USGS weekly list through its browser interface."""

import argparse
import csv
import hashlib
import json
import logging
import math
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = "https://earthquake.usgs.gov/earthquakes/map/?range=week&magnitude=all&timeZone=utc"
FIELDS = ["fingerprint", "observed_utc", "place", "magnitude", "depth_km"]
LOG = logging.getLogger(__name__)


def save_text(path, write):
    """Publish a file only after the writer completes successfully."""
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent,
                            suffix=".tmp", delete=False) as temp:
        staging = Path(temp.name)
        try:
            write(temp)
        except BaseException:
            temp.close()
            staging.unlink(missing_ok=True)
            raise
    staging.replace(path)


def scrape(folder, target=500):
    snapshots = []
    seen = set()
    read_cards = """cards => cards.map(c => ['.callout','.header','.time','.aside']
        .map(s => c.querySelector(s)?.textContent.trim() || ''))"""
    with sync_playwright() as playwright:
        channel = os.getenv("BROWSER_CHANNEL") or ("msedge" if sys.platform == "win32" else None)
        browser = playwright.chromium.launch(channel=channel)
        page = browser.new_page(viewport={"width": 1280, "height": 800}, timezone_id="UTC")
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        cards = page.locator(".event-item")
        cards.first.wait_for(timeout=90000)
        scroll = page.locator(".list-scroll")
        for batch in range(1, 301):
            rows = cards.evaluate_all(read_cards)
            snapshots.extend(rows)
            seen.update(tuple(row) for row in rows)
            if len(seen) >= target:
                break
            previous = rows[-1]
            can_scroll = scroll.evaluate("""s => {
                const before = s.scrollTop;
                s.scrollBy(0, s.clientHeight * 4);
                return s.scrollTop !== before;
            }""")
            if not can_scroll:
                break
            page.wait_for_function("""prev => {
                const cards = document.querySelectorAll('.event-item');
                const last = cards[cards.length - 1];
                return last && ['.callout','.header','.time','.aside'].some(
                    (s,i) => (last.querySelector(s)?.textContent.trim() || '') !== prev[i]);
            }""", arg=previous, timeout=15000)
        browser.close()
    if len(seen) < 200:
        raise ValueError(f"Only {len(seen)} different displayed events found")
    payload = {"source": URL, "captured_utc": datetime.now(timezone.utc).isoformat(),
               "batches": batch, "fields": ["magnitude", "place", "time", "depth"], "rows": snapshots}
    save_text(folder / "raw.json", lambda f: json.dump(payload, f, ensure_ascii=False, indent=1))
    LOG.info("Browser batches=%d raw rows=%d distinct displayed rows=%d", batch, len(snapshots), len(seen))


def clean(folder):
    data = json.loads((folder / "raw.json").read_text(encoding="utf-8"))
    unique = {}
    invalid = duplicates = 0
    for row in data["rows"]:
        try:
            if not isinstance(row, list) or len(row) != 4 or not all(isinstance(v, str) for v in row):
                raise ValueError("Expected four displayed text fields")
            mag, place, timestamp, depth = row
            when = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S (UTC)").isoformat() + "Z"
            place = " ".join(place.split())
            if not place or not depth.endswith("km"):
                raise ValueError("Missing place or depth unit")
            magnitude, depth_km = float(mag), float(depth.removesuffix("km").strip())
            if not all(map(math.isfinite, (magnitude, depth_km))):
                raise ValueError("Non-finite numeric value")
        except (ValueError, TypeError):
            invalid += 1
            continue
        values = (when, place, magnitude, depth_km)
        key = hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()
        if key in unique:
            duplicates += 1
        unique[key] = (key, *values)
    if len(unique) < 200:
        raise ValueError(f"Fewer than 200 clean records: {len(unique)}")

    def write_csv(f):
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(unique.values())

    save_text(folder / "clean.csv", write_csv)
    LOG.info("Rows kept=%d duplicates removed=%d invalid=%d", len(unique), duplicates, invalid)


def load(folder):
    with (folder / "clean.csv").open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected CSV schema")
        records = list(reader)
    if len(records) < 200:
        raise ValueError("Insufficient records for publication")
    db = sqlite3.connect(folder / "earthquakes.db")
    try:
        with db:
            db.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            db.execute("DELETE FROM earthquakes")
            db.executemany("INSERT INTO earthquakes VALUES "
                           "(:fingerprint,:observed_utc,:place,:magnitude,:depth_km)", records)
            count = db.execute("SELECT COUNT(*) FROM earthquakes").fetchone()[0]
            if count != len(records):
                raise ValueError("Database row count differs from clean CSV")
    finally:
        db.close()
    LOG.info("SQLite committed %d events", count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["scrape", "clean", "load", "all"])
    parser.add_argument("--output", type=Path, default=ROOT / "data")
    parser.add_argument("--target", type=int, default=500, choices=range(200, 10001), metavar="200..10000")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for name, function in [("scrape", scrape), ("clean", clean), ("load", load)]:
        if args.stage in ("all", name):
            if name == "scrape":
                function(args.output, args.target)
            else:
                function(args.output)


if __name__ == "__main__":
    main()
