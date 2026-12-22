# API changelog

All public API contract changes are additive unless explicitly identified otherwise.

## Unreleased — validation errors no longer echo the rejected value (breaking for clients that read `input`)

- Every HTTP 422 validation error, on every route, drops the `input` field. Each error keeps `type`, `loc`, `msg` and, when present, `ctx`; status codes, error types, locations, messages and their order do not change.
- Reason: the default body copied each rejected value back into the response, so a field of a confidential document sent with an error returned in full, and could be stored by proxies or logs that keep error bodies (DEC-040, decided by the maintainer on 2026-12-22).
- The OpenAPI document does not change: the validation-error schema already marks `input` as optional.
- The frozen r1-a fixtures keep their captured bytes; the tests compare against those bytes without `input`.

## Unreleased — non-blank text pattern made engine-independent (correction)

- The `pattern` of every non-blank text field (`/v1/check` claims, document text and answer; `/v1/fields` values and labels; `/v2/audit` query and the other fields that used it) changes from `\S` to `[^\s\x1c-\x1f\x85\ufeff]`.
- Server behavior does not change: the server already rejected values made only of U+0085 and accepted U+FEFF. The new pattern documents exactly what the server enforces, so JSON Schema clients (ECMAScript), Python `re` and the server agree on every code point.
- Effect for clients: a value made only of U+FEFF, which the old documented pattern rejected but the server accepted, is now also rejected by the server with 422; a value made only of U+0085, which the old pattern allowed but the server rejected, is now rejected by the documented pattern as well.

## Unreleased — tenants (ADR-013, additive)

- `GET /v1/audit/{trace_id}` returns a trace to any key of the owner's tenant that has `audit:read`; other tenants get `404`. In legacy key mode, nothing changes.
- `audit_receipt.record` of new `/v1/verify` events uses `ayorai.verify-record.v2`, which is `v1` plus `tenant` (`default` without a key file). Receipts with `v1` records stay valid; the leaf and the receipt format are unchanged.

## Unreleased — `/v1/verify` r2-a: verification-event log (additive, opt-in)

- With `ATTRACTOR_VERIFY_LOG_MODE=local|required`, the r2-a response adds `audit_status` (`recorded` | `not_recorded`) and `audit_receipt` (`ayorai.verify-receipt.v1`). Both are outside `result`; `output_sha256` is unchanged. With the default `off`, the response is byte-identical to before.
- New optional request header `Idempotency-Key` (1–128 visible ASCII characters): the same key and input return the same receipt; the same key with another input returns 409; an invalid key returns 422.
- `required` mode: if the event cannot be recorded, the response is 503 and carries no verdict.
- New operational route `GET /v1/verify/log` (API key; not in OpenAPI): `origin`, `verifier_key` and the latest signed checkpoint. It returns 404 when the log is off.
- `r1-a` is unchanged.

## Unreleased — operational probes and metrics (additive)

- `GET /ready`: readiness, without authentication; `200 {"status":"ready"}` when the audit store answers, `503 {"status":"not_ready"}` otherwise.
- `GET /metrics`: Prometheus text format; requires the API key like every other route.
- Both routes are operational and are not in the OpenAPI document. No existing request or response changed.

## Unreleased — `/v1/check` rule detector v16 (value bound to its year, AP1)

- When a passage gives one value per year in separate clauses ("40 milhões em 2023 e 55 milhões em 2024"), the claimed year's value is now bound to the subject and attribute of the sentence, so a claim of 40 milhões in 2024 is refuted (v15 abstained). When the other year's clause opens the sentence, its words before the first value are kept and its own numbers and year are dropped.
- `engine.stance_detector` reports `inner=stance_detector.rule/16`. Golden v0, v0.1 and smoke-v0 semantic digests are unchanged.

## Unreleased — `/v1/check` rule detector v15 (cross-domain robustness)

