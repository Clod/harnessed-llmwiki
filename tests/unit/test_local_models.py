"""The two local models never load at the same time.

`transformers` changes the default dtype of torch, a global setting, while it loads a
model, so two loads at once can leave a model with weights of two types. The test uses a
simulated `transformers`: it needs neither the package nor a model.
"""

import sys
import threading
import types

from domain.vectors.embedder import LocalEmbedder
from domain.verify.nli import LocalNliVerifier


class FakeTransformers(types.ModuleType):
    """A `transformers` that records whether two threads were inside it at once.

    The first thread to enter waits for a second one: a second thread can enter only if
    nothing serializes the two loads. The import of a name counts as part of the load.
    """

    def __init__(self):
        super().__init__("transformers")
        self.overlapped = threading.Event()
        self._guard = threading.Lock()
        self._inside: set[int] = set()

    def _work(self):
        me = threading.get_ident()
        with self._guard:
            self._inside.add(me)
            if len(self._inside) > 1:
                self.overlapped.set()
        self.overlapped.wait(0.2)
        with self._guard:
            self._inside.discard(me)

    def __getattr__(self, name):
        if not name.startswith("Auto"):
            raise AttributeError(name)
        self._work()

        def from_pretrained(*_args, **_kwargs):
            self._work()
            model = types.SimpleNamespace(
                config=types.SimpleNamespace(id2label={0: "entailment"}))
            model.eval = lambda: model
            return model

        return types.SimpleNamespace(from_pretrained=from_pretrained)


def test_the_verifier_and_the_embedder_do_not_load_at_the_same_time(monkeypatch):
    fake = FakeTransformers()
    monkeypatch.setitem(sys.modules, "transformers", fake)
    verifier, embedder = LocalNliVerifier(), LocalEmbedder()
    threads = [threading.Thread(target=model._load) for model in (verifier, embedder)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not fake.overlapped.is_set()
    assert verifier._model is not None
    assert embedder._model is not None
