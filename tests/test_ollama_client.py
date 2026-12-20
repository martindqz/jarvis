"""Tests du client Ollama, avec un faux serveur (aucun Ollama nécessaire)."""

import json
from typing import Any

import httpx
import pytest

from jarvis.ollama_client import OllamaClient, OllamaError


def fake_ollama(
    handler_responses: dict[str, dict[str, Any]], requests: list[httpx.Request]
) -> OllamaClient:
    """Un client branché sur un faux serveur qui répond selon le chemin demandé."""

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=handler_responses[request.url.path])

    return OllamaClient("http://ollama.test", transport=httpx.MockTransport(handler))


def test_chat_sends_options_and_reads_metrics() -> None:
    requests: list[httpx.Request] = []
    client = fake_ollama(
        {
            "/api/chat": {
                "message": {"content": "Bonjour."},
                "load_duration": 2_500_000_000,
                "prompt_eval_count": 3000,
                "prompt_eval_duration": 10_000_000_000,
                "eval_count": 250,
                "eval_duration": 25_000_000_000,
            }
        },
        requests,
    )
    result = client.chat("qwen3.5:9b", "Salut", num_ctx=8192, num_predict=250, keep_alive="30m")

    sent = json.loads(requests[0].content)
    assert sent["think"] is False
    assert sent["stream"] is False
    assert sent["keep_alive"] == "30m"
    assert sent["options"] == {"num_ctx": 8192, "num_predict": 250}
    assert result.text == "Bonjour."
    assert result.load_seconds == 2.5
    assert result.prompt_tokens == 3000
    assert result.prompt_seconds == 10.0
    assert result.output_tokens == 250
    assert result.output_seconds == 25.0


def test_embed_returns_vectors() -> None:
    requests: list[httpx.Request] = []
    client = fake_ollama({"/api/embed": {"embeddings": [[0.1, 0.2], [0.3, 0.4]]}}, requests)
    assert client.embed("qwen3-embedding:0.6b", ["a", "b"]) == [[0.1, 0.2], [0.3, 0.4]]
    assert json.loads(requests[0].content)["input"] == ["a", "b"]


def test_unload_sets_keep_alive_zero() -> None:
    requests: list[httpx.Request] = []
    client = fake_ollama({"/api/generate": {}}, requests)
    client.unload("qwen3.5:9b")
    assert json.loads(requests[0].content) == {"model": "qwen3.5:9b", "keep_alive": 0}


def test_error_status_raises() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(404, text="model not found"))
    client = OllamaClient("http://ollama.test", transport=transport)
    with pytest.raises(OllamaError, match="404"):
        client.embed("absent", ["a"])


def test_unreachable_server_raises() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connexion refusée", request=request)

    client = OllamaClient("http://ollama.test", transport=httpx.MockTransport(refuse))
    with pytest.raises(OllamaError, match="injoignable"):
        client.version()


def test_chat_stream_yields_pieces_until_done() -> None:
    lines = [
        {"message": {"content": "Bon"}, "done": False},
        {"message": {"content": "jour"}, "done": False},
        {"message": {"content": ""}, "done": True},
    ]
    body = "\n".join(json.dumps(line) for line in lines)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=body)

    client = OllamaClient("http://ollama.test", transport=httpx.MockTransport(handler))
    messages = [{"role": "user", "content": "Salut"}]
    pieces = list(
        client.chat_stream("qwen3.5:9b", messages, num_ctx=8192, num_predict=600, keep_alive="30m")
    )
    assert pieces == ["Bon", "jour"]
    sent = json.loads(requests[0].content)
    assert sent["stream"] is True
    assert sent["think"] is False
    assert sent["messages"] == messages


def test_chat_stream_error_line_raises() -> None:
    transport = httpx.MockTransport(
        lambda _: httpx.Response(200, text=json.dumps({"error": "modèle absent"}))
    )
    client = OllamaClient("http://ollama.test", transport=transport)
    with pytest.raises(OllamaError, match="modèle absent"):
        list(client.chat_stream("x", [], num_ctx=1, num_predict=1, keep_alive="1m"))
