"""Install the vector search into a running environment: the steps, and the status.

It needs `sqlite-vec` and the packages of the NLI verifier (`requirements-vector.txt`, the
`vector` group of `pyproject.toml`), the embedding model in the Hugging Face cache, and a Python
that loads SQLite extensions. The commands are the ones of `domain/verify/install.py`.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from typing import Literal

from domain.vectors import embedder, store
from domain.verify import install as verifier_install

REQUIREMENTS = verifier_install.ROOT / "requirements-vector.txt"

Status = Literal["installed", "packages", "missing", "unsupported"]


def install_steps(python: str, *, uv: str | None = None,
                  platform: str = sys.platform) -> list[tuple[str, list[str]]]:
    """Every step of the installation, in order, as (step, command): `torch` (Linux only),
    `packages` and `model`."""
    return verifier_install.install_steps(python, uv=uv, platform=platform, requirements=REQUIREMENTS,
                                          module="domain.vectors.embedder")


def status() -> Status:
    """`installed`: everything is here. `packages`: the model is missing. `missing`: a package
    is missing. `unsupported`: this Python does not load SQLite extensions, so installing
    packages does not help; the remedy is another Python."""
    importlib.invalidate_caches()
    if not store.python_loads_extensions():
        return "unsupported"
    if not embedder.is_installed() or importlib.util.find_spec("sqlite_vec") is None:
        return "missing"
    if not store.extension_loads():
        return "unsupported"
    return "installed" if embedder.model_is_cached() else "packages"
