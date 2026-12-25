"""Build OmniRoute combos from the live model list: `pull`, edit the CSV, `push`.

pull   reads every model from /v1/models and writes providers/omniroute/.analysis/_omniroute_models.csv with a proposed combo per row.
test   sends a tiny request to every model in a combo and writes .analysis/_omniroute_tests.csv (`test 20` tries 20).
push   creates or updates one combo per name in the `combo` column (row order = fallback order).
       When a test log exists, chat combos keep only the models whose result is ok,
       and other combos lose the models that tested dead.
annotate adds the paid models and the `free` column to a test log that a stopped `test` left without them.
score  scores each source from the test log into .analysis/_omniroute_sources.csv; a full `test` runs it itself.
refresh asks every active connection to import its current model list.
weekly refresh, pull, ask whether to retest disabled sources, test (known paid models are not sent anything), then ask to push the combos, then ask to score the sources.
       pull rewrites the CSV, so hand edits to it are lost.
report judges each model from its last 7 days of combo requests (reliability.py), writes
       .analysis/_omniroute_reliability.csv, then asks whether to reorder the chat combos by it. No model is added or removed;
       the next push or weekly run sorts again.

For management commands, use a key from API Manager in the dashboard with the `manage` scope.
Set OMNIROUTE_MANAGE_KEY in providers/omniroute/.env or environment; otherwise the tool prompts for it.
The key is kept in memory only. Set OMNIROUTE_URL for another server.
"""
from .. import console
from . import server
from .catalog import pull, refresh
from .model_tests import annotate, test
from .push import push
from .report import report
from .scoring import score


def weekly() -> None:
    server.token()  # ask once for all steps
    refresh()
    pull()
    test(then_score=False, retest=console.confirm("Retest disabled sources?"))
    if console.confirm("Apply the results (push the working models into the combos)?"):
        push(ask=False)
    if console.confirm("Score the sources from this test?"):
        score()


COMMANDS = {"refresh": refresh, "pull": pull, "test": test, "annotate": annotate, "score": score, "push": push,
            "weekly": weekly, "report": report}
