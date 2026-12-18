"""Domain tools: one subpackage per domain, behind one interface.

A domain subpackage (`domain/extensions/<domain>/`) defines in its `__init__.py`:

  - `NAME`: the domain name;
  - `ROLES`: a `ToolRoles` value, static by tool name;
  - `activate(workspace)`: a `DomainTools` value, or None when the data of the
    workspace does not satisfy the domain;
  - `describe(workspace)`: a `DomainDescription` value for the Tools tab
    (`domain/extensions/description.py`), for an active and for an inactive domain.

The registry (`domains`, `activate_all`, `roles`) discovers the subpackages, so
the chat code (`services/chat.py`, `domain/chat/postprocess.py`) imports no
domain by name. Adding a domain is adding a subpackage.

A domain runs in a wiki only when the owner enables it by name in
`wiki_config.toml` (`[domains] enabled = ["nutrition"]`, `enabled`). The
`activate` and `describe` of a domain check only the data; the registry applies
the choice of the owner.
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import ModuleType


@dataclass(frozen=True)
class DomainTools:
    """What an active domain adds to a chat agent."""

    tools: list                    # pydantic-ai Tool objects or functions
    prompt: str | None             # appended to the system prompt
    replaces_dataset_tool: bool    # True: create_agent does not register query_dataset


@dataclass(frozen=True)
class ToolRoles:
    """What the post-processing does with the return of a tool, by tool name."""

    evidence: frozenset[str] = field(default_factory=frozenset)  # citable sources (ensure_citation)
    verbatim: frozenset[str] = field(default_factory=frozenset)  # appended to the answer (answer_with_table)


# The generic tools (`domain/chat/*_tools.py`) that return citable evidence.
GENERIC_ROLES = ToolRoles(evidence=frozenset({"read_wiki_page", "query_dataset"}))


@lru_cache(maxsize=1)
def domains() -> dict[str, ModuleType]:
    """The domain subpackages by name, each imported once.

    Raises ValueError when two domains declare the same tool name in their roles.
    """
    found: dict[str, ModuleType] = {}
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if not info.ispkg:
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        found[module.NAME] = module
    _check_unique_tool_names(found)
    return found


def _check_unique_tool_names(found: dict[str, ModuleType]) -> None:
    owner: dict[str, str] = {name: "generic" for name in GENERIC_ROLES.evidence | GENERIC_ROLES.verbatim}
    for name, module in found.items():
        for tool in module.ROLES.evidence | module.ROLES.verbatim:
            if tool in owner and owner[tool] != name:
                raise ValueError(f"tool name {tool!r} is declared by {owner[tool]!r} and by {name!r}")
            owner[tool] = name


def roles() -> ToolRoles:
    """The union of the generic roles and the roles of every domain."""
    evidence, verbatim = set(GENERIC_ROLES.evidence), set(GENERIC_ROLES.verbatim)
    for module in domains().values():
        evidence |= module.ROLES.evidence
        verbatim |= module.ROLES.verbatim
    return ToolRoles(evidence=frozenset(evidence), verbatim=frozenset(verbatim))


def enabled(workspace: Path) -> tuple[str, ...]:
    """The names in `[domains] enabled` of the wiki at `workspace`, as written."""
    from domain.wiki_settings import load_enabled_domains

    return load_enabled_domains(Path(workspace))


def _enabled_modules(workspace: Path) -> list[ModuleType]:
    names = set(enabled(workspace))
    return [module for name, module in domains().items() if name in names]


def activate_all(workspace: Path) -> DomainTools | None:
    """Merge the active domains of `workspace`: tools concatenated, prompts
    joined, `replaces_dataset_tool` true when any domain sets it. A domain is
    active when the wiki enables it (`enabled`) and its data satisfies it
    (`activate`). None when no domain is active."""
    active = [d for d in (m.activate(workspace) for m in _enabled_modules(workspace)) if d is not None]
    if not active:
        return None
    prompts = [d.prompt for d in active if d.prompt]
    return DomainTools(
        tools=[tool for d in active for tool in d.tools],
        prompt="".join(prompts) if prompts else None,
        replaces_dataset_tool=any(d.replaces_dataset_tool for d in active),
    )


# `advisory_base` by (workspace, language): the fingerprint of `datasets/` and of the
# enabled domains, and the result.
_advisory_cache: dict[tuple[str, str], tuple[tuple, tuple]] = {}


def advisory_base(workspace: Path, language: str) -> tuple[tuple[str, ...], tuple]:
    """`(expressions, shapes)` of the advisory requests of the active domains of
    `workspace`, in `language`.

    A domain contributes the `advisory` list of its `intent.<language>.toml` and
    its `ADVISORY_SHAPES[language]`; a domain without them, or not active,
    contributes nothing.

    The pre-retrieval mode asks on every question (`preretrieval.intent_lists`). The
    activation of a domain reads `datasets/` and, in a wiki without its data, writes the
    warnings of its validator: the result is kept while the files of `datasets/` do not
    change (`datasets_fingerprint`)."""
    from domain.datasets.source import datasets_fingerprint

    key = (str(Path(workspace).resolve()), language)
    fingerprint = (datasets_fingerprint(Path(workspace) / "datasets"), enabled(workspace))
    cached = _advisory_cache.get(key)
    if cached is not None and cached[0] == fingerprint:
        return cached[1]
    result = _advisory_base(workspace, language)
    _advisory_cache[key] = (fingerprint, result)
    return result


def _advisory_base(workspace: Path, language: str) -> tuple[tuple[str, ...], tuple]:
    import tomllib

    cues: list[str] = []
    shapes: list = []
    for module in _enabled_modules(workspace):
        if module.activate(workspace) is None:
            continue
        # `domains` imports only packages with an `__init__.py`, which have a file.
        assert module.__file__ is not None
        path = Path(module.__file__).parent / f"intent.{language}.toml"
        if path.is_file():
            cues += [str(c) for c in tomllib.loads(path.read_text(encoding="utf-8")).get("advisory", [])]
        shapes += list(getattr(module, "ADVISORY_SHAPES", {}).get(language, ()))
    return tuple(cues), tuple(shapes)


def describe_all(workspace: Path) -> tuple[tuple, list, tuple[str, ...]]:
    """`(generic tools, domain descriptions, unknown names)` of `workspace`, for the
    Tools tab. Every domain is described; a domain the wiki does not enable has
    `enabled=False` and each of its tools inactive with the reason `NOT_ENABLED`.
    The unknown names are the names in `[domains] enabled` that no domain has."""
    from dataclasses import replace

    from domain.extensions.description import NOT_ENABLED, generic_tools

    names = enabled(workspace)
    active = activate_all(workspace)
    generic = generic_tools(workspace, replaced=bool(active and active.replaces_dataset_tool))
    described = []
    for name, module in domains().items():
        description = module.describe(workspace)
        if name in names:
            described.append(replace(description, enabled=True))
        else:
            tools = tuple(replace(t, active=False, reason=NOT_ENABLED, detail="") for t in description.tools)
            described.append(replace(description, enabled=False, tools=tools))
    unknown = tuple(n for n in names if n not in domains())
    return generic, described, unknown
