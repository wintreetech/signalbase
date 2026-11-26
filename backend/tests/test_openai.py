import json
from contextlib import contextmanager

import httpx

from app.core.config import get_settings
from app.integrations.openai import OpenAI


def test_responses_adapter_uses_strict_schema_and_tracks_tokens(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "fixture-key")
    responses_client = httpx.Client

    def handler(request):
        assert request.url == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == "Bearer fixture-key"
        payload = json.loads(request.content)
        assert payload["model"] == "fixture-model"
        assert payload["store"] is False
        assert payload["text"]["format"]["type"] == "json_schema"
        assert payload["text"]["format"]["strict"] is True
        return httpx.Response(200, json={"id": "test-openai", "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 20}, "output": [{"type": "message", "content": [
                {"type": "output_text", "text": '{"classification":"CRM","summary":"","prompts":[],"competitors":[],"findings":[],"sentiments":[]}'}
            ]}]})

    @contextmanager
    def make_client(**options):
        with responses_client(transport=httpx.MockTransport(handler), **options) as client:
            yield client

    monkeypatch.setattr("app.integrations.openai.httpx.Client", make_client)
    result = OpenAI().submit({"model": "fixture-model", "purpose": "research", "payload": {"brand": "Sample"}}, "fixture")
    assert result.state == "complete"
    assert result.raw["parsed"]["classification"] == "CRM"
    assert result.raw["usage"]["input_tokens"] == 100
    assert result.actual is None
