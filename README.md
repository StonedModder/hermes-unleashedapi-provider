# UnleashedAPI for Hermes Agent

Use [UnleashedAPI](https://unleashedapi.com/) as a named model provider in Hermes Agent. This plugin declares a provider profile; it does not replace Hermes's core or add tools, commands, or a Desktop renderer extension.

## Install

Before catalog admission, install the public GitHub source with `hermes plugins install StonedModder/hermes-unleashedapi-provider --enable`. After the catalog entry is merged, use `hermes plugins install unleashedapi --enable`. Installation is per Hermes profile; repeat with `hermes -p PROFILE plugins install unleashedapi --enable` for other profiles.

Create an account at [unleashedapi.com](https://unleashedapi.com/), create an API key in the [account dashboard](https://unleashedapi.com/manage.html), and put it in Hermes's credential manager with `hermes auth add unleashedapi`. Alternatively, set `UNLEASHED_API_KEY` in your shell or your profile's `$HERMES_HOME/.env`. Never commit or paste an API key into this repository. Then select **UnleashedAPI** in `hermes model` or run `hermes chat --provider unleashedapi --model deepseek-v4.1-flash-fast -q 'Say hello'`.

The API base URL is `https://api.unleashedapi.com/v1` and the provider uses Hermes's normal OpenAI-compatible chat-completions transport. Hermes fetches available model IDs from the key-protected `GET /v1/models`. If that request fails, the picker offers only three Free-plan models: `deepseek-v4.1-flash-fast`, `minimax-m3.1-flash`, and `deepseek-v4.1-flash-abliterated`. Other plan-specific models come from the live catalog; your subscription determines which requests you can make. Auxiliary tasks default to `deepseek-v4.1-flash-fast`. No per-model reasoning, vision, or context capabilities are claimed by this plugin.

## Test

With a configured key, run `hermes plugins validate /path/to/hermes-unleashedapi-provider --install-deps`, `hermes doctor`, and the chat command above. A successful response (and a test of a Hermes tool call) is required before claiming live inference works. The automated tests under `tests/` cover registration, credential isolation, live-catalog shape against a local fixture, and request routing without using a billable model.

## Security and disclosure

Installing this plugin executes its `__init__.py` once to register a provider profile. The plugin itself opens no connections, reads no files, starts no processes, collects no telemetry, and writes no credentials. Hermes handles API keys and makes HTTPS requests to `api.unleashedapi.com` for model discovery and chat completions. It stores credentials only through Hermes's normal auth flow. The selected model may be billable or subject to plan limits; see [UnleashedAPI](https://unleashedapi.com/) for current terms. No affiliation with Nous Research is implied by this community plugin.
