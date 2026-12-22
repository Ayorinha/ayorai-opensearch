"""The documented non-blank pattern must mean the same thing to the server validator
(pydantic-core, Rust regex), to Python ``re`` and to JSON Schema clients (ECMAScript).

A bare ``\\S`` did not: U+0085 is whitespace for Rust but not for ECMAScript, and U+FEFF the
reverse, so a schema-compliant request ("\\u0085\\u0085\\u0085") was rejected with 422
(found by the Schemathesis fuzzing of POST /v2/audit)."""

from __future__ import annotations

import re
from typing import Annotated

import pytest
from fastapi.testclient import TestClient
from pydantic import Field, TypeAdapter, ValidationError

from ayorai_attractor.api.app import app
from ayorai_attractor.verification.check_models import NON_BLANK_PATTERN

# ECMAScript WhiteSpace and LineTerminator (ECMA-262 §12.2, §12.3): the meaning of \s in
# a JSON Schema "pattern".
_ECMASCRIPT_SPACE = frozenset(
    "\t\n\v\f\r \u00a0\u1680\u2028\u2029\u202f\u205f\u3000\ufeff"
) | frozenset(chr(code) for code in range(0x2000, 0x200B))

_SERVER = TypeAdapter(Annotated[str, Field(pattern=NON_BLANK_PATTERN)])


def _server_accepts(text: str) -> bool:
    try:
        _SERVER.validate_python(text)
    except ValidationError:
        return False
    return True


def _code_points() -> list[str]:
    return [chr(code) for code in range(0x110000) if not 0xD800 <= code <= 0xDFFF]


def test_server_python_re_and_ecmascript_agree_on_every_code_point() -> None:
    python_re = re.compile(NON_BLANK_PATTERN)
    blank_for_ecmascript = _ECMASCRIPT_SPACE | {"\x1c", "\x1d", "\x1e", "\x1f", "\x85"}
    disagreements = [
        hex(ord(char))
        for char in _code_points()
        if not (
            _server_accepts(char)
            == bool(python_re.search(char))
            == (char not in blank_for_ecmascript)
        )
    ]
    assert disagreements == []


@pytest.mark.parametrize("blank", ["\u0085\u0085\u0085", "\ufeff\ufeff\ufeff", " \t\u0085\u2003"])
def test_blank_query_is_rejected_by_schema_and_server_alike(blank: str) -> None:
    assert re.search(NON_BLANK_PATTERN, blank) is None  # the documented schema rejects it
    response = TestClient(app).post("/v2/audit", json={"query": blank})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "query"]


def test_non_blank_text_with_unusual_spaces_is_accepted() -> None:
    assert _server_accepts("\u0085a\ufeff")
    assert _server_accepts("\u00a0x")
