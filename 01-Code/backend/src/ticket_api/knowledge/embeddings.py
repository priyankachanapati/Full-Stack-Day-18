"""Turns text into vectors. The model runs locally (no API key, no paid service, no text leaves the
machine)."""

from typing import Protocol

MODEL_NAME = "all-MiniLM-L6-v2"


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class MiniLmEmbedder:
    """sentence-transformers/all-MiniLM-L6-v2 as ONNX (384 dimensions, normalised vectors), run with
    onnxruntime
    through the embedding function that ships with ChromaDB. The model files (about 80 MB) are
    downloaded once
    to ~/.cache/chroma/onnx_models on first use; after that it works offline."""

    name = MODEL_NAME

    def __init__(self) -> None:
        self._function = None

    def _load(self):
        if self._function is None:
            from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

            self._function = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
        return self._function

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in vector] for vector in self._load()(texts)]
