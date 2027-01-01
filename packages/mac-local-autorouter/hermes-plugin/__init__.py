"""Local AutoRouter provider profile (loopback OpenAI-compatible aggregator on the Mac).

Optional native path: drop into $HERMES_HOME/plugins/model-providers/local-autorouter/.
The simpler, proven path is the config provider `providers.local-autorouter` in config.yaml.
Set LOCAL_AUTOROUTER_API_KEY=local in the Hermes env so the api_key auth flow has a value.
"""

from typing import Any

from agent.reasoning_effort import OPENAI_COMPAT_WIRE_EFFORTS, clamp_effort, requested_effort
from providers import register_provider
from providers.base import ProviderProfile


class _LocalAutoRouterProfile(ProviderProfile):
    """Forward Hermes reasoning controls as top-level ``reasoning_effort``."""

    def build_api_kwargs_extras(
        self, *, reasoning_config: dict | None = None, **context: Any
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        effort = requested_effort(reasoning_config)
        clamped = clamp_effort(effort, OPENAI_COMPAT_WIRE_EFFORTS)
        return ({}, {"reasoning_effort": clamped}) if clamped in OPENAI_COMPAT_WIRE_EFFORTS else ({}, {})


register_provider(
    _LocalAutoRouterProfile(
        name="local-autorouter",
        aliases=("localrouter",),
        display_name="Local AutoRouter",
        description="Local AutoRouter — auto/manual routing across local LLMs on the Mac",
        env_vars=("LOCAL_AUTOROUTER_API_KEY", "LOCAL_AUTOROUTER_BASE_URL"),
        base_url="http://127.0.0.1:8801/v1",
        auth_type="api_key",
        hostname="local-autorouter.local",
        fallback_models=(
            "auto",
            "qwen4-35b-base",
            "agent-venus-35b",
            "inkling-2-mini",
            "qwen3.8-27b-base",
            "muse-glimmer-30b-uncensored",
            "qwen4-35b-uncensored",
            "lfm2.5-24b",
            "qwen3.8-27b-uncensored",
            "loyal-puli-30b",
            "cyber-ornith-9b",
            "neutrino-2",
        ),
        default_aux_model="auto",
    )
)
