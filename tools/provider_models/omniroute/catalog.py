"""The model list: import it from the providers, and propose a combo for each model."""
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .. import csv_file, tiers
from . import files, server
from .names import COMBOS, KINDS

KIND_COMBO = {"embedding": "embeddings", "image": "image", "video": "video", "music": "music"}
# Gateways list many media models as chat; route them by name.
IMAGE_NAME = re.compile(r"flux|diffusion|sdxl|stable-image|midjourney|dall-e|gpt-image|imagen|juggernaut|seedream|nano-banana|recraft|ideogram|hidream|qwen-image|image-(edit|gen)")
VIDEO_NAME = re.compile(r"wan-?2|veo-?\d|sora|kling|seedance|hailuo|runway|omnihuman|pika|ltx-video|video")
EMBED_NAME = re.compile(r"embed")
RERANK_NAME = re.compile(r"rerank")
# Variants of another entry, not separate models.
SKIP_VARIANT = re.compile(r"^no-think/|:batch$|^~|/~")
SKIP_CHAT = re.compile(r"^auto(/|$)")  # built-in OmniRoute routes, not models


def classify(kind: str, model_id: str) -> tuple[str, int]:
    """Return (combo, score) for one catalog row."""
    score = tiers.intel(model_id.lower())[0]
    if kind == "chat":
        name = model_id.lower()
        for rx, combo in ((IMAGE_NAME, "image"), (VIDEO_NAME, "video"), (RERANK_NAME, ""), (EMBED_NAME, "embeddings")):
            if rx.search(name):
                return combo, score
        return tiers.chat_combo(score), score
    return KIND_COMBO.get(kind, ""), score


def pull() -> None:
    key = server.token()
    combo_names = {c["name"] for c in server.all_combos(key)}
    rows = []
    for kind in KINDS:
        listing = server.call("GET", "/v1/models?" + urllib.parse.urlencode({"kind": kind}), key)
        if listing.get("has_more"):
            print(f"warning: {kind} list is paged, only the first page was read")
        for model in listing.get("data", []):
            model_id = model["id"]
            if model_id in combo_names or SKIP_VARIANT.search(model_id) or (kind == "chat" and SKIP_CHAT.match(model_id)):
                continue
            combo, score = classify(kind, model_id)
            rows.append({"id": model_id, "kind": kind, "score": score, "combo": combo})
    rows.sort(key=lambda r: (COMBOS.index(r["combo"]) if r["combo"] else 99, -r["score"], r["id"]))
    csv_file.write(files.CSV_PATH, ["id", "kind", "score", "combo"], rows)
    counts = {name: sum(r["combo"] == name for r in rows) for name in COMBOS}
    print(f"{len(rows)} models written to {files.CSV_PATH}")
    print(counts, "| no combo:", sum(not r["combo"] for r in rows))


def refresh() -> None:
    """Import each active connection's model list; its own free-only setting still applies."""
    key = server.token()
    active = [c for c in server.call("GET", "/api/providers", key)["connections"] if c.get("isActive")]

    def sync(connection: dict) -> str:
        try:
            server.call("POST", f"/api/providers/{connection['id']}/sync-models?mode=import", key)
            return ""
        except (OSError, RuntimeError, ValueError) as error:
            return f"{connection.get('provider')}: {str(error)[-120:]}"

    print(f"importing model lists from {len(active)} connections")
    with ThreadPoolExecutor(4) as pool:
        failed = [f for f in pool.map(sync, active) if f]
    for line in failed:
        print("could not import", line)
    print(f"{len(active) - len(failed)} of {len(active)} connections imported")
