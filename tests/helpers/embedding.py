"""A simulated embedding model: no download, no `torch`.

Each text becomes a vector of three numbers, one per subject: how many words of that subject
it holds. Two texts with no word in common get close vectors when they share the subject,
which is what the real model does and the keyword search does not.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

SUBJECTS = (
    {"reina", "castigaron", "castigo", "zapatos", "hierro", "bailar"},
    {"enanos", "minas", "metal", "trabajo"},
    {"plazo", "banco", "interés", "depósito"},
)


class FakeEmbedder:
    """`SUBJECTS` as dimensions. `calls` holds the number of texts of each `passages` call."""

    def __init__(self, name: str = "fake") -> None:
        self.name = name
        self.calls: list[int] = []

    def _vector(self, text: str) -> list[float]:
        words = re.findall(r"\w+", text.lower())
        # The small constant keeps a text about no subject away from the zero vector, whose
        # cosine distance is undefined.
        return [0.01 + sum(word in subject for word in words) for subject in SUBJECTS]

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(len(texts))
        return [self._vector(text) for text in texts]

    def query(self, text: str) -> list[float]:
        return self._vector(text)
