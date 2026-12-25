"""Judge each model from its last 7 days of requests, and order a combo by that verdict.

reliable    MIN_REQUESTS or more, MIN_SUCCESS percent or more ok, median latency within its tier's limit
unreliable  MIN_REQUESTS or more, and fails one of those
untested    fewer requests; the last model test is shown, without judgment
"""
from pathlib import Path
from statistics import median

from . import csv_file

DAYS = 7
MIN_REQUESTS = 20
MIN_SUCCESS = 90  # percent
LATENCY = {"light": 5, "standard": 10, "heavy": 20, "extreme": 40}  # median seconds of successful requests
RANK = {"reliable": 0, "untested": 1, "unreliable": 2}
FIELDS = ["model", "tier", "score", "verdict", "requests", "success", "median_s", "p95_s", "tokens_per_s",
          "test", "test_s", "tools"]


def judge(model: dict, samples: list[tuple[bool, float, int]], test: dict) -> dict:
    """One report row. `samples` are (succeeded, seconds, output tokens) per request."""
    good = sorted((seconds, out) for ok, seconds, out in samples if ok)
    times = [seconds for seconds, _ in good]
    success = round(100 * len(good) / len(samples), 1) if samples else ""
    middle = round(median(times), 1) if times else ""
    verdict = "untested"
    if len(samples) >= MIN_REQUESTS:
        fine = success >= MIN_SUCCESS and middle != "" and middle <= LATENCY[model["tier"]]
        verdict = "reliable" if fine else "unreliable"
    spent = sum(times)
    return {**model, "verdict": verdict, "requests": len(samples), "success": success, "median_s": middle,
            "p95_s": round(times[int(0.95 * (len(times) - 1))], 1) if times else "",
            "tokens_per_s": round(sum(out for _, out in good) / spent, 1) if spent else "",
            "test": test.get("status", ""), "test_s": test.get("seconds", ""), "tools": test.get("tools", "")}


def reorder(entries: list, row_of) -> list:
    """Reliable first (most successful, then fastest), then untested, then unreliable.

    Untested and unreliable entries keep their order. `row_of` returns the report row of an entry, or None.
    """
    def key(entry) -> tuple:
        row = row_of(entry)
        verdict = row["verdict"] if row else "untested"
        if verdict != "reliable":
            return (RANK[verdict], 0, 0)
        return (0, -int(row["success"] // 5), row["median_s"])  # 5% steps, so speed decides between near equals

    return sorted(entries, key=key)


def publish(rows: list[dict], path: Path) -> None:
    """Write the CSV and print the best reliable models of each tier."""
    rows = sorted(rows, key=lambda r: (list(LATENCY).index(r["tier"]), RANK[r["verdict"]],
                                       -(r["success"] or 0), r["median_s"] or 0, r["model"]))
    csv_file.write(path, FIELDS, rows)
    for tier in LATENCY:
        found = [r for r in rows if r["tier"] == tier]
        count = {v: sum(r["verdict"] == v for r in found) for v in RANK}
        print(f"\n{tier}: " + ", ".join(f"{n} {v}" for v, n in count.items()))
        for r in [r for r in found if r["verdict"] == "reliable"][:5]:
            print(f"  {r['model']}  {r['success']}% of {r['requests']}, median {r['median_s']}s")
    print(f"\n{len(rows)} models written to {path}")
