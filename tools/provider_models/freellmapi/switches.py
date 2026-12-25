"""Switch models on or off by the test log."""
import time

from .. import console, csv_file, sources
from . import files, server
from .models import request_name, source_of
from .stats import COLUMNS

OFF = {"not_found", "invalid", "auth", "no_credit"}  # a server error or timeout can pass, so it stays on


def plan(models: list[dict], results: list[dict], off: set[str] = frozenset()) -> list[tuple[dict, bool, str]]:
    """(model, new enabled value, reason) for each model that should change. Untested ones stay."""
    tested = {r["id"]: r for r in results}
    changes = []
    for model in models:
        row = tested.get(request_name(model))
        if source_of(model) in off:  # a disabled source stays off, tested or not
            if model["enabled"]:
                changes.append((model, False, "disabled source"))
            continue
        if row is None:
            continue
        reason = "paid" if row.get("free") == "no" else row["status"]
        if model["enabled"] and (row.get("free") == "no" or row["status"] in OFF):
            changes.append((model, False, reason))
        elif not model["enabled"] and row["status"] == "ok" and row.get("free") != "no":
            changes.append((model, True, "working"))
    return changes


def apply(ask: bool = True) -> None:
    results = csv_file.read(files.TEST_PATH)
    token = server.login()
    models = server.call("GET", "/api/models", token)
    changes = plan(models, results, sources.disabled(csv_file.read_optional(files.SOURCES_PATH)))
    summary: dict[str, int] = {}
    for _, on, reason in changes:
        label = f"{'enable' if on else 'disable'} ({reason})"
        summary[label] = summary.get(label, 0) + 1
    print(summary)
    if not changes or ask and not console.confirm(f"Apply {len(changes)} change(s)?"):
        print("Nothing changed.")
        return
    backup = files.BACKUP_DIR / f"_models.before_apply_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    # restore: copy to .analysis/_models.csv, then push
    csv_file.write(backup, COLUMNS, [{**m, "enabled": str(m["enabled"]).lower()} for m in models])
    failed = 0
    for model, on, _ in changes:
        try:
            server.call("PATCH", f"/api/models/{model['id']}", token, {"enabled": on})
        except RuntimeError as error:
            failed += 1
            print(error)
    print(f"Done: {len(changes) - failed} updated, {failed} failed. Backup: {backup}")
