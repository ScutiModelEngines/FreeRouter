"""Test the models that sit in a combo. Known paid models are logged but not sent anything."""
import asyncio
import csv
from datetime import date

from .. import csv_file, free, model_test, sources
from . import files, server
from .names import CHAT_COMBOS
from .scoring import score

# Model id prefix -> public API of that provider, for the free check.
PRICE_URLS = {"naga": "https://api.naga.ac/v1", "naga-ac": "https://api.naga.ac/v1", "naga-ai": "https://api.naga.ac/v1",
              "llmgateway": "https://api.llmgateway.io/v1", "fastrouter": "https://api.fastrouter.ai/api/v1",
              "meganova-ai": "https://api.meganova.ai/v1", "ofoxai": "https://api.ofox.ai/v1",
              "routeway": "https://api.routeway.ai/v1", "runcrate": "https://api.runcrate.ai/v1",
              "novita": "https://api.novita.ai/openai", "inet": "https://api.inference.net/v1",
              "mnn-ai": "https://api.mnnai.ru/v1", "openrouter": "https://openrouter.ai/api/v1"}


def price_of(lists: dict, model_id: str) -> str:
    """The published price verdict for a `provider/model` id, "" when unknown."""
    prefix, _, name = model_id.partition("/")
    return lists.get(PRICE_URLS.get(prefix), {}).get(name, "")


def test(limit: str = "", then_score: bool = True, retest: bool = False) -> None:
    """Test the models that sit in a combo. `retest` includes disabled sources not yet due."""
    combo_of = {r["id"]: r["combo"].strip() for r in csv_file.read(files.CSV_PATH) if r["combo"].strip()}
    disabled = sources.not_due(csv_file.read_optional(files.SOURCES_PATH), date.today())
    skip = set() if retest else disabled
    models = [m for m, c in combo_of.items() if c not in CHAT_COMBOS or sources.source_of(m) not in skip]
    if retest and disabled:
        print(f"retesting {len(disabled)} disabled sources too")
    elif skip:
        print(f"not testing {len(skip)} disabled sources until their monthly check")
    if limit:
        models = models[:int(limit)]
    lists = free.price_lists(sorted(set(PRICE_URLS.values())))
    paid = [m for m in models if price_of(lists, m) == "no"]
    models = [m for m in models if m not in set(paid)]
    if paid:
        print(f"not testing {len(paid)} paid models")
    key = server.token()
    server.all_combos(key)  # fail early on a wrong key or a server that is down
    print(f"testing {len(models)} models, this can take hours for the full list")
    send = lambda url, key, model: model_test.probe(url, key, model, combo_of[model])
    files.ANALYSIS.mkdir(parents=True, exist_ok=True)
    counts = asyncio.run(model_test.run(server.URL, key, models, files.TEST_PATH, send, combo_of=combo_of.get))
    print(dict(counts), "| log:", files.TEST_PATH)
    log_paid(paid, combo_of, lists)
    if then_score and not limit:  # a trial run is too small to judge a source
        score()


def log_paid(paid: list[str], combo_of: dict[str, str], lists: dict) -> None:
    """Log the paid models (so push can leave them out) and add the `free` column to the test log."""
    logged = {r["id"] for r in csv_file.read(files.TEST_PATH)}
    with files.TEST_PATH.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, model_test.FIELDS, restval="")
        writer.writerows({"id": m, "combo": combo_of[m], "status": "paid", "tested_at": date.today().isoformat()}
                         for m in paid if m not in logged)
    print("free:", free.annotate(files.TEST_PATH, lambda r: free.verdict(r["id"], r["status"], price_of(lists, r["id"]))))


def annotate() -> None:
    """The last steps of `test`, for a log that a stopped run left without them."""
    combo_of = {r["id"]: r["combo"].strip() for r in csv_file.read(files.CSV_PATH) if r["combo"].strip()}
    lists = free.price_lists(sorted(set(PRICE_URLS.values())))
    log_paid([m for m in combo_of if price_of(lists, m) == "no"], combo_of, lists)
