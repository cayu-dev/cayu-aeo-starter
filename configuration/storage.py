"""Opens the stores that keep the agent's sessions and tasks.

CAYU_DATABASE_URL selects PostgreSQL, as a deployment needs. Without it they are in local SQLite at
data/cayu.db. The Cayu CLI looks in the same places, so `cayu session` and `cayu task` see the same."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cayu.sessions import SessionStore
from cayu.storage import ApplicationStores, configured_database_url, open_application_stores
from cayu.tasks import TaskStore

from configuration.settings import configured_public_authority_alias_codec

LOCAL_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "cayu.db"


@dataclass(frozen=True, slots=True)
class ProjectStores:
    session_store: SessionStore
    task_store: TaskStore | None
    # What was opened here, for the app to close.
    configured: ApplicationStores | None


def build_stores(*, session_store: SessionStore | None = None, task_store: TaskStore | None = None) -> ProjectStores:
    """The configured stores, except those a test passes in."""

    if session_store is not None and task_store is not None:
        return ProjectStores(session_store, task_store, configured=None)
    configured = open_application_stores(
        configured_database_url(),
        sqlite_path=LOCAL_DATABASE_PATH,
        tasks=task_store is None,
        public_authority_alias_codec=configured_public_authority_alias_codec(),
    )
    return ProjectStores(
        session_store=session_store or configured.session_store,
        task_store=task_store or configured.task_store,
        configured=configured,
    )
