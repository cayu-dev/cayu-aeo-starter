"""What the Answers page reads and does (integrations/http/answers.py)."""

from datetime import UTC, datetime, timedelta

import pytest
from cayu.evals import ScriptedModelProvider
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import build_app
from configuration.settings import configured_provider_choice
from integrations.http import build_router
from operations.passes import new_pass
from operations.workers import _work, run_now, run_task_worker_until_idle


@pytest.fixture
def app():
    return build_app(provider=ScriptedModelProvider([]), session_store=InMemorySessionStore(), task_store=InMemoryTaskStore())


def _client(app):
    web = FastAPI()
    web.include_router(build_router(app, development=True))
    return TestClient(web, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def _ask(client):
    """Ask now on a page that shows the newest state."""

    return client.post("/app/answers/ask", json={"after": client.get("/app/answers").json()["last"]})


def test_the_example_is_there_before_any_pass_and_never_among_real_answers(app, monkeypatch):
    with _client(app) as client:
        before = client.get("/app/answers").json()
        assert before["report"]["sample"] and before["report"]["cells"] and before["last"] is None
        client.portal.call(run_now, app)
        assert client.get("/app/answers").json()["last"]
        monkeypatch.setattr("configuration.aeo.MADE_UP_ANSWERS", False)
        assert client.get("/app/answers").json()["report"] is None


def test_people_who_ask_at_the_same_moment_get_one_pass(app, monkeypatch):
    async def nothing_yet(app):
        return None

    with _client(app) as client:
        monkeypatch.setattr("integrations.http.answers._unfinished", nothing_yet)  # Both looked before either asked.
        first, second = (_ask(client).json() for _ in range(2))
        assert first == second
        client.portal.call(run_now, app)
        assert _ask(client).json() != first  # A later one is a new pass.


def test_a_scheduled_pass_counts_once_it_is_due(app):
    async def queue(when):
        return await app.create_task(new_pass(available_at=when))

    with _client(app) as client:
        client.portal.call(queue, datetime.now(UTC) + timedelta(days=3))
        assert not client.get("/app/answers").json()["asking"]
        late = client.portal.call(queue, datetime.now(UTC) - timedelta(hours=1))
        assert _ask(client).json() == {"task_id": late.id}


def test_a_failed_pass_says_why(app, monkeypatch):
    def broken():
        raise RuntimeError("GitHub said no")

    monkeypatch.setattr("operations.passes.sample_report", broken)
    with _client(app) as client:
        client.portal.call(run_now, app)
        assert client.get("/app/answers").json()["problem"] == "GitHub said no"


def test_an_empty_provider_setting_is_no_provider(monkeypatch):
    monkeypatch.setenv("CAYU_PROVIDER", "")
    assert configured_provider_choice() is None


def test_asking_twice_queues_one_pass(app):
    with _client(app) as client:
        first = _ask(client)
        assert first.status_code == 200, first.text
        assert _ask(client).json() == first.json()
        assert client.get("/app/answers").json()["asking"]


@pytest.mark.parametrize("fails", [False, True])
def test_asking_again_after_a_lost_response_makes_no_second_pass(app, monkeypatch, fails):
    def broken():
        raise RuntimeError("GitHub said no")

    if fails:
        monkeypatch.setattr("operations.passes.sample_report", broken)
    with _client(app) as client:
        shown = {"after": client.get("/app/answers").json()["last"]}
        client.post("/app/answers/ask", json=shown)  # The response never reaches the page.
        client.portal.call(_work, app, run_task_worker_until_idle)
        again = client.post("/app/answers/ask", json=shown)
        assert again.status_code == 409 and "nothing new was asked" in again.json()["detail"]
        now = client.get("/app/answers").json()
        assert not now["asking"] and now["last"] != shown["after"]
        assert _ask(client).status_code == 200  # Once the page shows that pass, a new one is a choice.
