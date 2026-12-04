"""UnleashedAPI's OpenAI-compatible model-provider profile for Hermes Agent."""

from providers import register_provider
from providers.base import ProviderProfile


register_provider(ProviderProfile(
    name="unleashedapi",
    aliases=("unleashed", "unleashed-api"),
    catalog_aliases=True,
    display_name="UnleashedAPI",
    description="UnleashedAPI — open-weight models through one API",
    signup_url="https://unleashedapi.com/",
    env_vars=("UNLEASHED_API_KEY",),
    base_url="https://api.unleashedapi.com/v1",
    auth_type="api_key",
    # All fallback choices are available on the Free plan. The authenticated
    # /v1/models response supplies the up-to-date full catalog when available.
    fallback_models=(
        "deepseek-v4.1-flash-fast",
        "minimax-m3.1-flash",
        "deepseek-v4.1-flash-abliterated",
    ),
    default_aux_model="deepseek-v4.1-flash-fast",
))
