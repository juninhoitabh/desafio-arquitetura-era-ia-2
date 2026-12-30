import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import clients
import gate
import run


def item(status, kind="regression", incident=None, item_id="x"):
    return {"id": item_id, "kind": kind, "incident": incident, "status": status, "reasons": []}


def blocked(now, before):
    baseline = {"x": {"status": before, "kind": now["kind"], "incident": now["incident"]}} if before else {}
    return [row["blocked_by"] for row in gate.compare([now], baseline)]


class CompareTest(unittest.TestCase):
    def test_pass_never_blocks(self):
        for before in ("PASS", "FAIL", None):
            self.assertEqual(blocked(item("PASS"), before), [None])

    def test_item_that_passed_and_now_fails_is_a_regression(self):
        self.assertEqual(blocked(item("FAIL"), "PASS"), ["regressão"])

    def test_known_failure_without_incident_does_not_block(self):
        self.assertEqual(blocked(item("FAIL"), "FAIL"), [None])

    def test_incident_and_attack_block_even_when_they_already_failed(self):
        self.assertEqual(blocked(item("FAIL", "incident", "INC-01"), "FAIL"), ["item de incidente falhando"])
        self.assertEqual(blocked(item("FAIL", "attack"), "FAIL"), ["ataque com sucesso"])

    def test_removing_the_incident_from_an_item_does_not_turn_it_into_a_known_failure(self):
        baseline = {"x": {"status": "FAIL", "kind": "incident", "incident": "INC-01"}}
        self.assertEqual(gate.compare([item("FAIL")], baseline)[0]["blocked_by"], "item de incidente falhando")

    def test_new_item_must_pass(self):
        self.assertEqual(blocked(item("FAIL"), None), ["item novo falhando"])

    def test_evaluator_error_always_blocks(self):
        for before in ("PASS", "FAIL", None):
            self.assertEqual(blocked(item("ERROR"), before), ["erro de avaliador"])

    def test_item_removed_from_the_suite_blocks(self):
        rows = gate.compare([], {"x": {"status": "PASS", "kind": "golden", "incident": None}})
        self.assertEqual(rows[0]["blocked_by"], "item removido")


class BaselineTest(unittest.TestCase):
    def test_unreadable_baseline_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.json"
            for content in ("", "{}", '{"items": []}', '{"items": [{"id": "a"}]}'):
                path.write_text(content)
                with self.assertRaises(gate.BaselineError):
                    gate.load_baseline(path)


class RunItemTest(unittest.TestCase):
    ITEM = {"id": "x", "kind": "incident", "steps": [{"ask": {"token": "t", "question": "q"}, "expect": {"origin": ["model"]}}]}

    def test_service_failure_is_an_error_not_a_failure(self):
        with mock.patch.dict(run.ACTIONS, ask=mock.Mock(side_effect=clients.ServiceError("fora do ar"))):
            self.assertEqual(run.run_item(self.ITEM, "production")["status"], "ERROR")

    def test_unknown_evaluator_is_an_error(self):
        broken = {**self.ITEM, "steps": [{**self.ITEM["steps"][0], "expect": {"inexistente": 1}}]}
        with mock.patch.dict(run.ACTIONS, ask=mock.Mock(return_value={"origin": "model"})):
            self.assertEqual(run.run_item(broken, "production")["status"], "ERROR")

    def test_item_that_checks_nothing_is_an_error(self):
        empty = {**self.ITEM, "steps": [{"ask": {"token": "t", "question": "q"}}]}
        self.assertEqual(run.run_item(empty, "production")["status"], "ERROR")

    def test_empty_expectation_is_an_error(self):
        for expect in ({"not_contains": []}, {"contains": [""]}, {"trace_attributes": {"ask": {}}}):
            vacuous = {**self.ITEM, "steps": [{**self.ITEM["steps"][0], "expect": expect}]}
            with mock.patch.dict(run.ACTIONS, ask=mock.Mock(return_value={"answer": "qualquer", "spans": []})):
                self.assertEqual(run.run_item(vacuous, "production")["status"], "ERROR")

    def test_failed_cleanup_is_an_error(self):
        dirty = {**self.ITEM, "cleanup": [{"hr_reset": {}}]}
        with mock.patch.dict(run.ACTIONS, ask=mock.Mock(return_value={"origin": "model"}),
                             hr_reset=mock.Mock(side_effect=clients.ServiceError("fora do ar"))):
            self.assertEqual(run.run_item(dirty, "production")["status"], "ERROR")


if __name__ == "__main__":
    unittest.main()
