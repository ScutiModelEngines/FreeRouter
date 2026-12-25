"""Test FreeLLMAPI's models and build its chat chains: `pull`, edit the `combo` column, `push`.

refresh   add each provider's new models that are not known to be paid.
pull      write every model to providers/freellmapi/.analysis/_models.csv with a score and a proposed chain.
push      send stat edits from the CSV, then make each chain hold exactly the models of its `combo` rows.
          When a test log exists, only models that answered and are not paid are kept, and the ones that did
          not call the test tool go to `chats`. Smartest first, then fastest.
pull-stats, push-stats
          the same for the stats only, without the chains.
test [N]  one tiny chat request per model (N: only N models, spread over the list) -> .analysis/_models_tests.csv.
score     score each source from the test log into .analysis/_models_sources.csv; a full `test` runs it itself.
apply     disable paid, broken and disabled-source models, enable the working ones again, after a y/N question.
weekly    refresh, pull, ask whether to retest disabled models and sources, test, then ask to apply the results and
          push the chains, then ask to score the sources. pull rewrites the CSV, so hand edits are lost.
report    judge each model from its last 7 days of requests, write .analysis/_models_reliability.csv, then ask whether
          to reorder the chains by it. No model is added or removed; the next push or weekly run sorts again.

The login is DASHBOARD_EMAIL and DASHBOARD_PASSWORD from providers/freellmapi/.env or the environment; otherwise the
tool prompts for it. Set FREELLMAPI_URL for another server.
"""
from .. import console
from . import stats
from .chains import pull, push, push_chains
from .discovery import refresh
from .model_tests import test
from .report import report
from .scoring import score
from .switches import apply


def weekly() -> None:
    refresh()
    pull()
    test(then_score=False, retest=console.confirm("Retest disabled models and sources?"))
    if console.confirm("Apply the results (enable or disable models, then push the chains)?"):
        apply(ask=False)
        pull()  # so the CSV shows the new on/off state
        push_chains(ask=False)
    if console.confirm("Score the sources from this test?"):
        score()


COMMANDS = {"refresh": refresh, "pull": pull, "push": push, "pull-stats": stats.pull, "push-stats": stats.push,
            "test": test, "score": score, "apply": apply, "weekly": weekly, "report": report}
