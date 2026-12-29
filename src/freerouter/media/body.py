"""Reads a non-chat request: JSON, or a form with one file."""
from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from python_multipart.exceptions import MultipartParseError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import Request

from ..errors import RouterError
from ..web_request import MAX_BODY, read_json
from . import search
from .kinds import AUTO, Kind


class _TooLarge(MultiPartException):
    pass


@dataclass
class Body:
    fields: dict[str, Any]
    file: tuple[str, bytes, str] | None = None  # name, content, type

    def request(self, model: str | None) -> dict[str, Any]:
        """httpx arguments; without a model the provider picks one."""
        fields = {**self.fields, **({"model": model} if model else {})}
        if model and model.startswith("agnes/agnes-video-2.5"):
            fields.setdefault("mode", "text")  # Agnes refuses a video request without it
        return {"data": fields, "files": {"file": self.file}} if self.file else {"json": fields}


async def _limited(request: Request) -> AsyncIterator[bytes]:
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            raise _TooLarge("too large")
        yield chunk


async def _form(request: Request) -> Body:
    try:
        form = await MultiPartParser(request.headers, _limited(request), max_files=1, max_fields=20).parse()
    except _TooLarge:
        raise RouterError(413, f"The upload is larger than {MAX_BODY // 1024 ** 2} MB.", final=True) from None
    except (MultiPartException, MultipartParseError, KeyError):
        raise RouterError(400, "The form could not be read.", final=True) from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise RouterError(400, "A file is required.", final=True)
        fields = {name: form.getlist(name) for name in form if name != "file"}
        return Body({name: values if len(values) > 1 else values[0] for name, values in fields.items()},
                    (file.filename or "file", await file.read(), file.content_type or "application/octet-stream"))
    finally:
        await form.close()


def _as_document(body: Body) -> Body:
    """The JSON form of an uploaded page, the only one the providers take."""
    _, content, media_type = body.file
    kind = "image_url" if media_type.startswith("image/") else "document_url"
    url = f"data:{media_type};base64,{base64.b64encode(content).decode()}"
    return Body({**body.fields, "document": {"type": kind, kind: url}})


async def read(request: Request, kind: Kind) -> Body:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if kind.upload and media_type == "multipart/form-data":
        body = await _form(request)
        if kind.id == "ocr":
            body = _as_document(body)
    elif "file" in kind.required:
        raise RouterError(400, f"{kind.label} needs multipart/form-data with a file.", final=True)
    else:
        fields = await read_json(request)
        if not isinstance(fields, dict):
            raise RouterError(400, "The request body must be a JSON object.", final=True)
        body = Body(fields)
    if body.fields.pop("model", None) not in (None, "", AUTO, kind.id, kind.public_id, kind.legacy_id):
        raise RouterError(400, f'Unknown model. Use "{kind.public_id}" for this address.', final=True)
    for name in kind.required:
        if name != "file" and not body.fields.get(name):
            raise RouterError(400, f"{name} is required.", final=True)
    if kind.id == "search":
        search.check(body.fields)
    if kind.id == "image":
        body.fields.setdefault("response_format", "b64_json")  # as LocalRouter; a provider's own link can expire
    return body
