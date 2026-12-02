import io
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from app import openrouter


def test_codex_responses_adapter_pins_model_and_streams_budgeted_request(monkeypatch):
    calls = []
    key = "test-only"
    model = "openai/gpt-6.1-terra"
    stream = b"event: response.completed\ndata: {}\n\n"
    monkeypatch.setenv("OPENROUTER_KEY", key)

    class Upstream:
        def __init__(self, host, timeout):
            assert host == "openrouter.ai"

        def request(self, method, path, body, headers):
            assert (method, path) == ("POST", "/api/v1/responses")
            assert headers["Authorization"] == f"Bearer {key}"
            calls.append(json.loads(body))

        def getresponse(self):
            response = io.BytesIO(stream)
            response.status = 200
            response.getheader = {"Content-Type": "text/event-stream"}.get
            return response

        def close(self):
            pass

    monkeypatch.setattr(openrouter, "HTTPSConnection", Upstream)
    with openrouter.codex_responses_url(model) as base:

        def post(chosen, token):
            return urlopen(
                Request(
                    base + "/responses",
                    data=json.dumps({"model": chosen, "stream": True}).encode(),
                    headers={"Authorization": f"Bearer {token}"},
                ),
                timeout=3,
            )

        with pytest.raises(HTTPError, match="403"):
            post(model, "wrong-key")
        with pytest.raises(HTTPError, match="400"):
            post("other-model", key)
        with post(model, key) as response:
            assert response.read() == stream
    assert calls == [
        {
            "model": model,
            "stream": True,
            "max_output_tokens": int(os.environ.get("MEAL_MAX_OUTPUT_TOKENS", "32768")),
        }
    ]
