#!/usr/bin/env python3
"""Caso de uso: auditar a resposta de um assistente de IA sobre um contrato público.

Roda o ``/v1/check`` real, em processo, com o detector de regras padrão, sobre o cenário
sintético de ``cenario.json`` e escreve o relatório ``RESULTADO.md``. Nada é enviado para
fora da máquina.

    python examples/caso-contrato-publico/demonstrar.py           # gera RESULTADO.md
    python examples/caso-contrato-publico/demonstrar.py --check   # confere se está atualizado

É uma demonstração do funcionamento, não uma medição de acurácia: são seis afirmações
sintéticas, com o resultado esperado definido pelo autor do cenário.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCENARIO = HERE / "cenario.json"
REPORT = HERE / "RESULTADO.md"

VEREDITO = {
    "verified": "verificada",
    "supported": "apoiada",
    "partially_supported": "apoiada (uma fonte)",
    "refuted": "refutada",
    "conflicting": "conflitante",
    None: "sem evidência (abstenção)",
}
ESPERADO_COMPATIVEL = {
    "apoiada": {"verified", "supported", "partially_supported"},
    "refutada": {"refuted"},
    "sem evidência": {None},
}
POSTURA = {"supports": "apoia", "contradicts": "contradiz", "neutral": "neutro"}


def run_check(scenario: dict[str, Any]) -> dict[str, Any]:
    """The served ``/v1/check``, in process, with the default rule stance detector."""
    with tempfile.TemporaryDirectory() as tmp:
        settings = {
            "ATTRACTOR_AUTH_MODE": "off",
            "ATTRACTOR_LOG_LEVEL": "CRITICAL",
            "ATTRACTOR_STANCE_BACKEND": "rules",
            "ATTRACTOR_AUDIT_DB": str(Path(tmp) / "audit.sqlite3"),
        }
        previous = {key: os.environ.get(key) for key in settings}
        # The app's lifespan applies ATTRACTOR_LOG_LEVEL to the package logger; restore it.
        package_logger = logging.getLogger("ayorai_attractor")
        previous_level = package_logger.level
        os.environ.update(settings)
        try:
            from fastapi.testclient import TestClient

            from ayorai_attractor.api.app import app

            body = {
                "claims": [item["texto"] for item in scenario["afirmacoes"]],
                "documents": scenario["documentos"],
            }
            with TestClient(app) as client:
                response = client.post("/v1/check", json=body)
        finally:
            package_logger.setLevel(previous_level)
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        if response.status_code != 200:
            raise SystemExit(f"/v1/check respondeu HTTP {response.status_code}")
        return dict(response.json())


def render(scenario: dict[str, Any], result: dict[str, Any]) -> str:
    rows = list(zip(scenario["afirmacoes"], result["results"], strict=True))
    acertos = sum(r["verdict"] in ESPERADO_COMPATIVEL[a["esperado"]] for a, r in rows)
    lines = [
        "# Resultado — auditoria de uma resposta de IA sobre um contrato público",
        "",
        "> Gerado por `demonstrar.py` a partir de `cenario.json`; não edite à mão. Cenário",
        "> sintético (município, empresa, valores e datas fictícios). Demonstração do",
        "> funcionamento, **não** medição de acurácia.",
        "",
        "## A resposta auditada",
        "",
        f"**Pergunta:** {scenario['pergunta']}",
        "",
        f"**Resposta da IA:** {scenario['resposta_da_ia']}",
        "",
        "**Documentos fornecidos:** "
        + ", ".join(f"`{d['id']}`" for d in result["documents"])
        + " (texto enviado pelo cliente; por isso o teto do veredito é `supported`).",
        "",
        "## O que o ATTRACTOR respondeu",
        "",
        "| # | Afirmação | Esperado | Veredito do ATTRACTOR | Confere? |",
        "|---|---|---|---|---|",
    ]
    for n, (claim, row) in enumerate(rows, 1):
        ok = row["verdict"] in ESPERADO_COMPATIVEL[claim["esperado"]]
        lines.append(
            f"| {n} | {claim['texto']} | {claim['esperado']} ({claim['motivo']}) | "
            f"{VEREDITO[row['verdict']]} | {'sim' if ok else '**não**'} |"
        )
    lines += [
        "",
        f"**Conferem com o esperado:** {acertos} de {len(rows)}.",
        "",
        "## A evidência de cada veredito",
        "",
        "Cada veredito traz o trecho usado, sua posição no documento (caracteres) e a",
        "postura de cada trecho. O `trace_id` identifica a verificação e é reproduzível:",
        f"`{result['trace_id']}`.",
        "",
    ]
    for n, (claim, row) in enumerate(rows, 1):
        lines.append(f"**{n}. {claim['texto']}** → {VEREDITO[row['verdict']]}")
        if row.get("abstention_reason"):
            lines.append(f"(motivo da abstenção: `{row['abstention_reason']}`)")
        lines.append("")
        if not row["evidence"]:
            lines.append("- nenhum trecho relacionado nos documentos")
        for item in row["evidence"]:
            lines.append(
                f"- `{item['document_id']}`, caracteres {item['start']}–{item['end']}: "
                f"{POSTURA[item['stance']]}"
            )
        lines.append("")
    lines += [
        "## Identidade da verificação",
        "",
        "| Componente | Versão |",
        "|---|---|",
    ]
    for key, value in result["engine"].items():
        lines.append(f"| `{key}` | `{value}` |")
    lines += ["", "| Documento | SHA-256 |", "|---|---|"]
    for doc in result["documents"]:
        lines.append(f"| `{doc['id']}` | `{doc['sha256']}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="falha se RESULTADO.md mudou")
    args = parser.parse_args()
    scenario = json.loads(SCENARIO.read_text(encoding="utf-8"))
    text = render(scenario, run_check(scenario))
    if args.check:
        if REPORT.read_text(encoding="utf-8") != text:
            sys.exit("RESULTADO.md está desatualizado: rode demonstrar.py e revise a diferença")
        print("RESULTADO.md confere com a execução atual")
        return
    REPORT.write_text(text, encoding="utf-8")
    print(f"escrito {REPORT.relative_to(HERE.parents[1])}")


if __name__ == "__main__":
    main()
