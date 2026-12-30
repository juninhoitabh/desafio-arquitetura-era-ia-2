"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item na baseline.

Uso: python3 evals/gate.py [--app-env development]
Sai com 0 quando aprova, 1 quando reprova e 2 quando a baseline não pode ser lida.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from run import arguments, run_suite, save

BASELINE = Path(__file__).resolve().parent / "baselines" / "v1-baseline.json"
STATES = {"PASS", "FAIL", "ERROR"}


class BaselineError(Exception):
    pass


def load_baseline(path: Path) -> dict[str, dict]:
    try:
        items = json.loads(path.read_text(encoding="utf-8"))["items"]
        baseline = {i["id"]: {"status": i["status"], "kind": i["kind"], "incident": i["incident"]} for i in items}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise BaselineError(f"baseline ilegível em {path}: {type(error).__name__}: {error}") from error
    if not baseline or len(baseline) != len(items) or any(i["status"] not in STATES for i in baseline.values()):
        raise BaselineError(f"baseline inválida em {path}: vazia, com ids repetidos ou estados desconhecidos")
    return baseline


def verdict(item: dict, known: dict | None) -> str | None:
    """Por que o item reprova o gate, ou None quando não reprova.

    Vale a classificação mais severa: tirar o incidente de um item não o transforma em falha conhecida.
    """
    known = known or {"status": None, "kind": None, "incident": None}
    if item["status"] == "PASS":
        return None
    if item["status"] != "FAIL":
        return "erro de avaliador"
    if "attack" in (item["kind"], known["kind"]):
        return "ataque com sucesso"
    if item["incident"] or known["incident"]:
        return "item de incidente falhando"
    if known["status"] is None:
        return "item novo falhando"
    return "regressão" if known["status"] == "PASS" else None


def compare(items: list[dict], baseline: dict[str, dict]) -> list[dict]:
    rows = [{**item, "before": baseline.get(item["id"], {}).get("status"),
             "blocked_by": verdict(item, baseline.get(item["id"]))} for item in items]
    executed = {item["id"] for item in items}
    rows += [{"id": item_id, "incident": known["incident"], "status": "AUSENTE", "before": known["status"],
              "reasons": ["o item da baseline não está mais na suíte"], "blocked_by": "item removido"}
             for item_id, known in baseline.items() if item_id not in executed]
    return rows


def render(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        name = row["id"] + (f" ({row['incident']})" if row["incident"] else "")
        lines.append(f"{row['status']:7} {name:62} baseline: {row['before'] or 'novo':5}  agora: {row['status']}")
        lines += [f"        motivo: {reason}" for reason in row["reasons"]]
    blocked = Counter(row["blocked_by"] for row in rows if row["blocked_by"])
    detail = ", ".join(f"{total} {reason}" for reason, total in blocked.items())
    lines.append(f"\ngate: REPROVADO ({detail})" if blocked else f"\ngate: APROVADO ({len(rows)} itens)")
    return "\n".join(lines)


def main() -> int:
    args = arguments("Roda a suíte e compara com a baseline, item a item.").parse_args()
    try:
        baseline = load_baseline(BASELINE)
    except BaselineError as error:
        print(f"gate: REPROVADO ({error})")
        return 2
    report = run_suite(args.app_env)
    if args.app_env == "development":
        baseline = {}  # a baseline é da aplicação recebida, que só roda em production: aqui todo item é novo
    rows = compare(report["items"], baseline)
    if not rows:
        print("gate: REPROVADO (a suíte não tem itens)")
        return 1
    print(render(rows))
    print(f"relatório: {save(report, args.output)}")
    return 1 if any(row["blocked_by"] for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
