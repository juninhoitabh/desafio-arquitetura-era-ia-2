import json

import httpx
from opentelemetry.trace import SpanKind

from . import config, telemetry

_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def _attributes(operation: str, model: str) -> dict:
    return {"gen_ai.operation.name": operation, "gen_ai.provider.name": "openai", "gen_ai.request.model": model}


def _message(role: str, text: str) -> dict:
    return {"role": role, "parts": [{"type": "text", "content": text}]}


def chat(messages: list[dict]) -> str:
    """Devolve o texto gerado."""
    with telemetry.span(f"chat {config.CHAT_MODEL}", _attributes("chat", config.CHAT_MODEL), SpanKind.CLIENT) as span:
        telemetry.set_content(span, "gen_ai.input.messages", json.dumps(
            [_message(m["role"], m["content"]) for m in messages], ensure_ascii=False))
        response = _client.post("/chat/completions", json={"model": config.CHAT_MODEL, "messages": messages})
        response.raise_for_status()
        body = response.json()
        text = body["choices"][0]["message"]["content"]
        usage = body["usage"]
        span.set_attribute("gen_ai.usage.input_tokens", usage["prompt_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", usage["completion_tokens"])
        span.set_attribute("gen_ai.usage.cache_read.input_tokens", usage["prompt_tokens_details"]["cached_tokens"])
        telemetry.set_content(span, "gen_ai.output.messages", json.dumps(
            [_message("assistant", text)], ensure_ascii=False))
        return text


def embed(texts: list[str]) -> list[list[float]]:
    name = f"embeddings {config.EMBEDDING_MODEL}"
    with telemetry.span(name, _attributes("embeddings", config.EMBEDDING_MODEL), SpanKind.CLIENT) as span:
        response = _client.post("/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts})
        response.raise_for_status()
        body = response.json()
        span.set_attribute("gen_ai.usage.input_tokens", body["usage"]["prompt_tokens"])
        return [item["embedding"] for item in sorted(body["data"], key=lambda item: item["index"])]
