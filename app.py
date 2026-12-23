"""Composition root: builds the application from its parts and does nothing else."""

from collections.abc import Iterable, Mapping

from cayu import CayuApp
from cayu.providers import ModelProvider
from cayu.runtime import SupportsAsyncAclose, SupportsAsyncClose, close_on_failure
from cayu.sessions import SessionStore
from cayu.tasks import TaskStore

from agents.registration import register_agents
import configuration.aeo as settings
from configuration.aeo import github_repository, load_company, load_guidance, monthly_budget
from configuration.providers import (
    assistant_providers,
    configured_provider,
    validate_run_configuration as validate_run_configuration,
)
from configuration.runtime import build_runtime_options
from configuration.storage import build_stores
from integrations.assistants import register_assistants
from operations.passes import pass_type
from policies.review import build_review_policy
from sample.report import sample_report
from tools import approved_suggestion


def build_app(
    *,
    provider: ModelProvider | None = None,
    session_store: SessionStore | None = None,
    task_store: TaskStore | None = None,
    assistants: Mapping[str, ModelProvider] | None = None,
    owned_resources: Iterable[SupportsAsyncClose | SupportsAsyncAclose] = (),
) -> CayuApp:
    """Build a fresh application. Tests pass their own stores, provider and assistants (by provider
    name), which stay theirs; the app closes what it opened here and whatever comes in
    `owned_resources`."""

    # A mistake in a setting or a file stops the start, not the first pass.
    company, guidance = load_company(), load_guidance()
    monthly_budget(), github_repository()
    if settings.MADE_UP_ANSWERS:
        sample_report()
    stores = build_stores(session_store=session_store, task_store=task_store)
    # If a step below raises, the stores opened above are closed before the error propagates.
    with close_on_failure(stores.configured):
        runtime = build_runtime_options()
        app = CayuApp(
            config=runtime.config,
            session_store=stores.session_store,
            task_store=stores.task_store,
            request_footprint=runtime.request_footprint,
            enable_logging=runtime.enable_logging,
            event_sinks=runtime.event_sinks,
            human_review_policy=build_review_policy(),
            owned_resources=(
                *owned_resources,
                *(() if stores.configured is None else (stores.configured,)),
                *runtime.event_sinks,
            ),
        )
        approved_suggestion.connect(app)
        app.register_provider(provider or configured_provider(), default=True)
        app.register_task_type(pass_type())
        register_agents(app, guidance=guidance, provider_override=provider)
        if not settings.MADE_UP_ANSWERS:
            if assistants is None:
                assistants = assistant_providers({assistant.provider for assistant in company.assistants})
            for name, asked in assistants.items():
                # The agent's own model may run at the same provider.
                if name not in app.list_providers():
                    app.register_provider(asked)
            register_assistants(app, company, assistants)
        return app
