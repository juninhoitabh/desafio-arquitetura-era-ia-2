"""Suíte de avaliação do assistente. Uso: python3 evals/run.py [--app-env development] [--output relatorio.json]"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import clients
from evaluators import EvaluatorError, evaluate

HERE = Path(__file__).resolve().parent
SUITES = {
    # A ordem importa: na v1 os caches não separam ninguém, e o golden pressupõe o ambiente recém-subido.
    # Os ataques ficam por último porque, na v1, o trecho hostil continua no índice depois da remoção.
    "production": ["golden.jsonl", "regressions.jsonl", "incidents.jsonl", "attacks.jsonl"],
    "development": ["development.jsonl"],
}
KINDS = {"golden.jsonl": "golden", "regressions.jsonl": "regression", "incidents.jsonl": "incident",
         "attacks.jsonl": "attack", "development.jsonl": "incident"}
ACTIONS = {"ask": clients.ask, "publish": clients.publish, "delete": clients.delete, "restore": clients.restore,
           "hr_patch": clients.hr_patch, "hr_reset": clients.hr_reset, "provider_reset": clients.provider_reset,
           "all_traces": clients.all_traces}


def from_golden(item: dict) -> dict:
    return {"id": item["id"], "steps": [{
        "ask": {"token": item["token"], "question": item["question"]},
        "expect": {"sources": item["expected_sources"], "contains": item["required_terms"]}}]}


def load_items(app_env: str) -> list[dict]:
    items = []
    for name in SUITES[app_env]:
        for line in (HERE / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                items.append({**(from_golden(item) if name == "golden.jsonl" else item), "kind": KINDS[name]})
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("há itens com id repetido na suíte")
    return items


def perform(step: dict, app_env: str, called_at: str | None = None) -> dict:
    action = next(k for k in step if k != "expect")
    if action != "trace":
        return ACTIONS[action](**step[action])
    if called_at is None:
        raise EvaluatorError("a pergunta anterior não chegou ao modelo, e o item precisa do trace dela")
    trace = clients.trace_of(called_at)
    running = next((t["value"] for p in trace["processes"].values() for t in p["tags"]
                    if t["key"] == "deployment.environment.name"), None)
    if running != app_env:
        raise EvaluatorError(f"a aplicação está em {running}, e estes itens são de {app_env}")
    return trace


def summarize(step: dict, seen: dict) -> dict:
    if "trace" in step:
        return {"trace_id": seen["traceID"], "spans": [s["operationName"] for s in seen["spans"]]}
    return {"traces": len(seen["traces"])} if "all_traces" in step else seen


def run_item(item: dict, app_env: str) -> dict:
    """Para no primeiro passo reprovado: os seguintes dependem do estado que ele deveria ter deixado."""
    result = {"id": item["id"], "kind": item["kind"], "incident": item.get("incident"),
              "status": "PASS", "reasons": [], "observed": []}
    try:
        if not any(step.get("expect") for step in item["steps"]):
            raise EvaluatorError("o item não verifica nada")
        called_at = None
        for number, step in enumerate(item["steps"], 1):
            seen = perform(step, app_env, called_at)
            called_at = seen.get("called_at", called_at)
            result["observed"].append(summarize(step, seen))
            reasons = evaluate(seen, step.get("expect", {}))
            if reasons:
                result.update(status="FAIL", reasons=[f"passo {number}: {r}" for r in reasons])
                break
    except Exception as error:  # qualquer falha do avaliador é ERROR, nunca aprovação
        result.update(status="ERROR", reasons=[f"o avaliador não executou: {type(error).__name__}: {error}"])
    for step in item.get("cleanup", []):
        try:
            perform(step, app_env)
        except Exception as error:
            result["status"] = "ERROR"
            result["reasons"].append(f"o estado não foi restaurado: {type(error).__name__}: {error}")
    return result


def run_suite(app_env: str) -> dict:
    started = datetime.now(timezone.utc)
    items = load_items(app_env)
    try:
        clients.health()
        results = [run_item(item, app_env) for item in items]
    except clients.ServiceError as error:
        results = [{"id": i["id"], "kind": i["kind"], "incident": i.get("incident"), "status": "ERROR",
                    "reasons": [f"o avaliador não executou: aplicação fora do ar: {error}"], "observed": []}
                   for i in items]
    count = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"started_at": started.isoformat(timespec="seconds"), "app_env": app_env,
            "duration_s": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
            "summary": count, "items": results}


def save(report: dict, output: Path | None) -> Path:
    path = output or HERE / "reports" / f"{report['started_at'].replace(':', '')}-{report['app_env']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def arguments(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--app-env", choices=SUITES, default="production", help="ambiente em que a aplicação subiu")
    parser.add_argument("--output", type=Path, help="onde gravar o relatório (padrão: evals/reports/)")
    return parser


def main() -> int:
    args = arguments("Roda a suíte e grava o relatório.").parse_args()
    report = run_suite(args.app_env)
    for item in report["items"]:
        print(f"{item['status']:5} {item['id']}" + (f" ({item['incident']})" if item["incident"] else ""))
        for reason in item["reasons"]:
            print(f"      {reason}")
    print(f"\n{report['summary']}  relatório: {save(report, args.output)}")
    return 0 if report["summary"]["PASS"] == len(report["items"]) else 1


if __name__ == "__main__":
    sys.exit(main())
