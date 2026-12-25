"""Score the sources from one test log and keep the result in a CSV."""
from pathlib import Path

from . import csv_file, sources


def rescore(path: Path, results: list[dict], load_usage, of=None) -> None:
    """`load_usage()` returns the requests per source; without them the scores get no usage bonus."""
    try:
        uses = load_usage()
    except (OSError, RuntimeError, KeyError, TypeError) as error:
        print(f"warning: no usage data, scoring without the bonus ({error})")
        uses = {}
    before = csv_file.read_optional(path)
    after = sources.update(before, results, uses, of)
    csv_file.write(path, sources.FIELDS, after)
    was_off, off = sources.disabled(before), sources.disabled(after)
    for r in after:
        if str(r["warnings"]) != "0" and r["source"] not in off:
            print(f"warning: {r['source']} scored {r['score']}")
    print("newly disabled:", sorted(off - was_off) or "none", "| enabled again:", sorted(was_off - off) or "none")
    print(f"{len(off)} of {len(after)} sources disabled | {path}")
