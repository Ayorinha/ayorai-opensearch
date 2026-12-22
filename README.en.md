<div align="center">

<p><img src="docs/assets/brand/ayorai-attractor-banner.png" alt="AYORAI ATTRACTOR" width="760"></p>

# AYORAI ATTRACTOR

### Evidence-based technical auditing of AI answers

**From claim to evidence. From evidence to a verifiable result.**

[![CI](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/ci.yml)
[![Security](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/security.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/security.yml)
[![CodeQL](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/codeql.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/codeql.yml)
[![License Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-blue)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23125082.svg)](https://doi.org/10.5281/zenodo.23125082)

[Português](README.md) · **English**

</div>

> This is an English summary. The Portuguese [README](README.md) and the [technical status](docs/STATUS.md) are the reference documents; most detailed documentation is in Portuguese. If the two READMEs ever differ, the Portuguese README and `docs/STATUS.md` prevail.

---

## What it is

**AYORAI ATTRACTOR** is an open-source research project (Apache-2.0) that checks AI answers claim by claim against the sources they rely on. It makes it possible to inspect **what was claimed, which evidence was used, how that evidence relates to the claim, and why a given result was produced**.

The problem is concrete: an answer can sound convincing and cite a source that does not support it. Where accountability matters, a fluent answer is not enough; the link between claim and evidence must be open to inspection.

The project does not promise to catch every hallucination, and it does not prove that an external source is true.

It is an individual, independent research project authored and maintained by Anderson Leon Ayora. See [GOVERNANCE.md](GOVERNANCE.md).

## How it works

```mermaid
flowchart TD
    A["Answer or claim to check"] --> B["Claim identification"]
    B --> C["Evidence and provenance"]
    C --> D["Stance: supports, contradicts or neutral"]
    D --> E["Deterministic Judge"]
    E --> F["Verdict under versioned rules"]
    E --> G["References for inspection and reproduction"]
```

> **Intelligence ≠ Authorization ≠ Execution**

Models may assist the analysis. **They are never the authority for the final verdict.** A deterministic Judge applies explicit, versioned rules. The five Judge 2.0 verdicts are `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNVERIFIED`, `REFUTED` and `CONFLICTING` ([contract and traceability](docs/judge2/TRACEABILITY.md)). When the evidence is insufficient, the system abstains (`UNVERIFIED`) instead of guessing.

## Main capabilities (implemented and tested; no production deployment yet)

- **HTTP API:**
  - `POST /v1/verify`: Judge 2.0 over caller-supplied claims, evidence and stances;
  - `POST /v1/check`: claims or an AI answer checked against supplied documents (text or PDF with a text layer), with exact character offsets and page numbers;
  - `POST /v1/fields`: compares values (money, dates, Brazilian tax IDs, numbers, text) with a document.
- **Verifiable audit trail:**
  - append-only Merkle log (RFC 6962) with Ed25519-signed checkpoints;
  - receipts that can be verified without the server;
  - HMAC-protected records with key rotation.
- **Access control:**
  - API keys stored only as peppered HMACs;
  - per-key scopes, expiry and revocation without restart;
  - tenant isolation.
- **Operations:**
  - `/health`, `/ready` and `/metrics` (Prometheus);
  - proposed alert rules and SLOs;
  - a hardened container (non-root, read-only root filesystem, all capabilities dropped).
- **Supply chain:** dependency locks with hashes, CycloneDX SBOM, SLSA provenance, CodeQL, Bandit, pip-audit and Grype in CI. The CI artifacts were rebuilt independently with identical SHA-256 digests.

Details: [architecture](docs/ARCHITECTURE.md) · [roadmap and readiness](docs/ROADMAP.md) · [threat model](docs/THREAT-MODEL.md).

## What is established today (and what is not)

The project publishes its results, including negative ones, under pre-registered protocols. **Read every number within its stated partition, protocol and commit.**

| Measurement | Result | Nature |
|---|---|---|
| Rule-based baseline, LLM-AggreFact TEST | Balanced accuracy **49.2%** | Close to chance. Shows why a stronger stance component is needed |
| FactCG-DeBERTa-L (third-party, MIT, weights unchanged), official LLM-AggreFact TEST, single pre-registered run (4 Dec 2026) | Macro BA **75.62%** at threshold 0.5. It reproduces the published leaderboard line for every dataset (max. difference 0.08 points) | Shows that the project's evaluation pipeline reproduces a public number. **Not** an AYORAI model and **not** a new leaderboard entry |
| C10 reading variant (1,000-word windows) vs official FactCG protocol, same TEST run | Not confirmed; rejected ([ADR-014](docs/adr/ADR-014-factcg-c10-reading.md)) | A negative result, published |
| `/v1/check` served path, LLM-AggreFact DEV-A, pre-registered descriptive run (20 Dec 2026) | Macro BA **64.75%** with FactCG vs **56.88%** with the default rules (+7.87 pp, 95% CI +6.70 to +9.03); specificity 90.93% vs 97.55%. The served path loses 9.39 pp against the isolated model (74.14%) | Descriptive DEV estimate, **not** TEST and **not** overall product accuracy ([report](docs/benchmarks/RESULTADO-SERVED-PATH-FACTCG-DEVA.md), in Portuguese) |
| PT-CP-Audit (152 internal cases on the Brazilian Penal Code) | Directional improvements; not statistically significant | Internal and corpus-specific. **Not** external validation |

What does **not** exist yet:
- **RGC benchmark (Brazilian Portuguese):** the protocol is proposed, not frozen. Human annotation is pending.
- **External validation:** no independent validation of the system.
- **Production deployment:** no real deployment or production accuracy claim.
- **Certification:** no certification and no regulatory compliance claim.

Hashes help verify artifact integrity; they do not prove that the content is true.

## Getting started

Requires Python 3.11, 3.12 or 3.13.

```bash
git clone https://github.com/Ayorinha/ayorai-opensearch.git
cd ayorai-opensearch
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

A local Docker demo, with a fully synthetic case, is in the Portuguese README, section "Demonstração Docker" ([link](README.md#demonstração-docker-veredito-e-trilha-de-prova)). The commands are the same in any language.

## How to contribute

Contributions are welcome. Useful entry points:

- reproducing a published evaluation and reporting what you find;
- translating documentation into English or Spanish;
- tests, examples and bug reports.

Read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md) first. Contributors never see or label hidden benchmark cases; see [GOVERNANCE.md](GOVERNANCE.md).

## Citation

Cite the software with [CITATION.cff](CITATION.cff). Concept DOI for all versions: [10.5281/zenodo.23125082](https://doi.org/10.5281/zenodo.23125082). Cite a specific release with its registered version DOI (listed in [docs/AUTHORSHIP.md](docs/AUTHORSHIP.md)).

## License and responsibility

Distributed under the [Apache-2.0](LICENSE) license (see also [NOTICE](NOTICE) and [TRADEMARKS.md](TRADEMARKS.md)). The system supports analysis; it does not replace accountable professionals, human review, internal controls or legal assessment.

<div align="center">

**AYORAI ATTRACTOR** · Evidence before conclusion.

</div>
