"""The embedding model: it turns a text into a vector, a list of numbers.

Two texts about the same subject get close vectors, also when they share no word. The vector
search compares the vector of the question with the vector of each fragment.

Model: `intfloat/multilingual-e5-small`, fixed. It is multilingual (the wikis are in Spanish
and English), it gives 384 numbers per text, and its weights take about 470 MB. It reads 512
tokens: the end of a longer fragment does not count. The model was trained with a prefix that
says what each text is, `query: ` or `passage: `.

`transformers` and `torch` are optional (group `vector`), so they are imported inside the
functions, as in `domain/verify/nli.py`.
"""

from __future__ import annotations

import importlib.util
import threading
from collections.abc import Sequence
from typing import Any, Protocol

MODEL_NAME = "intfloat/multilingual-e5-small"
# The files the embedder loads. The repository also holds the same weights in other formats.
MODEL_FILES = ["*.json", "model.safetensors", "sentencepiece.bpe.model"]
DIMENSIONS = 384
BATCH_SIZE = 16
_MAX_TOKENS = 512


class Embedder(Protocol):
    """What the vector search needs of an embedding model. A test passes a simulated one."""

    # Stored next to each vector: vectors of two models cannot be compared.
    name: str

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per fragment, in the order of `texts`."""
        ...

    def query(self, text: str) -> list[float]:
        """The vector of a question."""
        ...


def is_installed() -> bool:
    """True if `transformers` and `torch` can be imported."""
    return all(importlib.util.find_spec(m) is not None for m in ("transformers", "torch"))


def model_is_cached(model_name: str = MODEL_NAME) -> bool:
    """True if the files of the model are in the local Hugging Face cache."""
    try:
        from huggingface_hub import (  # pyright: ignore[reportMissingImports]  # optional package (group verify)
            snapshot_download,
        )

        snapshot_download(model_name, local_files_only=True, allow_patterns=MODEL_FILES)
        return True
    except Exception:  # noqa: BLE001 — any failure means the model is not cached
        return False


def download_model(model_name: str = MODEL_NAME) -> str:
    """Download the files of the model into the Hugging Face cache; return its local folder."""
    from huggingface_hub import (  # pyright: ignore[reportMissingImports]  # optional package (group verify)
        snapshot_download,
    )

    return snapshot_download(model_name, allow_patterns=MODEL_FILES)


class LocalEmbedder:
    """The embedding model, run in-process on the CPU. It loads on first use."""

    def __init__(self, model_name: str = MODEL_NAME, *, batch_size: int = BATCH_SIZE) -> None:
        self.name = model_name
        self.batch_size = batch_size
        # The tokenizer and the model of `transformers`, an optional package: `_load` sets them.
        self._tokenizer: Any = None
        self._model: Any = None
        self._lock = threading.Lock()

    def _load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            from transformers import (  # pyright: ignore[reportMissingImports]  # optional package (group verify)
                AutoModel,
                AutoTokenizer,
            )

            self._tokenizer = AutoTokenizer.from_pretrained(self.name, local_files_only=True)
            # Assigned last: another thread reads `_model` to know that both are ready.
            self._model = AutoModel.from_pretrained(self.name, local_files_only=True).eval()

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        import torch  # pyright: ignore[reportMissingImports]  # optional package (group verify)

        self._load()
        vectors: list[list[float]] = []
        for first in range(0, len(texts), self.batch_size):
            batch = self._tokenizer(list(texts[first:first + self.batch_size]), padding=True,
                                    truncation=True, max_length=_MAX_TOKENS, return_tensors="pt")
            with torch.inference_mode():
                hidden = self._model(**batch).last_hidden_state
            # The vector of the text is the average of the vectors of its tokens, without padding.
            mask = batch["attention_mask"].unsqueeze(-1).float()
            mean = (hidden * mask).sum(dim=1) / mask.sum(dim=1)
            vectors.extend(torch.nn.functional.normalize(mean, dim=-1).tolist())
        return vectors

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([f"passage: {text}" for text in texts])

    def query(self, text: str) -> list[float]:
        return self._embed([f"query: {text}"])[0]
