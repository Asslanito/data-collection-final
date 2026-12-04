# Data Collection Final

**Project:** Earthquake Magnitude and Depth Analysis  
**Group:** Yessenbayev Akhmetali, Maksut Bekzat, Yermyrzayev Aslan

The pipeline uses Playwright to read the [USGS weekly earthquake list](https://earthquake.usgs.gov/earthquakes/map/?range=week&magnitude=all&timeZone=utc). One row represents one displayed event. The sample contains a slice of the weekly list, starting with the newest entries available at collection time.

## Run locally

The English report and seven-slide deck are in `materials/`, each in editable and PDF formats. [Russian live demonstration guide](DEFENCE_RU.md). The plotted reference snapshot remains in `data/`. Use a separate `--output` directory for fresh CLI demonstrations.

Run the commands from the directory containing this README. The collector uses Python 3.13 and Playwright. On Windows with Edge installed:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.pipeline all
```

If using the prepared local environment, only the last command is needed. On Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --with-deps chromium
python -m src.pipeline all
```

The independent stage names are `scrape`, `clean` and `load`. Use `--output PATH` on each stage to write a separate snapshot. The default target is 500 distinct rendered rows. Counts can exceed the target because the collector keeps the final batch in full.

## Outputs and checks

| File | Contents |
| --- | --- |
| `data/raw.json` | Source URL, capture time, batch count, field names and the text from each rendered batch |
| `data/clean.csv` | Fingerprint, UTC timestamp, displayed place, magnitude and depth in kilometres |
| `data/earthquakes.db` | SQLite snapshot in the `earthquakes` table |
| `schema.sql` | Executable SQLite table definition |

USGS uses a virtual list that replaces rendered rows during scrolling. Adjacent batches overlap. Cleaning normalizes whitespace, parses UTC timestamps and numeric measurements, rejects incomplete records and deduplicates on a hash of the four normalized fields. The hash identifies a displayed observation in one snapshot. A later USGS revision can change the hash, and distinct physical events with identical displayed fields would be merged. The data describes the catalog sample and does not estimate worldwide earthquake frequency.

The bundled snapshot contains 930 raw rows from 12 browser batches. Cleaning removed 426 repeated rows and retained 504 rows. Loading the same CSV again retained 504 rows. A fresh run reads the live site, so its counts and results will change.

```sql
SELECT COUNT(*) AS rows, COUNT(DISTINCT fingerprint) AS unique_rows
FROM earthquakes;

SELECT observed_utc, place, magnitude, depth_km
FROM earthquakes
ORDER BY magnitude DESC, observed_utc DESC
LIMIT 10;

PRAGMA integrity_check;
```

## Run the daily Airflow workflow

Use Linux or WSL2. On a single host, start in the project directory with the Linux environment from the previous section active. Set these variables in every shell that runs Airflow. This example uses Python 3.13.

```bash
export USGS_PROJECT_DIR="$PWD"
export AIRFLOW_HOME="$PWD/airflow-home"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
python -m pip install "apache-airflow==3.4.0" \
  --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.13.txt"
airflow standalone
```

Open the address printed by Airflow, enable `usgs_daily` and trigger a run. The daily schedule is midnight UTC. It allows one active run, retries failed tasks twice, and executes `scrape`, `clean` and `load` in order. A run uses its own directory under `data/runs/`, printed in the task log. A worker needs browser dependencies, network access and access to the project and output directories. Inspect the Airflow run state and individual task logs to verify completion. The bundled data came from the local CLI. DAG syntax was checked separately.
## Verified Airflow test

On 2 December 2026, `airflow dags test usgs_daily` executed all three tasks on Ubuntu under WSL2 with Python 3.14 and Airflow 3.4.0. The [run log excerpt](logs/airflow-test-2026-12-02.log) records 930 raw rows, 426 duplicate rows and 504 committed events. Independent checks on the database from that run found 504 distinct fingerprints and returned `ok` from `PRAGMA integrity_check`. Airflow recorded the run as manual. The scheduler was not started for this test.

On 4 December a separate manual trigger ran in a live Airflow standalone instance. [Task states and timestamps](logs/scheduler-rehearsal.json) show three successes. The UI responded on localhost:8080. The DAG was paused after the rehearsal. For the live defense, start the instance, unpause the DAG and trigger a fresh run. Source `demo/env.sh` in every Linux shell used for this instance. To use Python 3.14, select the Airflow constraints file ending in `constraints-3.14.txt`.

## Verify and reproduce the analysis

```bash
python -m src.verify data
python -m pip install -r requirements-analysis.txt
python -m src.analyze --database data/earthquakes.db --output analysis
```

The verifier compares all five CSV and database fields, checks unique keys and executes SQLite's integrity check. If the live site times out, inspect the first failing scrape task and check the page in a browser on the same network. If Airflow cannot find the DAG, check the active environment and the absolute DAG folder. The four documents describe the saved reference sample. Rebuilding figures after a new scrape changes their underlying sample.
