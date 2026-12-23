"""Composition-root contract tests."""

import shutil
import subprocess
from pathlib import Path

import pytest

from cayu.evals import ScriptedModelProvider
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore

from app import build_app


def test_factory_returns_fresh_apps_and_preserves_injected_stores() -> None:
    sessions = InMemorySessionStore()
    tasks = InMemoryTaskStore()
    first = build_app(
        provider=ScriptedModelProvider([]),
        session_store=sessions,
        task_store=tasks,
    )
    second = build_app(
        provider=ScriptedModelProvider([]),
        session_store=InMemorySessionStore(),
        task_store=InMemoryTaskStore(),
    )

    assert first is not second
    assert first.session_store is sessions
    assert first.task_store is tasks


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
@pytest.mark.parametrize("name", ["aeo.toml", "guidance.md"])
def test_what_the_agent_reads_is_deployed_with_it(tmp_path, name) -> None:
    """`cayu cloud deploy` uploads every file `.gitignore` doesn't leave out."""

    root = Path(__file__).parents[1]
    assert (root / name).is_file()
    subprocess.run(["git", "init", "--quiet", tmp_path], check=True)
    shutil.copy(root / ".gitignore", tmp_path)
    ignored = subprocess.run(["git", "-C", tmp_path, "check-ignore", "--quiet", name])
    assert ignored.returncode == 1
