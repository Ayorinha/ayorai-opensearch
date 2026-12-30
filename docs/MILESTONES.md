# AYORAI ATTRACTOR — Milestones

Updated: 2026-11-21 (release metadata and evaluation-status clarification; historical milestone narrative retained).

> **Current status source:** use [docs/STATUS.md](STATUS.md). This page preserves historical milestone context and references; it is not an independent source of current status.

## Canonical status

[TRACEABILITY-MASTER.md](TRACEABILITY-MASTER.md) is a historical snapshot of the early traceability review (PR #120), not the current rule-level source. For Judge 2.0.0, use [docs/judge2/TRACEABILITY.md](judge2/TRACEABILITY.md), generated and checked by `scripts/gen_judge2_traceability.py --check`. This page is only a milestone index and must not repeat mutable test counts, coverage percentages, benchmark scores, or claims of completion.

## Release and RGC evidence

- **Current published release: v0.9.0** — official date 2026-12-24; tag `v0.9.0` at `33180b94ea5389a546f098eee33bbc25808810d9`; [GitHub Release](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.9.0); version DOI [10.5281/zenodo.25757208](https://doi.org/10.5281/zenodo.25757208), registered by Zenodo on 2026-12-29.
- **Previous release: v0.8.0** — official date 2026-11-13; tag `v0.8.0` at `92ea5eb86b69724b05834d98c326e8315bb6b655`; [GitHub Release](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.8.0). Version DOI: [10.5281/zenodo.24196688](https://doi.org/10.5281/zenodo.24196688), published by Zenodo on 2026-11-13 (the "not registered" note of 2026-11-21 came from an incomplete check, corrected on 2026-12-28). Concept DOI: [10.5281/zenodo.23125082](https://doi.org/10.5281/zenodo.23125082).
- **Earlier release: v0.7.0** — [Zenodo version DOI 10.5281/zenodo.24045951](https://doi.org/10.5281/zenodo.24045951).
- **DEC-010 approved:** option A, with a target of approximately one-third compound claims. [#204 — decision](https://github.com/Ayorinha/ayorai-opensearch/pull/204), [#203 — executor `rgc-eval/0.2.0` and `atoms`](https://github.com/Ayorinha/ayorai-opensearch/pull/203), and [#205 — Protocol Amendment 3](https://github.com/Ayorinha/ayorai-opensearch/pull/205).
- **Exploratory pilot completed on 2026-10-16:** Anderson annotated 20 cases. Distribution: 9 SUPPORTED, 11 REFUTED, 0 UNVERIFIED, 0 PARTIALLY_SUPPORTED, 0 CONFLICTING, 0 RULE_GAP. No pilot cases were designed for PARTIALLY_SUPPORTED or CONFLICTING. The pilot results are discarded and labels are not in the repository; the system was not executed on the cases. This pilot does not measure system performance.
- **DEC-011 approved on 2026-10-17:** [#206 — annotation-guide findings](https://github.com/Ayorinha/ayorai-opensearch/pull/206) records (1) “not confirmed” versus “contradicted” (pilot-18), (2) rectification (pilot-19; option A, [#207](https://github.com/Ayorinha/ayorai-opensearch/pull/207)), and (3) values/quantifiers/modality (pilot-04, pilot-12; claims that turn “preferencialmente” into an obligation are excluded from v1). Protocol Amendment 4: [#227](https://github.com/Ayorinha/ayorai-opensearch/pull/227).
- **RGC preparation references:** [#176 — DEC-002](https://github.com/Ayorinha/ayorai-opensearch/pull/176), [#177 — capture](https://github.com/Ayorinha/ayorai-opensearch/pull/177), [#178 — derived text](https://github.com/Ayorinha/ayorai-opensearch/pull/178), [#179 — proposed executor](https://github.com/Ayorinha/ayorai-opensearch/pull/179), [#192 — canonical URL correction](https://github.com/Ayorinha/ayorai-opensearch/pull/192), [#193 — Amendment 2](https://github.com/Ayorinha/ayorai-opensearch/pull/193), [#194 — DEC-007/008/009](https://github.com/Ayorinha/ayorai-opensearch/pull/194), and [#195 — counts by original Judge state](https://github.com/Ayorinha/ayorai-opensearch/pull/195).

## Next milestones — human-controlled gates

1. ~~Approve DEC-011 in full~~ — done 2026-10-17.
2. ~~Prepare Protocol Amendment 4~~ — merged in #227.
3. Pilot 02 and any case annotation remain human-only.
4. Adjudication and independent second annotation remain human-only.
5. F-01 review and any protocol-freeze decision remain human-only.
6. Definitive-set preparation and execution require the maintainer's explicit authorization.

Automation must not create, simulate, pre-fill, or execute any of these gates.

**No validated RGC PT-BR benchmark result exists.** The exploratory pilot was discarded and the system was not run on its cases. A separate internal PT-CP-Audit evaluation exists; see [its results](../evals/pt-cp-audit/RESULTS.md). It must not be represented as RGC validation or external generalization.

## Historical evidence

Historical workflow runs and baseline results remain historical evidence for the exact commits and artifacts they tested. They must not be interpreted as proof of the current main branch or a later commit.

- The legacy baseline is preserved by the repository's `baseline-legacy-v0` tag.
- Frozen Golden artifacts and their SHA-256 references are documented in the repository's evaluation manifests and traceability matrix. Golden v0 and v0.1 remain distinct frozen references and must be cited side by side when discussed.
- Current merge and release gates must be checked against the exact PR head SHA and its workflow runs.

## Completion rule

A milestone is complete only when its acceptance criteria, implementation, tests, and required evidence are recorded in the canonical traceability matrix. Publishing a release or tag remains a maintainer action.
