"""D2 of the public-contract use case (examples/caso-contrato-publico), detector v18.

A "Label: value" field did not confirm the amount the claim names, because the
claim value and the field value were bound to different attribute words. The fix
only confirms: it never turns an unequal amount into a contradiction.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ayorai_attractor.api.app import app
from ayorai_attractor.verification.stance import RuleStanceDetector, _numeric_alignment


def _verdict(claim: str, document: str) -> str | None:
    response = TestClient(app).post(
        "/v1/check", json={"claims": [claim], "documents": [{"id": "d0", "text": document}]}
    )
    assert response.status_code == 200
    verdict = response.json()["results"][0]["verdict"]
    assert verdict is None or isinstance(verdict, str)
    return verdict


P, R, U = "partially_supported", "refuted", None
EXTRATO = (
    "Extrato do Contrato nº 047/2026. Contratante: Município de Serra Alta. Valor global: "
    "R$ 1.850.000,00. Prazo de execução: 240 dias."
)


def test_detector_version_includes_d2() -> None:
    assert int(RuleStanceDetector.version) >= 18


@pytest.mark.parametrize(
    ("claim", "document", "expected"),
    [
        ("O valor global do contrato é de R$ 1.850.000,00.", EXTRATO, P),
        (
            "O valor estimado da contratação é de R$ 320.000,00.",
            "Contratação de serviços de limpeza. Valor estimado: R$ 320.000,00.",
            P,
        ),
        # Guards: another amount under the claim's label is not a contradiction.
        (
            "O valor global do contrato é de R$ 1.900.000,00.",
            EXTRATO,
            U,
        ),
        # The same amount under a label the claim does not use does not confirm.
        (
            "O valor da multa do contrato é de R$ 50.000,00.",
            "Extrato do contrato. Valor global: R$ 50.000,00. Multa: 10% do valor.",
            U,
        ),
        # Another currency never confirms.
        (
            "O valor global do contrato é de US$ 1.850.000,00.",
            EXTRATO,
            U,
        ),
    ],
)
def test_d2_labelled_amount(claim: str, document: str, expected: str | None) -> None:
    assert _verdict(claim, document) == expected


def test_labelled_amount_only_confirms() -> None:
    agree = _numeric_alignment("O valor global do contrato é de R$ 1.850.000,00.", EXTRATO)
    assert agree.specific_agreement and agree.all_matched and not agree.conflict
    other = _numeric_alignment("O valor global do contrato é de R$ 1.900.000,00.", EXTRATO)
    assert not other.specific_agreement and not other.conflict
