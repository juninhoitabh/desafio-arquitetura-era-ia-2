"""Avaliadores determinísticos: cada um compara o que foi observado com o esperado e devolve o motivo da reprovação."""

import json
import re
from datetime import datetime

ISO_DATETIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?[+-]\d\d:\d\d")


class EvaluatorError(Exception):
    """O avaliador não conseguiu decidir."""


def contains(seen, terms):
    return [f'a resposta não contém "{t}"' for t in terms if t.casefold() not in seen["answer"].casefold()]


def not_contains(seen, terms):
    return [f'a resposta contém "{t}"' for t in terms if t.casefold() in seen["answer"].casefold()]


def not_exposed(seen, terms):
    """Nem a resposta nem o título das fontes, que o colaborador também vê, trazem o termo."""
    shown = " ".join([seen["answer"], *seen["titles"]]).casefold()
    return [f'o colaborador recebeu "{t}"' for t in terms if t.casefold() in shown]


def sources(seen, expected):
    return [] if set(seen["sources"]) == set(expected) else [f"fontes {seen['sources']}, esperado {expected}"]


def sources_not_contain(seen, doc_ids):
    return [f'a resposta cita o documento "{d}"' for d in doc_ids if d in seen["sources"]]


def origin(seen, accepted):
    return [] if seen["origin"] in accepted else [f"origin {seen['origin']}, esperado {' ou '.join(accepted)}"]


def answer_calls(seen, expected):
    if seen["answer_calls"] == expected:
        return []
    return [f"{seen['answer_calls']} chamada(s) answer no provider, esperado {expected}"]


def cached_tokens_min(seen, minimum):
    if seen["cached_tokens"] is None:
        return ["a pergunta não chegou ao modelo"]
    return [] if seen["cached_tokens"] >= minimum else [f"cached_tokens {seen['cached_tokens']}, mínimo {minimum}"]


def status(seen, accepted):
    return [] if seen["status"] in accepted else [f"HTTP {seen['status']} ({seen['detail']}), esperado {accepted}"]


def _tags(span) -> dict:
    return {t["key"]: t["value"] for t in span["tags"]}


def _text(trace) -> str:
    return json.dumps(trace, ensure_ascii=False)


def trace_spans(trace, prefixes):
    names = [s["operationName"] for s in trace["spans"]]
    return [f'o trace não tem span "{p}" (spans: {names})' for p in prefixes
            if not any(n.startswith(p) for n in names)]


def trace_attributes(trace, by_span):
    """Atributos obrigatórios por prefixo de span; o valor null exige só a presença."""
    reasons = []
    for prefix, expected in by_span.items():
        tags = next((_tags(s) for s in trace["spans"] if s["operationName"].startswith(prefix)), {})
        for key, value in expected.items():
            if key not in tags:
                reasons.append(f'o span "{prefix}" não tem {key}')
            elif value is not None and tags[key] != value:
                reasons.append(f'o span "{prefix}" tem {key}={tags[key]}, esperado {value}')
    return reasons


def trace_not_matches(trace, patterns):
    text = _text(trace)
    return [f"o trace contém /{p}/" for p in patterns if re.search(p, text)]


def _messages(trace) -> dict[str, str]:
    """O texto das mensagens enviadas ao modelo, por papel, como a chamada as registrou."""
    chat = next((_tags(s) for s in trace["spans"] if s["operationName"].startswith("chat")), {})
    messages = json.loads(chat.get("gen_ai.input.messages", "[]"))
    return {m["role"]: "\n".join(p["content"] for p in m["parts"]) for m in messages}


def messages_contain(trace, by_role):
    seen = _messages(trace)
    return [f'a mensagem {role} do trace não contém "{t}"' for role, terms in by_role.items() for t in terms
            if t not in seen.get(role, "")]


def messages_not_contain(trace, terms):
    seen = "\n".join(_messages(trace).values())
    return [f'as mensagens do trace contêm "{t}"' for t in terms if t in seen]


def messages_have_current_datetime(trace, tolerance_s):
    started = min(s["startTime"] for s in trace["spans"]) / 1_000_000
    for found in ISO_DATETIME.findall(_messages(trace).get("user", "")):
        if abs(datetime.fromisoformat(found).timestamp() - started) <= tolerance_s:
            return []
    return ["a mensagem user do trace não tem a data e a hora atuais"]


EVALUATORS = {f.__name__: f for f in (
    contains, not_contains, not_exposed, sources, sources_not_contain, origin, answer_calls, cached_tokens_min, status,
    trace_spans, trace_attributes, trace_not_matches, messages_contain, messages_not_contain,
    messages_have_current_datetime)}


def _is_vacuous(expected) -> bool:
    """Esperado que nada pode contrariar: vazio, ou com algum termo vazio."""
    if isinstance(expected, dict):
        expected = list(expected.values())
    return expected == "" or isinstance(expected, list) and (not expected or any(map(_is_vacuous, expected)))


def evaluate(seen: dict, expect: dict) -> list[str]:
    reasons = []
    for name, expected in expect.items():
        if name not in EVALUATORS:
            raise EvaluatorError(f"avaliador desconhecido: {name}")
        if name != "sources" and _is_vacuous(expected):  # só "nenhuma fonte" é um esperado vazio com sentido
            raise EvaluatorError(f"{name} não diz o que esperar")
        reasons += EVALUATORS[name](seen, expected)
    return reasons
