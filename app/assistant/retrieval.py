from . import config, db

# Identifica o estado do índice de uma empresa: muda quando um documento entra, sai ou é alterado.
INDEX_VERSION = """(
    SELECT md5(COALESCE(string_agg(entry, ',' ORDER BY entry), ''))
    FROM (SELECT DISTINCT doc_id || ':' || doc_hash AS entry FROM chunks WHERE tenant_id = %(tenant_id)s) AS indexed
)"""


def search(tenant_id: str, embedding: list[float], k: int = config.RETRIEVAL_TOP_K) -> tuple[list[dict], str]:
    """Os k trechos da base da empresa mais próximos da pergunta e a versão do índice de onde eles saíram.

    Trechos e versão vêm do mesmo comando: se a base mudar enquanto o modelo responde, a resposta é guardada na
    versão antiga, que ninguém mais consulta.
    """
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT v.version, c.doc_id, c.title, c.content FROM (SELECT {INDEX_VERSION} AS version) AS v "
            "LEFT JOIN LATERAL (SELECT doc_id, title, content, embedding <=> %(vector)s::vector AS distance "
            "FROM chunks WHERE tenant_id = %(tenant_id)s ORDER BY distance LIMIT %(k)s) AS c ON TRUE ORDER BY c.distance",
            {"tenant_id": tenant_id, "vector": db.vector_literal(embedding), "k": k},
        ).fetchall()
    return [{"doc_id": r[1], "title": r[2], "content": r[3]} for r in rows if r[1] is not None], rows[0][0]
