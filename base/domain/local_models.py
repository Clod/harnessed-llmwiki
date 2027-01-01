"""What the two local models share: the NLI verifier (`domain/verify/nli.py`) and the
embedding model (`domain/vectors/embedder.py`).
"""

from __future__ import annotations

import threading

# Held while a local model imports `transformers` and loads. `transformers` changes the
# default dtype of torch, a global setting, while it loads a model, and its lazy imports
# fail in a second thread: two loads at once raise `ImportError`, or leave a model with
# weights of two types until the process restarts.
load_lock = threading.Lock()
