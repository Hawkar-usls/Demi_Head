"""Repeat R5 measurement in isolated Node workers; no timing gate."""
import json
import platform
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ["scan", "ram", "disk", "adaptive"]
METRICS = ["setup_cpu_us", "pilot_cpu_us", "batch_cpu_us", "batch_wall_ms",
           "lifecycle_cpu_us", "parent_wall_ms", "max_rss_kib"]

def main():
    records = []
    for i in range(3):
        for mode in MODES[i:] + MODES[:i]:
            start = time.perf_counter()
            d = json.loads(subprocess.check_output(["node", "tools/samurai_wisdom_homeostasis.js", mode], cwd=ROOT))
            d["parent_wall_ms"] = (time.perf_counter() - start) * 1000
            d["repeat"] = i
            records.append(d)
    assert len({x["digest"] for x in records}) == 1
    summary = {m: {k: statistics.median(x[k] for x in records if x["mode"] == m)
                   for k in METRICS} for m in MODES}
    print(json.dumps({"schema": "janus.samurai.r5.local_metrology.v1",
        "environment": {"platform": platform.platform(), "machine": platform.machine(), "node": records[0]["node"]},
        "repeats": 3, "tasks_per_worker": 120, "queries_per_worker": records[0]["queries"],
        "output_digest": records[0]["digest"], "all_outputs_match": True,
        "summary_medians": summary, "runs": records,
        "scope": "isolated local processes, synthetic fixture, not native JANUS; CPU includes startup, pilot, setup, work and cleanup up to sampling; parent wall includes launch and exit; max RSS per worker"}, indent=2))

if __name__ == "__main__":
    main()
