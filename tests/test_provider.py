"""Offline self-test against the real Hermes registry, picker and agent.

Run with Hermes's Python runtime and source on PYTHONPATH:
    PYTHONPATH=/path/to/hermes-agent python -m unittest discover -s tests -v
"""

import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import hermes_bootstrap  # Activate the Hermès runtime's managed site-packages.


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
MODEL = "deepseek-v4.1-flash-fast"


class FixtureServer(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.requests.append((self.path, self.headers.get("Authorization"), None))
        if self.path != "/v1/models":
            self.send_error(404)
            return
        data = json.dumps({"object": "list", "data": [{"id": MODEL, "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, self.headers.get("Authorization"), data))
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        if data.get("stream"):
            response = (
                'data: {"id":"fixture","object":"chat.completion.chunk","created":1,'
                '"model":"' + MODEL + '","choices":[{"index":0,'
                '"delta":{"role":"assistant","content":"Hermes plugin fixture OK"},'
                '"finish_reason":null}]}\n\n'
                'data: {"id":"fixture","object":"chat.completion.chunk","created":1,'
                '"model":"' + MODEL + '","choices":[{"index":0,"delta":{},'
                '"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
        else:
            response = json.dumps({
                "id": "fixture", "object": "chat.completion", "created": 1,
                "model": MODEL, "choices": [{"index": 0, "message": {
                    "role": "assistant", "content": "Hermes plugin fixture OK",
                }, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


class ProviderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="unleashed-hermes-test-", dir=PLUGIN_ROOT)
        cls.home = Path(cls.temp.name)
        target = cls.home / "plugins" / "model-providers" / "unleashedapi"
        target.mkdir(parents=True)
        for name in ("__init__.py", "plugin.yaml"):
            shutil.copyfile(PLUGIN_ROOT / name, target / name)
        cls.old_home = os.environ.get("HERMES_HOME")
        cls.old_install = os.environ.get("HERMES_DISABLE_LAZY_INSTALLS")
        os.environ["HERMES_HOME"] = str(cls.home)
        os.environ["HERMES_DISABLE_LAZY_INSTALLS"] = "1"
        from providers import get_provider_profile
        cls.profile = get_provider_profile("unleashedapi")

    @classmethod
    def tearDownClass(cls):
        if cls.old_home is None:
            os.environ.pop("HERMES_HOME", None)
        else:
            os.environ["HERMES_HOME"] = cls.old_home
        if cls.old_install is None:
            os.environ.pop("HERMES_DISABLE_LAZY_INSTALLS", None)
        else:
            os.environ["HERMES_DISABLE_LAZY_INSTALLS"] = cls.old_install
        cls.temp.cleanup()

    def test_registration_picker_and_aliases(self):
        from providers import get_provider_profile
        from hermes_cli.models import list_available_providers, parse_model_input, provider_model_ids
        from hermes_cli.auth import PROVIDER_REGISTRY

        self.assertIs(self.profile, get_provider_profile("unleashed"))
        self.assertIs(self.profile, get_provider_profile("unleashed-api"))
        self.assertEqual(self.profile.api_mode, "chat_completions")
        self.assertEqual(self.profile.base_url, "https://api.unleashedapi.com/v1")
        self.assertEqual(self.profile.env_vars, ("UNLEASHED_API_KEY",))
        self.assertIn("unleashedapi", PROVIDER_REGISTRY)
        self.assertEqual(parse_model_input("unleashed:my-model", "custom"), ("unleashedapi", "my-model"))
        self.assertIn("unleashedapi", {p["id"] for p in list_available_providers()})
        self.assertEqual(provider_model_ids("unleashedapi"), list(self.profile.fallback_models))

    def test_model_catalog_uses_bearer_and_openai_shape(self):
        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        seen = []

        def fetch(request, *, timeout):
            seen.append((request.full_url, request.get_header("Authorization"), timeout))
            return FakeResponse(json.dumps({"data": [{"id": MODEL}, {"id": "minimax-m3.1-flash"}]}).encode())

        with patch("hermes_cli.urllib_security.open_credentialed_url", side_effect=fetch):
            models = self.profile.fetch_models(api_key="fixture-key", timeout=3.0)
        self.assertEqual(models, [MODEL, "minimax-m3.1-flash"])
        self.assertEqual(seen, [("https://api.unleashedapi.com/v1/models", "Bearer fixture-key", 3.0)])

    def test_missing_key_does_not_use_another_providers_credentials(self):
        from hermes_cli.runtime_provider import resolve_runtime_provider
        from hermes_cli.auth_constants import AuthError

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "other-provider-key"}):
            with self.assertRaises(AuthError):
                resolve_runtime_provider(requested="unleashedapi", target_model=MODEL)

    def test_runtime_key_and_agent_chat_over_loopback(self):
        from hermes_cli.runtime_provider import resolve_runtime_provider
        from run_agent import AIAgent
        server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureServer)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        FixtureServer.requests = []
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/v1"
        try:
            runtime = resolve_runtime_provider(
                requested="unleashedapi", explicit_base_url=base,
                explicit_api_key="fixture-key", target_model=MODEL,
            )
            self.assertEqual(runtime["provider"], "unleashedapi")
            self.assertEqual(runtime["api_mode"], "chat_completions")
            self.assertEqual(runtime["api_key"], "fixture-key")
            self.assertEqual(runtime["base_url"], base)
            agent = AIAgent(
                base_url=runtime["base_url"], api_key=runtime["api_key"],
                provider=runtime["provider"], api_mode=runtime["api_mode"],
                model=MODEL, enabled_toolsets=[], skip_context_files=True,
                skip_memory=True, skip_background_review=True, quiet_mode=True,
            )
            try:
                result = agent.run_conversation("Reply briefly")
                self.assertTrue(result["completed"], result)
                self.assertIn("Hermes plugin fixture OK", str(result["messages"][-1]))
            finally:
                agent.close()
            calls = [request for request in FixtureServer.requests if request[0] == "/v1/chat/completions"]
            self.assertTrue(calls, FixtureServer.requests)
            self.assertEqual(calls[0][1], "Bearer fixture-key")
            self.assertEqual(calls[0][2]["model"], MODEL)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
