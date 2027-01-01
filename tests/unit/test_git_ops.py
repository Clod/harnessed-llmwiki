"""Tests for domain/tools/git_ops — step 2.7."""

import subprocess
from pathlib import Path

import pytest

from domain.tools.git_ops import auto_commit, autocommit_enabled, ensure_history, init_wiki_repo


def _git(args: list[str], cwd: Path) -> str:
    return subprocess.run(
        ["git"] + args, cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_init_wiki_repo_creates_git_dir(tmp_path: Path) -> None:
    init_wiki_repo(tmp_path)
    assert (tmp_path / ".git").is_dir()


def test_init_wiki_repo_creates_gitignore(tmp_path: Path) -> None:
    init_wiki_repo(tmp_path)
    gitignore = tmp_path / ".gitignore"
    assert gitignore.exists()
    assert ".llmwiki/" in gitignore.read_text()


def test_init_wiki_repo_idempotent(tmp_path: Path) -> None:
    init_wiki_repo(tmp_path)
    init_wiki_repo(tmp_path)  # must not raise
    assert (tmp_path / ".git").is_dir()


def test_auto_commit_creates_commit(tmp_path: Path) -> None:
    init_wiki_repo(tmp_path)
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "page.md").write_text("# Page\n")
    auto_commit(tmp_path, "test: add page")
    log = _git(["log", "--oneline"], tmp_path)
    assert "test: add page" in log


def test_auto_commit_silent_on_nothing_to_commit(tmp_path: Path) -> None:
    init_wiki_repo(tmp_path)
    (tmp_path / "wiki").mkdir()
    auto_commit(tmp_path, "first commit")
    auto_commit(tmp_path, "second commit — nothing new")  # must not raise


# ── WIKI_AUTOCOMMIT opt-out ───────────────────────────────────────────────────


def test_autocommit_enabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("WIKI_AUTOCOMMIT", raising=False)
    assert autocommit_enabled() is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off", "FALSE", " Off "])
def test_autocommit_disabled_by_falsy_env(monkeypatch, value: str) -> None:
    monkeypatch.setenv("WIKI_AUTOCOMMIT", value)
    assert autocommit_enabled() is False


def test_disabled_init_skips_git(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "0")
    init_wiki_repo(tmp_path)
    assert not (tmp_path / ".git").exists()
    assert not (tmp_path / ".gitignore").exists()


def test_disabled_auto_commit_is_noop(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "0")
    # Manually set up a repo with a seed commit (bypassing the gated init).
    for args in (
        ["init"],
        ["config", "user.email", "t@t"],
        ["config", "user.name", "t"],
    ):
        subprocess.run(["git"] + args, cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "seed.txt").write_text("x")
    _git(["add", "-A"], tmp_path)
    _git(["commit", "-m", "seed"], tmp_path)
    # A wiki change + disabled auto_commit must NOT create a new commit.
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "page.md").write_text("# Page\n")
    auto_commit(tmp_path, "should not be committed")  # must not raise
    log = _git(["log", "--oneline"], tmp_path)
    assert "should not be committed" not in log
    assert "seed" in log


# ── git is optional: a missing/failing git must not fail an ingest ────────────


def test_missing_git_does_not_raise(monkeypatch, tmp_path: Path) -> None:
    # Simulate git not installed: every git invocation raises FileNotFoundError.
    def _boom(*_a, **_k):
        raise FileNotFoundError("git: command not found")

    monkeypatch.setattr("domain.tools.git_ops._run", _boom)

    init_wiki_repo(tmp_path)            # must not raise
    assert not (tmp_path / ".git").exists()
    (tmp_path / "wiki").mkdir()
    auto_commit(tmp_path, "skipped")   # must not raise
    assert not (tmp_path / ".git").exists()


def test_git_command_error_is_swallowed(monkeypatch, tmp_path: Path) -> None:
    def _boom(*_a, **_k):
        raise subprocess.CalledProcessError(1, ["git"])

    monkeypatch.setattr("domain.tools.git_ops._run", _boom)

    init_wiki_repo(tmp_path)   # must not raise
    auto_commit(tmp_path, "x")  # must not raise


# ── ensure_history: the point before the first change ────────────────────────

def _wiki_folder(root: Path) -> Path:
    (root / "wiki").mkdir(parents=True)
    (root / "wiki" / "page.md").write_text("# Page\n", encoding="utf-8")
    return root


def test_ensure_history_commits_the_current_state_once(tmp_path: Path) -> None:
    workspace = _wiki_folder(tmp_path)
    ensure_history(workspace)
    (workspace / "wiki" / "page.md").write_text("# Changed\n", encoding="utf-8")
    ensure_history(workspace)
    assert _git(["log", "--format=%s"], workspace) == "start of history: the wiki before its first change"
    assert _git(["show", "HEAD:wiki/page.md"], workspace) == "# Page"


def test_ensure_history_leaves_a_repository_with_commits_alone(tmp_path: Path) -> None:
    workspace = _wiki_folder(tmp_path)
    init_wiki_repo(workspace)
    auto_commit(workspace, "own commit")
    (workspace / "wiki" / "page.md").write_text("# Changed\n", encoding="utf-8")
    ensure_history(workspace)
    assert _git(["log", "--format=%s"], workspace) == "own commit"


def test_ensure_history_inside_another_repository_creates_the_wikis_own(tmp_path: Path) -> None:
    """Without its own `.git`, git reports the HEAD of the enclosing repository."""
    init_wiki_repo(tmp_path)
    _git(["add", ".gitignore"], tmp_path)
    _git(["commit", "-m", "outer"], tmp_path)
    (tmp_path / "README").write_text("staged by the user\n", encoding="utf-8")
    _git(["add", "README"], tmp_path)
    outer = _git(["rev-parse", "HEAD"], tmp_path)
    workspace = _wiki_folder(tmp_path / "wikis" / "tales")

    ensure_history(workspace)

    assert (workspace / ".git").is_dir()
    assert _git(["show", "HEAD:wiki/page.md"], workspace) == "# Page"
    assert _git(["rev-parse", "HEAD"], tmp_path) == outer
    assert _git(["diff", "--cached", "--name-only"], tmp_path) == "README"


def test_ensure_history_creates_no_repository_with_autocommit_off(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("WIKI_AUTOCOMMIT", "0")
    ensure_history(_wiki_folder(tmp_path))
    assert not (tmp_path / ".git").exists()


def test_ensure_history_does_not_commit_when_the_repository_cannot_be_created(monkeypatch, tmp_path: Path) -> None:
    """A failed `git init` must not leave the commit to an enclosing repository."""
    commits: list[str] = []
    monkeypatch.setattr("domain.tools.git_ops.init_wiki_repo", lambda _workspace: None)
    monkeypatch.setattr("domain.tools.git_ops.auto_commit", lambda _workspace, message: commits.append(message))
    ensure_history(_wiki_folder(tmp_path))
    assert commits == []
