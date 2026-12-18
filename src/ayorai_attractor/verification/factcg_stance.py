"""FactCG as an optional, auxiliary evidence classifier (ADR-015).

``FactCGStanceDetector`` labels claim–passage pairs for ``check_documents`` (the
``/v1/check`` and ``/v2/audit`` routes) when the operator sets
``ATTRACTOR_STANCE_BACKEND=factcg``. The default backend stays ``rules``, and then
nothing in this module is used.

Composition per claim–passage pair (ADR-015 §2):

* a CONTRADICTS edge from ``RuleStanceDetector`` is kept unchanged; FactCG never
  weakens a contradiction;
* otherwise the edge is SUPPORTS only if FactCG's support score is at least 0.5 (the
  official FactCG/leaderboard condition) **and** the non-lexical safeguards of the
  conservative detector hold: the passage does not address the checker, and every
  number in the claim occurs in the passage outside quotation marks;
* every other pair is NEUTRAL. FactCG is binary (grounded / not grounded): "not
  grounded" is never turned into a contradiction.

FactCG only produces stance edges. The verdict stays with the deterministic Judge
(ADR-002/ADR-011).

Fail-closed rules: the model revision is a full commit SHA; remote code is never
executed; the model must expose exactly two labels; nothing is downloaded at import
time; a missing optional dependency or any load or inference failure raises
``StanceBackendUnavailable`` (the API answers 503), never a silent rule-only verdict.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import re
import threading
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final, Protocol

from .document_check import _INSTRUCTION_RE, _QUOTED_RE, content_tokens
from .extraction import ComponentProvenance, ExtractedClaim
from .models import Evidence, Stance, StanceEdge
from .stance import DetectedStance, RuleStanceDetector, StanceDetectionResult

FACTCG_MODEL_ID: Final = "yaxili96/FactCG-DeBERTa-v3-Large"
# Same pinned revision as the Phase 1b protocol (scripts/benchmarks/phase1b/common.py).
FACTCG_REVISION: Final = "0430e3509dbd28d2dff7a117c0eae25359ff3e80"
FACTCG_LICENSE: Final = "mit"
# Official FactCG decision threshold (condition C0 of the LLM-AggreFact leaderboard).
FACTCG_SUPPORT_THRESHOLD: Final = 0.5
FACTCG_MAX_LENGTH: Final = 2048
FACTCG_NUM_LABELS: Final = 2
FACTCG_SUPPORT_INDEX: Final = 1
FACTCG_REFERENCE: Final = "derenlei/FactCG@41f185413312ed9b3904ec03963fe899693498e0"
# Copied verbatim from factcg/utils.py line 1 at FACTCG_REFERENCE (identical to
# FACTCG_INSTRUCTION_TEMPLATE in scripts/benchmarks/phase1b/protocols.py).
FACTCG_INSTRUCTION_TEMPLATE: Final = (
    "{text_a}\n\nChoose your answer: based on the paragraph above can we conclude that "
    '"{text_b}"?\n\nOPTIONS:\n- Yes\n- No\nI think the answer is '
)
DETECTOR_VERSION: Final = "1"
# Only the files inference needs. The repository also holds a 5.2 GB PyTorch Lightning
# checkpoint (pickle), which is never downloaded or loaded.
FACTCG_ALLOW_PATTERNS: Final = (
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "added_tokens.json",
    "spm.model",
)

_COMMIT_SHA = re.compile(r"[0-9a-f]{40}")


class StanceBackendUnavailable(RuntimeError):
    """The configured stance backend cannot classify; the request must not proceed."""


class SupportScorer(Protocol):
    model_id: str
    revision: str

    @property
    def provenance_version(self) -> str: ...

    def support_score(self, claim_text: str, passage_text: str) -> float: ...


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def support_guards_pass(claim: str, passage: str) -> bool:
    """Non-lexical safeguards of ``ConservativeStanceDetector`` (no coverage threshold).

    A passage that addresses the checker never supports anything, and every number in
    the claim must occur in the passage outside quotation marks (quoted text is
    reported speech).
    """
    folded = "".join(
        char
        for char in unicodedata.normalize("NFKD", passage.casefold())
        if not unicodedata.combining(char)
    )
    if _INSTRUCTION_RE.search(folded):
        return False
    unquoted = _QUOTED_RE.sub(" ", passage)
    numbers = {token for token in content_tokens(claim) if token.isdigit()}
    return numbers.issubset(set(content_tokens(unquoted)))


class FactCGBackend:
    """FactCG-DeBERTa-v3-Large support score, CPU, FP32, official input protocol."""

    def __init__(
        self,
        model_id: str = FACTCG_MODEL_ID,
        revision: str = FACTCG_REVISION,
    ) -> None:
        if not model_id.strip():
            raise ValueError("model_id is required")
        if _COMMIT_SHA.fullmatch(revision) is None:
            raise ValueError("revision must be a full 40-character commit SHA")
        self.model_id = model_id
        self.revision = revision
        self._lock = threading.Lock()
        self._loaded: tuple[Any, Any, Any] | None = None

    @property
    def provenance_version(self) -> str:
        return (
            f"{self.revision}|license={FACTCG_LICENSE}|license_opt_in=true"
            f"|remote_code=false|protocol=factcg-deberta-official/1"
        )

    def _load(self) -> tuple[Any, Any, Any]:
        with self._lock:
            if self._loaded is not None:
                return self._loaded
            try:
                torch = importlib.import_module("torch")
                transformers = importlib.import_module("transformers")
                hub = importlib.import_module("huggingface_hub")
            except ImportError as exc:
                raise StanceBackendUnavailable(
                    "install the optional 'nli' extra to use the FactCG stance backend"
                ) from exc
            try:
                model_dir = Path(
                    hub.snapshot_download(
                        repo_id=self.model_id,
                        revision=self.revision,
                        allow_patterns=list(FACTCG_ALLOW_PATTERNS),
                    )
                )
                if not (model_dir / "tokenizer.json").is_file():
                    raise RuntimeError("the pinned FactCG revision has no tokenizer.json")
                # Loaded from the revision's own tokenizer.json: identical encodings under
                # transformers 4.x and 5.x (docs/audit/P4-INFERENCE-EQUIVALENCE-2026-11-28.md).
                tokenizer = transformers.PreTrainedTokenizerFast.from_pretrained(
                    str(model_dir), local_files_only=True
                )
                # Official FactCG sets pad_token = eos_token (factcg/inference.py:195).
                tokenizer.pad_token = tokenizer.eos_token
                config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
                labels = config.get("id2label") or {}
                if labels and len(labels) != FACTCG_NUM_LABELS:
                    raise RuntimeError("FactCG checkpoint must expose exactly two labels")
                model = transformers.AutoModelForSequenceClassification.from_pretrained(
                    str(model_dir),
                    num_labels=FACTCG_NUM_LABELS,
                    local_files_only=True,
                    trust_remote_code=False,
                    torch_dtype=torch.float32,
                )
                if int(model.config.num_labels) != FACTCG_NUM_LABELS:
                    raise RuntimeError("FactCG checkpoint must expose exactly two labels")
                if any(parameter.dtype != torch.float32 for parameter in model.parameters()):
                    raise RuntimeError("FactCG model has non-FP32 parameters; refusing to run")
                model.eval()
            except StanceBackendUnavailable:
                raise
            except Exception as exc:  # fail closed on any load failure
                raise StanceBackendUnavailable("FactCG stance backend failed to load") from exc
            self._loaded = (torch, tokenizer, model)
            return self._loaded

    def support_score(self, claim_text: str, passage_text: str) -> float:
        torch, tokenizer, model = self._load()
        text = FACTCG_INSTRUCTION_TEMPLATE.format(text_a=passage_text, text_b=claim_text)
        try:
            encoded = tokenizer(
                [text],
                padding=True,
                truncation="only_first",
                max_length=FACTCG_MAX_LENGTH,
                return_token_type_ids=True,
                return_tensors="pt",
            )
            with torch.inference_mode():
                logits = model(**encoded).logits
                probabilities = torch.softmax(logits.float(), dim=-1)
            score = float(probabilities[0, FACTCG_SUPPORT_INDEX].item())
        except Exception as exc:  # fail closed on any inference failure
            raise StanceBackendUnavailable("FactCG stance backend failed to classify") from exc
        if not 0.0 <= score <= 1.0:
            raise StanceBackendUnavailable("FactCG returned an invalid support score")
        return score


class FactCGStanceDetector:
    """Rule contradictions + FactCG support + conservative non-lexical safeguards."""

    component = "stance_detector.factcg"

    def __init__(
        self,
        backend: SupportScorer | None = None,
        *,
        rules: RuleStanceDetector | None = None,
    ) -> None:
        self.backend: SupportScorer = backend or FactCGBackend()
        self.rules = rules or RuleStanceDetector()
        self.model = f"factcg:{self.backend.model_id}"
        self.version = (
            f"{DETECTOR_VERSION}(threshold={FACTCG_SUPPORT_THRESHOLD};"
            f"backend={self.backend.provenance_version};"
            f"contradictions={self.rules.component}/{self.rules.version};"
            "guards=instruction+numbers)"
        )

    def detect(
        self,
        claims: Sequence[ExtractedClaim],
        evidence: Sequence[Evidence],
    ) -> StanceDetectionResult:
        ruled = {
            (item.edge.claim_id, item.edge.evidence_id): item
            for item in self.rules.detect(claims, evidence).edges
        }
        output: list[DetectedStance] = []
        for claim_item in claims:
            claim_text = claim_item.claim.text
            for item in (x for x in evidence if x.claim_id == claim_item.claim.id):
                rule_edge = ruled.get((claim_item.claim.id, item.id))
                if rule_edge is not None and rule_edge.edge.stance is Stance.CONTRADICTS:
                    output.append(rule_edge)
                    continue
                score = self.backend.support_score(claim_text, item.excerpt)
                supported = score >= FACTCG_SUPPORT_THRESHOLD and support_guards_pass(
                    claim_text, item.excerpt
                )
                stance = Stance.SUPPORTS if supported else Stance.NEUTRAL
                confidence = score if supported else 1.0 - score
                output.append(
                    DetectedStance(
                        StanceEdge(
                            id=f"ste_{claim_item.claim.id}_{item.id}",
                            claim_id=claim_item.claim.id,
                            evidence_id=item.id,
                            stance=stance,
                        ),
                        confidence,
                        ComponentProvenance(
                            self.component,
                            self.model,
                            self.version,
                            _sha256(claim_text + "\n" + item.excerpt),
                            _sha256(f"{stance.value}|support_score={score:.12f}"),
                        ),
                    )
                )
        return StanceDetectionResult(tuple(output))
