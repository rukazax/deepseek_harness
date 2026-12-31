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
            "01-qwen4-35b-base",
            "02-agent-venus-35b",
            "03-inkling-2-mini",
            "04-qwen3.8-27b-base",
            "05-muse-glimmer-30b-uncensored",
            "06-qwen4-35b-uncensored",
            "07-lfm2.5-24b",
            "08-qwen3.8-27b-uncensored",
            "09-loyal-puli-30b",
            "10-cyber-ornith-9b",
            "neutrino-2",
        ),
        default_aux_model="auto",
    )
)
