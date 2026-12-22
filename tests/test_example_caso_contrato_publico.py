"""The public-contract use case: RESULTADO.md must match the current served behavior."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "caso-contrato-publico"


def _module() -> dict:
    return runpy.run_path(str(EXAMPLE / "demonstrar.py"), run_name="example")


def test_result_document_matches_the_current_served_behavior(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("ATTRACTOR_AUDIT_DB", str(tmp_path / "audit.sqlite3"))
    module = _module()
    scenario = json.loads((EXAMPLE / "cenario.json").read_text(encoding="utf-8"))
    expected = (EXAMPLE / "RESULTADO.md").read_text(encoding="utf-8")
    rendered = module["render"](scenario, module["run_check"](scenario))
    assert rendered == expected, (
        "examples/caso-contrato-publico/RESULTADO.md is stale: run demonstrar.py, review the "
        "difference and update the limitations section of the README if it changed"
    )


def test_scenario_is_self_consistent() -> None:
    scenario = json.loads((EXAMPLE / "cenario.json").read_text(encoding="utf-8"))
    module = _module()
    for claim in scenario["afirmacoes"]:
        assert claim["esperado"] in module["ESPERADO_COMPATIVEL"]
        assert claim["motivo"]
    assert len({d["id"] for d in scenario["documentos"]}) == len(scenario["documentos"])
