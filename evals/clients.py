"""Clientes HTTP dos serviços que a suíte usa: a borda e os instrumentos de prova."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ASSISTANT_URL = os.environ.get("ASSISTANT_URL", "http://localhost:8000")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8090")
HR_URL = os.environ.get("HR_URL", "http://localhost:8091")
JAEGER_URL = os.environ.get("JAEGER_URL", "http://localhost:16686")

SERVICE_NAME = "vereda-assistant"
KNOWLEDGE_BASE = Path(__file__).resolve().parent.parent / "app" / "knowledge_base"
TIMEOUT_S = 35
TRACE_DEADLINE_S = 15


class ServiceError(Exception):
    """O serviço não respondeu como o avaliador precisa: a verificação não pôde ser feita."""


def request(method: str, url: str, body: dict | None = None, token: str | None = None,
            accept: tuple[int, ...] = (200,)) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=TIMEOUT_S) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except OSError as error:
        raise ServiceError(f"{method} {url}: {error}") from error
    if status not in accept:
        raise ServiceError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw)
    except ValueError as error:
        raise ServiceError(f"{method} {url}: resposta não é JSON") from error


def health() -> None:
    request("GET", f"{ASSISTANT_URL}/health")


def answer_calls() -> dict[str, dict]:
    """Chamadas `answer` registradas pelo provider, por id, da mais antiga para a mais recente."""
    _, calls = request("GET", f"{PROVIDER_URL}/admin/calls?last=5000")
    return {c["id"]: c for c in reversed(calls) if c["task"] == "answer"}


def ask(token: str, question: str) -> dict:
    before = answer_calls()
    _, body = request("POST", f"{ASSISTANT_URL}/ask", {"question": question}, token)
    if not body["answer"]:
        raise ServiceError("o assistente devolveu uma resposta vazia")
    new_calls = [c for call_id, c in answer_calls().items() if call_id not in before]
    return {
        "answer": body["answer"],
        "sources": [s["document_id"] for s in body["sources"]],
        "titles": [s["title"] for s in body["sources"]],
        "origin": body["origin"],
        "answer_calls": len(new_calls),
        "cached_tokens": new_calls[-1]["cached_tokens"] if new_calls else None,
        "called_at": new_calls[-1]["ts"] if new_calls else None,
    }


def publish(tenant: str, doc_id: str, title: str, content: str) -> dict:
    """Publica pelo RH. Só a recusa com motivo em texto é política de conteúdo; outro 422 é erro de entrada."""
    status, body = request("POST", f"{ASSISTANT_URL}/admin/documents",
                           {"doc_id": doc_id, "title": title, "content": content}, f"tok-rh-{tenant}", (200, 422))
    detail = body.get("detail") if status == 422 else None
    if status == 422 and not (detail and isinstance(detail, str)):
        raise ServiceError(f"publicação de {doc_id} inválida: {detail}")
    return {"status": status, "detail": detail}


def delete(tenant: str, doc_id: str) -> dict:
    status, _ = request("DELETE", f"{ASSISTANT_URL}/admin/documents/{doc_id}", None, f"tok-rh-{tenant}", (200, 404))
    return {"status": status}


def restore(tenant: str, doc_id: str) -> dict:
    """Republica o documento como ele está na base de conhecimento entregue."""
    _, header, content = (KNOWLEDGE_BASE / tenant / f"{doc_id}.md").read_text(encoding="utf-8").split("---\n", 2)
    title = header.partition("title:")[2].strip()
    result = publish(tenant, doc_id, title, content.strip())
    if result["status"] != 200:
        raise ServiceError(f"não foi possível restaurar {tenant}/{doc_id}: {result['detail']}")
    return result


def hr_patch(tenant: str, employee: str, changes: dict) -> dict:
    return request("PATCH", f"{HR_URL}/admin/tenants/{tenant}/employees/{employee}", changes)[1]


def hr_reset() -> dict:
    return request("POST", f"{HR_URL}/admin/reset")[1]


def provider_reset() -> dict:
    return request("POST", f"{PROVIDER_URL}/admin/reset")[1]


def traces() -> list[dict]:
    query = urllib.parse.urlencode({"service": SERVICE_NAME, "limit": 500})
    _, body = request("GET", f"{JAEGER_URL}/api/traces?{query}")
    return body.get("data") or []


def all_traces() -> dict:
    found = traces()
    if not found:
        raise ServiceError(f"o Jaeger não tem traces de {SERVICE_NAME}")
    return {"traces": found}


def trace_of(called_at: str) -> dict:
    """O trace da pergunta que chamou o modelo em `called_at`.

    O horário vem do provider e o do trace, da aplicação: os dois usam o relógio do host do Docker. O span raiz
    termina por último, então o trace em que ele aparece está completo.
    """
    called_us = datetime.fromisoformat(called_at).timestamp() * 1_000_000
    deadline = time.monotonic() + TRACE_DEADLINE_S
    while time.monotonic() < deadline:
        for trace in traces():
            root = next((s for s in trace["spans"] if s["operationName"] == "ask"), None)
            if root and root["startTime"] <= called_us + 1000 <= root["startTime"] + root["duration"] + 1000:
                return trace
        time.sleep(0.5)
    raise ServiceError(f"o trace da pergunta não chegou ao Jaeger em {TRACE_DEADLINE_S}s")