Fixes found by the synthetic cross-domain robustness battery of 2026-11-22. Golden v0, v0.1 and smoke-v0 semantic digests are unchanged.

- **Units:** power, energy, length, mass and time units (W/kW/MW/GW, kWh/MWh/GWh/TWh, m/km, g/kg/t, s/min/h/dias) are compared after normalization to their base unit. "120 MW" against "120 kW" and "15 dias" against "15 horas" are contradictions; previously the bare number confirmed the claim. Two values with units are never confirmed "as written" by the bare number. "segundo" ("according to") is not a unit.
- **Value bound to its year:** when a passage names the claimed year and another one in separate clauses ("120 milhões em 2023 e 95 milhões em 2024"), the numbers of the other year's clause are not compared. A value of another year no longer supports the claim. Passages that pair values and years with "respectivamente" are left as they were.
- **Portuguese "no":** the token "no" counts as English negation only in a sentence that shows English markers; "investe no setor têxtil" is not a negation.
- **Another entity:** a passage about another named actor, a part of the entity ("agência de Belém do Banco Horizonte") or a longer-named sibling ("Banco Horizonte Sul") neither confirms nor contradicts the claim; previously a different value refuted it. A subunit noun counts only in the noun phrase that ends with the claim's name.
- **Compound claims:** when every year of the passage is also a claimed year, the claim's other years are not contradicted; "lucro em 2024 e fundação em 1987" against the 2024 profit alone is an abstention.
- **Entity-type nouns:** "município", "estudo", "sistema", "região" and similar nouns right before a name are part of the subject and do not count as a shared predicate.
- **Historical years:** a four-digit year from 1000 to 1899 after "em", "desde", "in", "since" or "no ano de" is a calendar year, compared exactly and as a period.
- Known limitations: equivalent quantities written with different numbers ("2,5 km" and "2.500 m", "2 anos" and "24 meses") abstain, because a supporting passage must contain the claimed number; synonyms of attributes ("patrimônio líquido" and "capital próprio") abstain; "37" against "37 mil" without a currency abstains.
- `engine.stance_detector` reports `inner=stance_detector.rule/15`.

## Unreleased — `/v1/check` rule detector v14 (year of another event)

- A calendar year that belongs to another event no longer refutes a claim. Example: "A receita da Vértice foi de 40 milhões em 2024." against "A Vértice foi fundada em 1998 e tem sede em Curitiba." was `refuted`; it is now an abstention (`insufficient_evidence`).
- A year conflict counts only when the year is anchored to the claim's proposition: another claim fact is compared in the same passage, or the claim states only years and shares a non-proper-noun predicate word with the passage.
- Another period is not a contradiction: when the claim ties a fact to a year ("40 milhões em 2024") and the passage names only other years ("40 milhões em 2023"), the passage neither confirms nor contradicts the claim. A passage without any year is still compared as before.
- A name that opens a sentence and generic verbs ("ter", "ser", "estar") do not count as a shared predicate. When the same name opens both sentences ("Vértice foi fundada em 1998." against "Vértice abriu filial em 2001."), a capitalized word that never appears in lowercase in either text is treated as a name, so the year is not anchored and the passage abstains.
- A numeral inside a proper name ("Holding Três Rios", "Construtora 2000") is a name identifier, not a quantity or a year: it must appear in the passage for a numeric match, never supports or contradicts on its own, and a passage that names the entity with another numeral, or without the numeral, neither confirms nor contradicts. A year-shaped name numeral in the passage ("Relatório Anual 2023") still dates what it reports. Limitations: a name with digits that opens the sentence is not recognized; only the first word of a compound number word is recognized; a year in a title can lead to an abstention.
- Known limitation, unchanged from v13: numbers are not bound to their own year inside one sentence ("40 milhões em 2023 e 55 milhões em 2024" still supports a claim of 40 milhões em 2024).
- `engine.stance_detector` reports `inner=stance_detector.rule/14`. Golden v0, v0.1 and smoke-v0 semantic digests are unchanged.

