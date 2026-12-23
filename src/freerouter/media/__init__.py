"""Everything that is not chat: embeddings, rerank, speech, transcription, images, video, decisions and OCR."""
from .kinds import KINDS, PUBLIC_IDS, Kind
from .service import Media

__all__ = ["KINDS", "PUBLIC_IDS", "Kind", "Media"]
