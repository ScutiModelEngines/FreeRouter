"""Register the new models of every provider."""
from collections import Counter

from . import server


def new_models(found: list[dict], stored: set[str] = frozenset()) -> list[str]:
    """Discovered ids worth adding: not on the server, and not priced as paid. No price means unknown, so kept."""
    return [m["id"] for m in found if not m.get("registered") and m["id"] not in stored
            and (m.get("isFree") or not m.get("priceNote"))]


def stored_non_chat(token: str) -> set[str]:
    """Custom embedding and media ids already on the server; discovery only marks chat models as registered."""
    # shortcut: matched by id, not by endpoint, because the lists do not name one. Adding again would
    # switch a model you turned off back on.
    families = server.call("GET", "/api/embeddings", token)["families"]
    rows = [p for f in families for p in f["providers"]] + server.call("GET", "/api/media", token)["models"]
    return {r["modelId"] for r in rows if r["platform"] == "custom"}


def register(token: str, key: dict, ids: list[str]) -> tuple[Counter, list[str]]:
    """Add `ids` under one key. Return the count added per type, and why the rest were not."""
    custom = key["platform"] == "custom"
    added, refused = Counter(), []
    for start in range(0, len(ids), 20):  # small calls: the server probes each embedding model
        reply = server.call("POST", "/api/keys/custom" if custom else "/api/keys/discovered-models", token,
                                 {"keyId": key["id"], "models": ids[start:start + 20]}, timeout=600)
        if not custom:
            added["chat"] += reply.get("created", 0)
            refused += [f"{m}: a built-in provider only takes chat models" for m in reply.get("skippedNonChat", [])]
            continue
        added["chat"] += sum(m.get("created", True) for m in reply.get("models", []))
        added.update(m["modality"] for m in reply.get("media", []) if m.get("created", True))
        added["embedding"] += len(reply.get("embeddings", []))
        refused += [f"{m}: the server has no video support for custom providers" for m in reply.get("videoSkipped", [])]
        refused += [f"{e['model']}: {e['error']}" for e in reply.get("modelErrors", [])]
    return +added, refused


def refresh() -> None:
    """Ask every provider for its current list and register the new models of every type."""
    token = server.login()
    try:
        server.call("POST", "/api/premium/sync", token, {}, timeout=300)  # the built-in catalog
    except (OSError, RuntimeError, ValueError) as error:
        print(f"warning: catalog not synced ({error})")
    stored = stored_non_chat(token)
    total, refused, failed = Counter(), [], []
    for k in server.call("GET", "/api/health", token)["keys"]:
        if not k["enabled"] or k["status"] == "invalid":
            continue
        custom = k["platform"] == "custom"
        name = k["label"] if custom else k["platform"]
        try:
            found = server.call("POST", "/api/keys/custom/discover-models", token, {"keyId": k["id"]})
            ids = new_models(found["models"], stored if custom else frozenset())
            if not ids:
                continue
            added, why = register(token, k, ids)
            total += added
            refused += [f"{name} {line}" for line in why]
            if added:
                print(f"{name}: added {dict(added)}")
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            # a built-in platform the catalog already covers has nothing to fetch
            if custom:
                failed.append(f"{name} ({str(error)[:80]})")
    for line in refused:
        print("not added:", line[:200])
    print(f"{sum(total.values())} new models added {dict(total)}, {len(refused)} not added"
          + (f"; could not list: {', '.join(failed)}" if failed else ""))
