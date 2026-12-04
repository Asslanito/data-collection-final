import argparse
import json
import sqlite3
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def summarize(database, output):
    output.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        records = db.execute("SELECT observed_utc, place, magnitude, depth_km FROM earthquakes ORDER BY observed_utc").fetchall()
    if not records:
        raise ValueError("Empty earthquake snapshot")
    result = {"count": len(records), "start": records[0][0], "end": records[-1][0]}
    for field, column, edges, label in [
        ("magnitude", 2, [0, 1, 2, 3, 4, 5], "Magnitude"),
        ("depth_km", 3, [0, 5, 10, 30, 70, 300], "Depth (km)")]:
        values = [row[column] for row in records]
        counts = [sum(x < edges[0] for x in values)]
        counts.extend(sum(a <= x < b for x in values) for a, b in zip(edges, edges[1:]))
        counts.append(sum(x >= edges[-1] for x in values))
        names = [f"< {edges[0]}"] + [f"{a}–<{b}" for a,b in zip(edges,edges[1:])] + [f"≥ {edges[-1]}"]
        result[field] = {"min": min(values), "median": median(values), "max": max(values), "counts": dict(zip(names, counts))}
        fig, ax = plt.subplots(figsize=(8, 3.65), layout="constrained")
        bars = ax.bar(names, counts, color="#18756e", width=.72)
        ax.bar_label(bars, padding=3)
        ax.set(xlabel=label, ylabel="Events", ylim=(0, max(counts)*1.15))
        ax.set_title(f"{len(values)} USGS events  /  {records[0][0][:10]} to {records[-1][0][:10]} UTC", loc="left", fontsize=11)
        ax.spines[["right","top"]].set_visible(False)
        fig.savefig(output / f"{field}.png", dpi=180)
        plt.close(fig)
    result["largest"] = max(records, key=lambda r: r[2])
    (output/"summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=Path("data/earthquakes.db"))
    parser.add_argument("--output", type=Path, default=Path("analysis"))
    args = parser.parse_args()
    summarize(args.database, args.output)
