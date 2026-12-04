import argparse
import csv
import sqlite3
from pathlib import Path


def verify(folder):
    with (folder / "clean.csv").open(encoding="utf-8", newline="") as stream:
        expected = sorted((r["fingerprint"], r["observed_utc"], r["place"],
                           float(r["magnitude"]), float(r["depth_km"])) for r in csv.DictReader(stream))
    uri = (folder / "earthquakes.db").resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        stored = db.execute("SELECT fingerprint, observed_utc, place, magnitude, depth_km FROM earthquakes ORDER BY fingerprint").fetchall()
        check = db.execute("PRAGMA integrity_check").fetchone()[0]
        keys = db.execute("SELECT COUNT(DISTINCT fingerprint) FROM earthquakes").fetchone()[0]
    if expected != stored or len(stored) < 200 or keys != len(stored) or check != "ok":
        raise ValueError("Snapshot verification failed")
    print(f"CSV matches SQLite: {keys} unique rows. Integrity: {check}")
    for row in sorted(stored, key=lambda r: r[3], reverse=True)[:3]:
        print(*row[1:], sep=" / ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", type=Path, default=Path("data"))
    verify(parser.parse_args().folder)
