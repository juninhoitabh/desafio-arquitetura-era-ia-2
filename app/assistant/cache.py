"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Uma resposta só vale para a empresa e para a versão do índice de onde saiu; as duas fazem parte das duas buscas.
"""

import hashlib
import re

import psycopg
from psycopg.types.json import Jsonb

from . import config, db
from .retrieval import INDEX_VERSION


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()


def get_exact(tenant_id: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response FROM answer_cache WHERE tenant_id = %(tenant_id)s AND cache_key = %(key)s "
            f"AND index_version = {INDEX_VERSION}",
            {"tenant_id": tenant_id, "key": exact_key(question)}).fetchone()
    return row[0] if row else None


def get_semantic(tenant_id: str, embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %(vector)s::vector) AS similarity FROM semantic_cache "
            f"WHERE tenant_id = %(tenant_id)s AND index_version = {INDEX_VERSION} "
            "ORDER BY embedding <=> %(vector)s::vector LIMIT 1",
            {"tenant_id": tenant_id, "vector": db.vector_literal(embedding)},
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put(tenant_id: str, index_version: str, question: str, embedding: list[float], response: dict) -> None:
    """Guarda a resposta nos dois caches, na versão do índice que a gerou."""
    with db.connect() as conn, conn.transaction():
        conn.execute(
            "INSERT INTO answer_cache (tenant_id, index_version, cache_key, question, response) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, index_version, cache_key) "
            "DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (tenant_id, index_version, exact_key(question), question, Jsonb(response)),
        )
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, index_version, question, embedding, response) "
            "VALUES (%s, %s, %s, %s::vector, %s)",
            (tenant_id, index_version, question, db.vector_literal(embedding), Jsonb(response)))


def discard_outdated(conn: psycopg.Connection, tenant_id: str) -> None:
    """Apaga o que foi gerado por versões anteriores do índice: já não é servido e guarda texto revogado."""
    for table in ("answer_cache", "semantic_cache"):
        conn.execute(f"DELETE FROM {table} WHERE tenant_id = %(tenant_id)s AND index_version <> {INDEX_VERSION}",
                     {"tenant_id": tenant_id})