## Unreleased — `/v1/check` rule detector v13 (scale words)

- A number followed by a scale word without a currency is read with its scale: "1,2 bilhão" and "1.200 milhões" are the same quantity (previously 1.2 against 1200, a false contradiction). A count noun right after the scale ("2,0 milhões de clientes", "3 mil funcionários") makes it a scaled count that compares with the same noun at any scale ("3000 funcionários").
- The component version is now `13`; `11`, reserved for this change while it waited, is not used. Golden v0.1 changes in one case (`x02`, now correct); the reference update and its rationale are in `docs/eval/SEMANTIC-DIGEST-V1-REFERENCE.md`.

## Unreleased — provider errors no longer expose internal URLs (security fix)

- **Fix:** a failed search or research provider call returned the exception text in `failures[].message`. For an HTTP error from OpenSearch this included the full internal request URL (host, port and index name), e.g. `Server error '503 Service Unavailable' for url 'https://<host>:<port>/<index>/_search'`. The message is now `"External search failed (<ErrorType>); details are in the server log."` (or `Research provider failed …`), and the detail is logged at WARNING by `ayorai_attractor.agents.core`. API keys were not part of the message before or after.

## Unreleased — `/v1/check` rule detector v12 (questions, conditions, goals, corrections)

- A sentence that states the claim as a question ("…in 2024?"), opens with a condition ("Se…", "Caso…", "Supondo que…", "If…"), or states a goal or intention ("a meta é atingir…", "pretende", "plans to") is `neutral` for it. A correction notice ("Retificação", "errata", "o valor correto") in the claim sentence or in the sentence right before or after it, within the same paragraph, makes it `neutral`, because the figure it qualifies may be the superseded one; a notice elsewhere in the document does not. Previously all of these supported the claim.
- When the trigger word belongs to the claim itself ("A meta de inflação foi de 3%", "A correção monetária foi de 5%"), the passage still supports it.
- The component version is now `12`; `11` was reserved for the scale-word change (#571), which ships as `13`. Golden v0 and v0.1 predictions are unchanged. No request or response field changed.

## Unreleased — search results are separate sources (behavior fix)

- **Fix:** OpenSearch hits were concatenated into one text cut at 2,000 characters, so `/v2/audit` checked a single document: at most one independent source (`partially_supported` ceiling), no per-hit URL or id, and content after the cut was lost. Each hit is now its own source with its URL (canonical when the index stores an http(s) `url`), id and `published_at`, up to 20,000 characters. Hits sharing a URL are one cluster.
- `/v1/opensearch` and `/v1/audit` list one `evidence` item per hit (previously one item for all hits); `evidence_count` counts hits. Schemas are unchanged.
- An OpenSearch query with no hits is no longer reported as independent evidence (it was the placeholder text "OpenSearch returned no matching documents.").
- The generic `ATTRACTOR_SEARCH_ENDPOINT` adapter still returns one raw JSON excerpt; it has no known result schema to split.

## Unreleased — `/v2/audit` traces bind the returned adjudication (`r2-v4`, additive)

- **Fix:** the `/v2/audit` trace was recorded before adjudication and held only retrieval counts, so it could not show which verdicts were returned. It is now recorded after adjudication as `replay_version` `r2-v4` (store schema 4).
- New response field `AuditV2Response.adjudication_sha256`: SHA-256 of the RFC 8785 (JCS) encoding of `{check_trace_id, claims_source, engine, documents, results}` of the response body. A client recomputes it from the body it received.
- New optional fields on `GET /v1/audit/{trace_id}`: `check_trace_id` and `adjudication_sha256`, set only on `r2-v4` traces. The `r2-v4` replay digest and HMAC cover every `r2-v3` field plus these two. A value attached to an `r2-v1`/`r2-v2`/`r2-v3` trace makes it `invalid`.
- `replay_version` gains the value `r2-v4`. `/v1/audit` traces stay `r2-v3`. The SQLite store adds two nullable columns in place; existing traces and their digests are unchanged. The trace still holds digests, not the claims or excerpts themselves.

## Unreleased — `/v1/check` and `/v2/audit`: every relevant document is adjudicated (document-check-3, behavior fix)

- **Fix:** passage selection was a global top 3 over all documents, so a document could be left out of adjudication because others outranked it. With four supporting documents and one that explicitly contradicted the claim, the result was `verified` and the contradicting document was never examined. Now the global top 3 is kept and the best passage of every other document that shares content with the claim is added, in relevance order. The example above is `conflicting`.
- More supporting documents can now count as independent sources, so a verdict can move from `partially_supported` to `verified` when they were previously cut off. `engine.version` is `document-check-3` and `engine.passage_selection` reads `lexical-top3+best-per-document/max600`. No request or response field changed. Golden v0/v0.1 do not use this path and are unchanged.
- Known limit: within one document only its best passage is added beyond the global top 3; a contradiction in a weaker passage of a document whose best passage supports the claim can still be missed.

## Unreleased — `/v1/check`: client-supplied text is not "verified" (document-check-5, behavior fix)

- **Fix (ADR-002 §2):** every `/v1/check` document was treated as having complete provenance, so two pasted texts could make a claim `verified`, although the server never accessed their origin (`url` is metadata only).
- New `documents[].provenance` (`CheckDocumentDigest`, additive): `client_supplied` for documents sent by the caller, `server_retrieved` for sources fetched by this server in `POST /v2/audit`. Complete provenance requires `server_retrieved` **and** a URL; only then can the Judge return `verified`. `/v1/check` therefore returns at most `supported`; `/v2/audit` can return `verified` when its sources carry URLs.
- The provenance and URL of each document are part of the check identity: `engine.trace_identity` is `document-check-trace-3` and `engine.version` is `document-check-5` (`4` is the source-independence change above). Offline checking of supplied documents is unchanged otherwise.

## Unreleased — `/v1/check` and `/v2/audit`: copies are not independent sources (document-check-4, behavior fix)

- **Fix (ADR-002 §3):** a document's origin was the SHA-256 of its raw text, so the same text in another case, without accents, with other punctuation or with a prefix ("Nota: …") counted as a second independent source and could make a claim `verified`.
- Documents now share an origin when their normalized text (case, accents, punctuation and spacing ignored) is identical or when they are near-duplicates: at least 80% of the word 5-grams of the smaller one occur in the other. Joins are transitive and independent of document order. A short text reproduced inside a longer document is the same origin (republication/citation).
- `engine.version` is `document-check-4`; new `engine.source_independence` = `normalized-content+word5-containment>=0.8`. No request or response field changed. Golden v0/v0.1 do not use this path.

## Unreleased — `POST /v2/audit` (additive)

- New end-to-end route: search, then adjudicate claims with the ADR-002 Judge against the independent sources retrieved for the query. Claims come from the caller (`claims`), from a caller answer (`answer`), or by default from the engine's own answer. Model-generated text is never used as evidence; without an independent source every claim abstains with `no_independent_source`.
- The run is recorded as an audit trace owned by the calling key (`trace_id`, readable through `GET /v1/audit/{trace_id}`); `check_trace_id` is the digest of the claim check. (As first released, the trace held only retrieval counts; see the `r2-v4` entry above.)
- `/v2/audit` is subject to authentication, the body limit and `ATTRACTOR_MAX_INFLIGHT_HEAVY`, like the `/v1` POST routes. No existing route, request or response changed.

## Unreleased — `/v1/check` rule detector v10 (non-assertive framing and bounds)

- A sentence that states the claim only as a possibility, estimate, projection, rumour, hypothesis or open question ("pode ter sido", "estima-se que", "rumores indicam", "deve atingir… segundo projeções", "se fosse", "não se sabe se", "reportedly") is now `neutral` for it. Previously it supported the claim, and "não se sabe se P" refuted it. Affirmative legal and technical wording ("previsto no", "deverá", "não pode ter duração superior a") is not treated as a hedge.
- In evidence, a number introduced by a bound ("superou 40", "abaixo de 40", "mais de 40", "at least 40") no longer confirms or contradicts an exact claimed value; bounded claims still compare with bounded evidence.
- The component version is now `10`. Golden v0 and v0.1 predictions are unchanged. No request or response field changed.

## Unreleased — `/v1/check` rule detector v9 (decision fixes)

- A negator in a sentence that does not state the claim no longer turns a confirming sentence into a contradiction: "A Vértice não faliu. A receita foi de 40 milhões em 2024." now supports a claim about the revenue. A sentence made only of denial words ("Isso não é verdade.", "Não procede.") still denies the previous one. Single-sentence excerpts are classified exactly as before.
- A reported denial ("X negou que P", "desmentiu que", "contesta que", "denied that") is `neutral` for P: the document neither asserts P nor establishes that P is false. Previously it supported P.
- The component version in `components` is now `9`. Golden v0 and v0.1 predictions are unchanged. No request or response field changed.

## Unreleased — audit traces: ownership, schema v3 and `r2-v3` (behavior change)

- **Behavior change:** `GET /v1/audit/{trace_id}` returns a trace only to the API key that created it. Any other key gets the same 404 body as for an unknown trace. Response schemas are unchanged.
- Traces recorded before schema v3 have no owner and are hidden from every key by default. `ATTRACTOR_AUDIT_LEGACY_TRACES=shared` restores the previous visibility for them; any other value prevents startup.
- New traces report `replay_version` `r2-v3`: the digest covers every persisted field, including owner, `recorded_at` (UTC) and `software_version`. `r2-v2` traces keep verifying under the previous rule. The SQLite store migrates from schema 2 to 3 in place, idempotently.
- Optional `ATTRACTOR_AUDIT_HMAC_KEYS` adds an HMAC-SHA-256 per trace; a missing or altered MAC makes `replay_integrity` `invalid`.
- The `trace_id` values of `/v1/check` (`chk_…`) and `/v1/fields` (`fld_…`) are content digests and are not stored; `GET /v1/audit/{trace_id}` returns 404 for them, as before.

## Unreleased — host-wide admission limit (opt-in)

- `ATTRACTOR_INFLIGHT_SCOPE=host` shares the `ATTRACTOR_MAX_INFLIGHT_HEAVY` limit across all workers on the same host. The default (`process`) is unchanged. No request or response body changed.

## Unreleased — admission control for verification routes

- `POST /v1/check`, `/v1/fields`, `/v1/verify`, `/v1/audit` and `/v1/opensearch` now return **HTTP 503** with `Retry-After: 1` when more than `ATTRACTOR_MAX_INFLIGHT_HEAVY` (default 2) such requests are already running in the same worker process. The 503 response is documented in the OpenAPI document.
- Measured on one worker with 16 clients sending 2 MB `/v1/check` bodies: p99 34.1 s → 3.3 s and peak RSS 1696 MB → 277 MB, with accepted throughput 0.47 → 0.57 requests/s. Clients should retry after `Retry-After`.
- No request or response body changed. `GET /health` and `GET /v1/audit/{trace_id}` are not limited.

## Unreleased — documented error responses match the implementation

- The OpenAPI document no longer lists HTTP 400 on any route. No route returns 400: a body that is not valid JSON returns 422 with `type` `json_invalid`, as it already did.
- A JSON body that is not valid UTF-8 now also returns 422 `json_invalid` (it returned 400 `There was an error parsing the body`). JSON text must be UTF-8 (RFC 8259, section 8.1).
- Every `/v1/*` route now documents HTTP 401 (missing or invalid API key when `ATTRACTOR_AUTH_MODE=api_key`), and every `POST` route documents HTTP 413 (body above `ATTRACTOR_MAX_BODY_BYTES`). Both responses were already returned; only the document changes.
- No request, response body or status code returned by the API changed.

## 2026-11-14 — `/v1/fields` negative values (field-check-4)

- A minus sign (`-` or `−`) written right before a `number` or `money` value in the document belongs to it: `-5`, `R$ -100,00`, `R$-100,00` and `-R$ 100,00` are negative. Previously the sign was ignored, so an expected `5` matched a document `-5` (false `conforme`).
- A hyphen right after a letter, digit, `.` or `,` is not a sign (`10-12`, `art. 5-A`), and a spaced hyphen is not a sign (`10 - 12`). The sign and the amount must be on the same line as `R$` when `R$` sits between them.
- Two signs in the document (`--5`, `- -5`, `-R$ -100,00`) are ambiguous: the value is not a candidate and the field is `ausente`.
- Expected `money` values may carry the same sign forms; two signs (`-R$ -10,00`) are `invalido`. Negative zero is zero.
- The reported `found`, `start` and `end` include the sign (and the `R$` between the sign and the amount).
- The response engine metadata reports `field-check-4`. No request or response fields were added or removed.

## 2026-11-14 — `/v1/fields` strict digits (field-check-3)

- Expected `number` values must be plain decimals written with ASCII digits (optional sign, `.` or `,` as the decimal mark). `NaN`, `Infinity`, exponents (`1e3`), underscores (`1_000`) and non-ASCII digits now return `invalido` instead of being normalised.
- Expected `money`, `date` and `cpf_cnpj` values with non-ASCII digits (for example full-width `１２`) return `invalido`; an expected CPF/CNPJ may contain only ASCII digits, `.`, `/`, `-` and spaces.
- Document values written with non-ASCII digits are no longer candidates, so the field is `ausente` (abstention) rather than compared through a look-alike value. An ASCII run touching a non-ASCII digit (`１２3`) is not read as a shorter number (`3`).
- A `number` is never taken as the prefix of a longer dotted or comma sequence (`1.2.3`, `1.000.000`, `1,5.2`); previously `1.2` or `1.000` was extracted from such a sequence. The field is `ausente` instead.
- The response engine metadata reports `field-check-3`. No request or response fields were added or removed.

## 2026-11-11 — `/v1/fields` trace identity v2 (semantics clarified)

- The deterministic `trace_id` now binds the caller document ID, media type, extracted-text SHA-256, original-source SHA-256 and page boundaries, in addition to the submitted field specification.
- Changing the source file or page layout therefore produces a different trace ID even when extracted text is identical. This prevents distinct source/evidence provenance from sharing one trace identifier.
- The response engine metadata identifies this format as `fields-trace-2`.
- No request or response fields were added or removed; consumers should treat `trace_id` as an opaque identifier and must not assume IDs remain equal across the previous trace format.
- `trace_id` is a provenance/diagnostic identifier, not a business key, authorization token or digital signature; consumers should not use it as a substitute for document identity or evidence verification.

## 2026-11-08 — /v1/fields and /v1/check hardening (field-check-2, document-check-2)

- `/v1/fields`: new outcome `ambiguo` when one label introduces different values; a value
  belongs to the nearest preceding label (same line or the line above); a text field
  with labels is compared with the whole value the label introduces (no fragments, no
  match under another label); `R$` amounts without cents are recognised.
- `/v1/check`: quoted text and passages addressed to the checker (embedded
  instructions) never count as support.

## 2026-11-08 — POST /v1/fields

- New endpoint: compares submitted field values (money, date, CPF/CNPJ, number, text)
  with one document (text or PDF). Outcomes: `conforme`, `divergente` (with the document
  value, offsets, page and excerpt), `ausente` (abstention) or `invalido` (malformed
  expected value, e.g. wrong CPF/CNPJ check digits). Labels match whole words only.

## 2026-11-08 — POST /v1/check (additive)

- New endpoint `POST /v1/check` (schema `c1`): checks caller-supplied `claims`, or an `answer` decomposed into claims, against caller-supplied `documents` (1–20, up to 200,000 characters each).
- Per claim: Judge verdict (ADR-002) or abstention, with evidence passages carrying exact character offsets and stance (`supports`, `contradicts`, `neutral`).
- Response includes `trace_id` (deterministic and bound to the original source SHA-256 as well as extracted text), SHA-256 and length of each document, and the version of every component (claim extractor, passage selection, stance detector, Judge).
- Support is conservative: a passage supports a claim only if it contains at least 80% of the claim's content words and every number in the claim; contradictions are never weakened. Absent support yields `abstain/no_answer`, never an inferred verdict.
- Documents may be sent as `text` or as `content_base64` with `media_type` (`text/plain` or `application/pdf`). PDFs need a text layer (optional dependency `pypdf`, extra `documents`); a PDF without extractable text is rejected with HTTP 422 and an explicit message (OCR not supported). Evidence carries the 1-based `page`; each document digest carries `media_type`, `pages` and `source_sha256` (hash of the uploaded bytes).
- Additive only: no existing request schema, response schema, status code or Judge rule changed.

## 2026-11-04 — Failure stage diagnostics (additive)

- Added the optional, nullable `stage` field to `Failure` (in `SearchResponse.failures`) and to `AuditFindingResponse` (in `POST /v1/audit` findings). Allowed values: `retrieval`, `extraction`, `nli`, `judge` (schema `FailureStage`).
- `stage` is `null` when the failing step is not identified. `message` is unchanged: the stage is never embedded in the message text.
- Additive response change only: no request schema, status code, Judge rule, Golden artifact or threshold changes. Clients that ignore unknown fields are unaffected.
- Scope: retrieval failures are tagged in the orchestrator and research agent; `ClaimVerificationResult.failure_stage` (library, not HTTP) tags extraction, NLI and Judge processing errors that already resolve to `ABSTAIN_PROCESSING_ERROR`.

## 2026-10-23 — Preparação da versão global 0.6.0: autenticação obrigatória por padrão (mudança incompatível)

- **Comportamento padrão:** a aplicação inicia com `ATTRACTOR_AUTH_MODE=api_key`; se o material de chave exigido estiver ausente ou malformado, a inicialização falha fechada. Implantações que antes dependiam do modo sem autenticação devem configurar uma chave antes de atualizar.
- **Envio da chave:** use `Authorization: Bearer <chave>` ou `X-API-Key: <chave>`, conforme a integração. `/health` continua público; as demais rotas protegidas exigem autenticação.
- **Desenvolvimento isolado:** `ATTRACTOR_AUTH_MODE=off` deve ser definido explicitamente e não deve ser usado como configuração padrão de implantação.
- **Migração:** consulte o [guia de autenticação](../security/API-AUTH.md). Provisionar `ATTRACTOR_API_KEY_PEPPER` (segredo de 32 bytes em 64 caracteres hexadecimais) e `ATTRACTOR_API_KEYS_HMAC_SHA256` (lista separada por vírgulas de digests HMAC-SHA-256 de 64 caracteres hexadecimais), além de configurar os clientes e validar chamadas autenticadas antes de promover a versão. Nunca registrar chaves, pepper ou cabeçalhos de autorização em logs.
- Esta nota descreve a linha global do produto `0.6.0`; não muda a versão separada do executor RGC (`rgc-eval/0.7.0`) nem afirma que a release global já foi publicada.

## 2026-10-17 — Fix #250: Schemathesis legacy `max_agents` checks on `/v1/audit`

- Fixed the Schemathesis contract-test configuration: `POST /v1/audit` shares `SearchRequest` with `POST /v1/opensearch`, so both routes intentionally retain legacy `max_agents` coercion (numeric strings, integral floats and booleans) restored in #169.
- The general Schemathesis run now excludes both routes, and the dedicated run includes both while excluding only `negative_data_rejection`. All other checks, including `positive_data_acceptance`, remain enabled for both routes.
- This is a test-configuration correction, not an API behavior change. OpenAPI and `SearchRequest` are unchanged.

## 2026-10-15 — Fix #182: `evidence[].canonical_url` on `r2-a`

- Fixed: an `r2-a` request with a valid `evidence[].canonical_url` returned `INVALID_INPUT / SCHEMA_VIOLATION` instead of being adjudicated. Cause: the validated `HttpUrl` reached the canonical-input serializer, which rejected the type.
- `canonical_url` now enters the canonical input (and `input_sha256`) as pydantic's normalized URL string, the same form the independence rule compares. Example: `https://example.test` and `https://example.test/` hash identically.
- No request or response schema change; the OpenAPI snapshot is unchanged. No frozen Golden, rules file or rules hash changes. Requests without `canonical_url` keep byte-identical hashes. Only rejection hashes of requests that previously failed with this field change, because those requests are now decided.

## 2026-10-12 — Item 2.5: r2-a on `POST /v1/verify`

- Added the `r2-a` request contract alongside the existing `r1-a` request contract.
- The request body accepts either `VerificationRequest` (`r1-a`) or `Judge2VerificationRequest` (`r2-a`) through an OpenAPI `oneOf`.
- Existing `r1-a` responses are preserved byte-for-byte against the captured baseline.
- The `r2-a` response exposes the canonical Judge 2 result and a nullable `response_policy`.
- Documented the `r1-a` and `r2-a` response envelope as an additive `oneOf`, plus the applicable 404 and 422 responses for audit/verification endpoints.
- Made nested `r2-a` atom and stance objects reject undeclared properties.

- Bounded all public `r2-a` offsets to the RFC 8785 safe-integer range `0..9007199254740991`.
- Documented the cross-field `end_offset > start_offset` invariant; it remains enforced in application validation because OpenAPI/JSON Schema cannot express the comparison.
- Schemathesis keeps `--checks all`; only `positive_data_acceptance` is excluded for `POST /v1/verify`, while all checks (including positive data acceptance) run for every other operation. The policy is versioned in `scripts/run_schemathesis_contract.sh`.
- Preserved legacy `require_primary_source` coercion: JSON booleans and integer `0`/`1` remain accepted, and the OpenAPI snapshot documents both forms.

## 2026-10-12 — Item 2.7: canonical-result explanations and traceability

- Added a simple explanation of at most five lines and a technical explanation copied only from the canonical Judge 2 result.
- Explanations verify `output_sha256` and reject invalid or contradictory canonical objects; `ABSTAINED` and `INVALID_INPUT` remain without factual verdicts.
- Added generated rule-to-test-to-Golden traceability for G1–G2, E1–E3, A1–A4, R0–R3 and K1–K5. The generator fails when a normative rule lacks a real test, and CI tests generated-document parity.
- Phase 2 completion is described only after this PR is merged.

## 2026-10-12 — Compatibility fix: legacy `max_agents` coercion on `POST /v1/opensearch`

- Restored the pre-#163 behavior of `max_agents`: numeric strings (e.g. `"5"`), integral floats and booleans are accepted again, as they were before #163. The change in #163 had rejected them, which broke existing clients of a legacy route.
- The OpenAPI schema keeps the preferred JSON integer form (1..100) and now describes the legacy coercion.
- Schemathesis excludes only `negative_data_rejection` for `POST /v1/opensearch`, with the reason versioned in `scripts/run_schemathesis_contract.sh`.
