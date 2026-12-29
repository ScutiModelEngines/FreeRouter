"""The kinds of non-chat work, with what each provider needs to serve them."""
from __future__ import annotations

from dataclasses import dataclass

# FreeLLMAPI lists its embedding families only behind its dashboard login (README, 2026-12).
EMBEDDING_FAMILIES = ("gemini-embedding-001", "embed-v4.0", "bge-m3", "qwen3-embedding-0.6b", "nv-embedqa-e5-v5",
                      "llama-nemotron-embed-1b-v2", "llama-nemotron-embed-vl-1b-v2", "embeddinggemma-300m")
# OmniRoute's model list has no OCR kind (its ocrRegistry.ts, 2026-12).
OCR_MODELS = ("mistral/mistral-ocr-latest", "azure-document-intelligence/prebuilt-read")
AUTO = "auto"  # FreeLLMAPI picks the model and fails over between its own providers


@dataclass(frozen=True)
class Kind:
    id: str
    label: str
    path: str
    required: tuple[str, ...]
    timeout: float  # seconds one provider may take for the whole answer
    freellmapi: tuple[str, ...] = (AUTO,)
    names_auto: bool = True  # False: FreeLLMAPI wants no model at all instead of "auto"
    omniroute_auto: bool = False  # OmniRoute picks by itself too, and is asked first
    catalog: str | None = None  # address of OmniRoute's list
    subtype: str | None = None
    fixed: tuple[str, ...] = ()  # OmniRoute models it does not list, so their price is not known
    upload: bool = False
    one_model: bool = False  # answers of different models do not mix, so another model never steps in

    @property
    def public_id(self) -> str:
        return f"freerouter-{self.id}"

    @property
    def legacy_id(self) -> str:
        return f"freemodels-{self.id}"


def _listed(kind: str) -> str:
    return f"/v1/models?kind={kind}&prefix=alias"


KINDS: dict[str, Kind] = {kind.id: kind for kind in (
    Kind("embedding", "Embeddings", "/v1/embeddings", ("input",), 60, EMBEDDING_FAMILIES,
         catalog=_listed("embedding"), one_model=True),
    Kind("rerank", "Rerank", "/v1/rerank", ("query", "documents"), 60, names_auto=False, catalog=_listed("rerank")),
    Kind("speech", "Text to speech", "/v1/audio/speech", ("input",), 120, catalog=_listed("audio"), subtype="speech"),
    Kind("transcription", "Transcription", "/v1/audio/transcriptions", ("file",), 120, catalog=_listed("audio"),
         subtype="transcription", upload=True),
    Kind("image", "Images", "/v1/images/generations", ("prompt",), 120, catalog=_listed("image")),
    Kind("video", "Video", "/v1/videos/generations", ("prompt",), 330, catalog=_listed("video")),
    Kind("decision", "Decisions", "/v1/systemone", ("state", "questions"), 60, names_auto=False,
         catalog="/v1/systemone/models"),
    Kind("ocr", "OCR", "/v1/ocr", ("document",), 120, (), fixed=OCR_MODELS, upload=True),
    # Two providers have to fit in the minute an app waits.
    Kind("search", "Web search", "/v1/search", ("query",), 25, names_auto=False, omniroute_auto=True),
)}
PUBLIC_IDS = frozenset(kind.public_id for kind in KINDS.values())
