"""Minimal local embedding server for MindFlow.

Serves an OpenAI-compatible ``POST /v1/embeddings`` using a
BGE-small-zh-v1.5 ONNX export (512 dims). CLS pooling + L2 normalization,
matching the model's recommended usage.

Run (separate process; not imported by Django):

    EMBED_MODEL_DIR=/srv/mindflow/models/bge-small-zh-v1.5 \
        uvicorn app:app --host 127.0.0.1 --port 8123

The Django client only needs MEMORY_EMBEDDING_URL pointing at this service.
No user text leaves the host.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from tokenizers import Tokenizer

MODEL_DIR = os.environ.get("EMBED_MODEL_DIR", "./bge-small-zh-v1.5")
MODEL_FILE = os.path.join(MODEL_DIR, "model.onnx")
TOKENIZER_FILE = os.path.join(MODEL_DIR, "tokenizer.json")
MAX_LENGTH = int(os.environ.get("EMBED_MAX_LENGTH", "512"))
MODEL_NAME = os.environ.get("EMBED_MODEL_NAME", "bge-small-zh-v1.5")

app = FastAPI(title="MindFlow local embeddings")

_tokenizer: Tokenizer | None = None
_session: ort.InferenceSession | None = None


class EmbeddingRequest(BaseModel):
    input: list[str] | str
    model: str | None = None


def _load() -> None:
    global _tokenizer, _session
    if _tokenizer is not None and _session is not None:
        return
    if not os.path.exists(MODEL_FILE) or not os.path.exists(TOKENIZER_FILE):
        raise RuntimeError(f"model files not found under {MODEL_DIR}")
    _tokenizer = Tokenizer.from_file(TOKENIZER_FILE)
    _tokenizer.enable_truncation(max_length=MAX_LENGTH)
    _session = ort.InferenceSession(MODEL_FILE, providers=["CPUExecutionProvider"])


def _encode(texts: list[str]) -> np.ndarray:
    assert _tokenizer is not None and _session is not None
    encodings = [_tokenizer.encode(text) for text in texts]
    max_len = max(len(enc.ids) for enc in encodings)
    input_ids = np.zeros((len(encodings), max_len), dtype=np.int64)
    attention_mask = np.zeros((len(encodings), max_len), dtype=np.int64)
    for row, enc in enumerate(encodings):
        length = len(enc.ids)
        input_ids[row, :length] = enc.ids
        attention_mask[row, :length] = 1

    input_names = {item.name for item in _session.get_inputs()}
    feeds: dict[str, Any] = {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
    }
    if "token_type_ids" in input_names:
        feeds["token_type_ids"] = np.zeros_like(input_ids)
    feeds = {name: value for name, value in feeds.items() if name in input_names}

    output_name = _session.get_outputs()[0].name
    hidden = _session.run([output_name], feeds)[0]
    # CLS pooling then L2 normalize.
    vectors = hidden[:, 0, :]
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model": MODEL_NAME,
        "dims": int(os.environ.get("EMBED_DIMS", "512")),
    }


@app.post("/v1/embeddings")
def embeddings(request: EmbeddingRequest) -> dict:
    texts = [request.input] if isinstance(request.input, str) else list(request.input)
    if not texts:
        raise HTTPException(status_code=400, detail="input must not be empty")
    try:
        _load()
        vectors = _encode(texts)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"embedding failed: {type(exc).__name__}") from exc
    return {
        "object": "list",
        "model": MODEL_NAME,
        "data": [
            {"object": "embedding", "index": index, "embedding": vector.tolist()}
            for index, vector in enumerate(vectors)
        ],
    }
