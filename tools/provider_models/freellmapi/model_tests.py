"""Test every model with one tiny chat request.

A full test also switches on the switched-off models that are not known to be paid, and switches them off again
afterwards; `apply` turns the working ones back on.
A pinned model gets no fallback, so a reply is that model's own. Failures can put a key on cooldown.
"""
import asyncio
from datetime import date

from .. import csv_file, free, model_test, sources
from . import files, server
from .models import request_name, source_of
from .scoring import score


def paid_models(models: list[dict], lists: dict) -> set[int]:
    """Ids that a price list or the last test log shows as paid."""
    logged = {r["id"] for r in csv_file.read_optional(files.TEST_PATH) if r.get("free") == "no"}
    return {m["id"] for m in models
            if request_name(m) in logged or lists.get(m.get("endpointScope"), {}).get(m["modelId"]) == "no"}


def switch(token: str, ids: list[int], on: bool) -> list[int]:
    """Set `enabled` on each model; return the ids that failed."""
    failed = []
    for model_id in ids:
        try:
            server.call("PATCH", f"/api/models/{model_id}", token, {"enabled": on})
        except (OSError, RuntimeError) as error:
            failed.append(model_id)
            print(error)
    return failed


def restore() -> None:
    """Switch off what the test switched on. Also cleans up after a run that was closed half way."""
    if not files.RETRY_PATH.exists():
        return
    ids = [int(i) for i in files.RETRY_PATH.read_text(encoding="utf-8").split()]
    failed = switch(server.login(), ids, False)
    if failed:
        files.RETRY_PATH.write_text("\n".join(map(str, failed)), encoding="utf-8")
        print(f"warning: {len(failed)} retried models are still on; the next test tries again")
    else:
        files.RETRY_PATH.unlink()


def judge(row: dict, model: dict, lists: dict) -> str:
    base = model.get("endpointScope")
    return free.verdict(model["modelId"] + " " + (model["displayName"] or ""), row["status"],
                        lists.get(base, {}).get(model["modelId"], ""), curated=base is None)


def test(limit: str = "", then_score: bool = True, retest: bool = True) -> None:
    restore()
    token = server.login()
    models = server.call("GET", "/api/models", token)
    # A name shared by two rows keeps the enabled one.
    by_name = {request_name(m): m for m in sorted(models, key=lambda m: m["enabled"])}
    disabled = sources.not_due(csv_file.read_optional(files.SOURCES_PATH), date.today())
    skip = set() if retest else disabled
    lists = free.price_lists(sorted({m["endpointScope"] for m in models if m.get("endpointScope")}))
    paid = paid_models(models, lists)
    # The server answers 404 "disabled" for a switched-off model, so a retry has to switch it on first.
    retry = [] if limit or not retest else [m["id"] for m in models
                                            if not m["enabled"] and m["id"] not in paid and source_of(m) not in skip]
    retried = {n for n, m in by_name.items() if m["id"] in set(retry)}
    names = [n for n, m in by_name.items() if (m["enabled"] or n in retried) and source_of(m) not in skip]
    if retest and disabled:
        print(f"retesting {len(disabled)} disabled sources too")
    elif skip:
        print(f"not testing {len(skip)} disabled sources until their monthly check")
    if limit:
        names = names[::max(1, len(names) // int(limit))][:int(limit)]
    key = server.call("GET", "/api/settings/api-key", token)["apiKey"]
    print(f"testing {len(names)} models, this can take hours for the full list")
    group = lambda n: by_name[n].get("endpointScope") or by_name[n]["platform"]
    try:
        files.ANALYSIS.mkdir(parents=True, exist_ok=True)
        if retry:
            print(f"switching {len(retry)} switched-off models on for this test")
            files.RETRY_PATH.write_text("\n".join(map(str, retry)), encoding="utf-8")  # first, so a closed window is undone
            switch(token, retry, True)
        counts = asyncio.run(model_test.run(server.URL, key, names, files.TEST_PATH, group=group,
                                            retry=model_test.RETRY | {"timeout"}))
    finally:
        restore()

    def mark(row: dict) -> str:
        row["retried"] = "1" if row["id"] in retried else ""
        return judge(row, by_name[row["id"]], lists)

    print(dict(counts), "\nfree:", free.annotate(files.TEST_PATH, mark), "|", files.TEST_PATH)
    if then_score and not limit:  # a trial run is too small to judge a source
        score()
