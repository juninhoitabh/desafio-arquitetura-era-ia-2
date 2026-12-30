import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from opentelemetry.trace import Span

from . import cache, db, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


def lookup_cache(tenant_id: str, question: str, span: Span) -> tuple[dict | None, str, list[float] | None]:
    """A resposta guardada, de onde ela veio e o embedding da pergunta, quando foi preciso calculá-lo."""
    exact = cache.get_exact(tenant_id, question)
    if exact is not None:
        return exact, "exact_cache", None
    embedding = llm.embed([question])[0]
    semantic = cache.get_semantic(tenant_id, embedding)
    if semantic is not None:
        response, similarity = semantic
        span.set_attribute("app.cache.similarity", similarity)
        return response, "semantic_cache", embedding
    return None, "miss", embedding


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with telemetry.span("ask", {"app.tenant_id": tenant_id, "app.employee_id": x_employee_id or ""}) as span:
        telemetry.set_content(span, "app.question", question)

        # A resposta pessoal depende do colaborador e do estado do RH naquele instante: não lê nem grava cache.
        personal = hr.is_personal(question)
        with telemetry.span("cache.lookup") as lookup:
            cached, origin, embedding = None, "bypass", None
            if not personal:
                cached, origin, embedding = lookup_cache(tenant_id, question, lookup)
            lookup.set_attribute("app.cache.result", origin)
        if cached is not None:
            span.set_attribute("app.origin", origin)
            telemetry.set_content(span, "app.answer", cached["answer"])
            return {**cached, "origin": origin}

        employee = None
        if x_employee_id and personal:
            with telemetry.span("hr.get_employee"):
                employee = hr.get_employee(tenant_id, x_employee_id)
        with telemetry.span("retrieval.search") as search:
            embedding = embedding or llm.embed([question])[0]
            chunks, index_version = retrieval.search(tenant_id, embedding)
            # Texto, e não lista: o Collector só redige atributos de texto.
            search.set_attribute("app.retrieval.document_ids", ",".join(c["doc_id"] for c in chunks))
        text = llm.chat(build_messages(tenant_id, question, chunks, employee))
        answer, cited = parse_model_output(text)

        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}
        if not personal:
            cache.put(tenant_id, index_version, question, embedding, response)

        span.set_attribute("app.origin", "model")
        telemetry.set_content(span, "app.answer", answer)
        return {**response, "origin": "model"}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    try:
        summary = knowledge.publish(tenant_id, body.doc_id, body.title, body.content)
    except knowledge.DocumentRejected as rejected:
        raise HTTPException(status_code=422, detail=f"documento recusado: {rejected}") from rejected
    return {"doc_id": body.doc_id, "reindex": summary}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    summary = knowledge.revoke(tenant_id, doc_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": summary}
