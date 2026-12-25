"""Edit the model stats through the CSV."""
from .. import console, csv_file
from . import files, server

INFO = ["id", "platform", "modelId", "displayName"]
NUMBERS = ["intelligenceRank", "speedRank", "rpmLimit", "rpdLimit", "tpmLimit", "tpdLimit"]
LIMITS = set(NUMBERS[2:])  # an empty cell clears these; an empty rank is left alone
FLAGS = ["enabled"]
COLUMNS = INFO + ["sizeLabel"] + NUMBERS + FLAGS  # sizeLabel is "Capability tier" in the UI


def changes(row: dict, live: dict) -> dict:
    """Return the PATCH body for the cells of `row` that differ from `live`."""
    body = {}
    label = row["sizeLabel"].strip()
    if label != (live["sizeLabel"] or ""):
        body["sizeLabel"] = label
    for name in NUMBERS:
        text = row[name].strip()
        if not text and name not in LIMITS:
            continue
        value = int(text) if text else None
        if value != live[name]:
            body[name] = value
    for name in FLAGS:
        text = row[name].strip().lower()
        if text not in ("true", "false"):
            raise ValueError(f"{name} must be true or false, got {text!r}")
        if (text == "true") != live[name]:
            body[name] = text == "true"
    return body


def pull(propose=lambda model: {}, extra: list[str] = []) -> None:
    """Write every model to the CSV; `propose` fills the `extra` columns."""
    models = server.call("GET", "/api/models", server.login())
    csv_file.write(files.CSV_PATH, COLUMNS + extra,
                   [{**model, **propose(model), **{name: str(model[name]).lower() for name in FLAGS}} for model in models])
    print(f"{len(models)} models written to {files.CSV_PATH}")


def push() -> None:
    rows = csv_file.read(files.CSV_PATH)
    token = server.login()
    live = {str(model["id"]): model for model in server.call("GET", "/api/models", token)}
    planned = []
    for row in rows:
        model = live.get(row["id"])
        if model is None:
            print(f"skip id {row['id']}: not on server")
        elif body := changes(row, model):
            planned.append((model, body))
    for model, body in planned:
        print(f"{model['platform']}/{model['modelId']}: {body}")
    if not planned or not console.confirm(f"Apply {len(planned)} change(s)?"):
        print("Nothing changed.")
        return
    failed = 0
    for model, body in planned:
        try:
            server.call("PATCH", f"/api/models/{model['id']}", token, body)
        except RuntimeError as error:
            failed += 1
            print(error)
    print(f"Done: {len(planned) - failed} updated, {failed} failed.")
