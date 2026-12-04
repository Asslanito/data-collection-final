"""Airflow 3 DAG. Each run writes one isolated snapshot shared by its three tasks."""
import hashlib
import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task


@dag(dag_id="usgs_daily", schedule="0 0 * * *",
     start_date=pendulum.datetime(2026, 1, 1, tz="UTC"), catchup=False,
     max_active_runs=1, default_args={"retries": 2, "retry_delay": timedelta(minutes=2)})
def usgs_daily():
    @task
    def execute(stage: str):
        import subprocess
        import sys
        root = Path(os.environ["USGS_PROJECT_DIR"]).resolve()
        run_id = get_current_context()["run_id"]
        run_key = hashlib.sha256(run_id.encode()).hexdigest()
        output = root / "data" / "runs" / run_key
        print(f"run_id={run_id} stage={stage} output={output}", flush=True)
        subprocess.run([sys.executable, "-m", "src.pipeline", stage, "--output", str(output)],
                       cwd=root, check=True)

    first = execute.override(task_id="scrape")("scrape")
    second = execute.override(task_id="clean")("clean")
    third = execute.override(task_id="load")("load")
    first >> second >> third


usgs_daily()
