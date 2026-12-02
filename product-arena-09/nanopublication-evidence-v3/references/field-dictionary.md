# Result field dictionary (`nanopub-result/v1`)

The original case `output_contract` always takes precedence. The fields below are the default canonical representation when the contract does not prescribe another shape. With an original contract, canonical deep checks are opt-in through `schema_version: "nanopub-result/v1"`; similarly named custom `sources` or `assertions` fields do not opt in. Unknown metadata uses `null` or an empty collection together with a specific uncertainty; it is never inferred from filenames or domain expectations.

## Root object

| Field | Type | Meaning |
|---|---|---|
| `case_id` | original type and value | Exact identifier copied from `case.json`; changing JSON type is a mismatch even when values compare equal in Python. |
| `schema_version` | string | `nanopub-result/v1` when the canonical schema is used. |
| `status` | string | `success`, `partial`, `unanswerable`, `refused`, or `failed`. |
| `sources` | array | Actual document versions used by the assertions. |
| `assertions` | array | Atomic, independently assessable scientific propositions. |
| `uncertainties` | array | Case-level access, coverage, metadata, support, or conflict limitations; each entry names the affected material. |
| `change_records` | array | Actual processing and revision actions, in order; no invented model or runtime claims. |

`success` means the requested scope is complete and materially supported. `partial` means a usable result exists but a material gap remains. `unanswerable` means the inspected material cannot answer the request. `failed` describes an execution failure, not a scientific negative result.

## Source object

| Field | Type | Meaning |
|---|---|---|
| `source_id` | string | Stable local ID such as `S001`. |
| `title` | string or null | Document title exactly as supported by the material. |
| `authors` | array of strings | Reported author names; empty when unavailable and explained. |
| `year` | integer, string, or null | Reported publication year or version year; null when not applicable or unknown. |
| `version` | string or null | Preprint/version label, supplied revision, or other actual version marker. |
| `identifiers` | object | Actual identifiers such as `doi`, `pmid`, or `arxiv`; empty when none are available. |
| `locator` | string | Actual input path, repository path, URL, or other reopenable locator. |
| `content_sha256` | string or null | SHA-256 of the actual original source file when computable; null otherwise. |
| `extracted_text_sha256` | string or null | SHA-256 of the UTF-8 text extraction supplied to the auditor; this is distinct from the original-file hash for PDFs. |

Multiple versions or genuinely different documents receive different source IDs. Citing a paper does not prove that its original full text was inspected. For `cited_prior_work`, the evidence source is the inspected citing document unless the original work was actually inspected and separately registered. Include attribution wording needed to establish origin, and record any supplied-metadata/document disagreement as an uncertainty.

## Assertion object

| Field | Type | Meaning |
|---|---|---|
| `assertion_id` | string | Stable case-local ID such as `A001`. |
| `identifier` | string | Explicitly local record identifier, for example `local:demo#A001`; not a published Nanopublication URI. |
| `statement` | string | One self-contained proposition with essential qualifiers and values. |
| `subject` | string or object | Entity, system, or concept making the assertion; an object form has a nonempty `label` and may carry an actual external `identifier`. |
| `predicate` | string | A key from `relation-vocabulary.json`, or `other` with the required mapping fields. |
| `object` | string or object | Target, property, value, or outcome. Quantitative objects should include `label`, `value`, and `unit` when reported. |
| `polarity` | string | `positive` or `negative`; negation must also remain clear in `statement`. |
| `modality` | string | `asserted`, `suggested`, `hypothesized`, or `recommended`. |
| `claim_type` | string | `own_result`, `cited_prior_work`, `author_interpretation`, `hypothesis`, `recommendation`, `method`, `definition`, `background`, or `limitation`. |
| `scope` | string or null | Population, material system, dataset, study arm, or other boundary; null only when genuinely not applicable or unavailable. |
| `conditions` | array of strings | Conditions that change truth, such as dose, time point, comparator, assay, temperature, or illumination. |
| `evidence` | array of evidence objects | Minimum sufficient supporting and any relevant opposing spans. |
| `confidence` | object | `level` (`high`, `medium`, or `low`) and a concrete `basis`; this is not a calibrated probability. |
| `uncertainty` | array | Assertion-specific residual ambiguity, indirectness, conflict, or missing qualification; nonempty for indirect-only evidence. |
| `conflict_resolution` | string; optional | Evidence-specific rationale explaining why opposing spans are reconciled by scope or qualifiers; required before `success` when `contradicting` evidence is present. |

## Evidence object

| Field | Type | Meaning |
|---|---|---|
| `evidence_id` | string | Stable local ID such as `E001`. Reuse an ID only for byte-identical evidence content. |
| `source_id` | string | Existing registered source ID. |
| `quote` | string | Verbatim source text. Within-page, whitespace-only line wrapping differences may be marked `normalized_whitespace`; silent corrections and cross-page splices are forbidden. |
| `location` | object | Page plus section/paragraph, figure/table/cell, source block, or character offsets sufficient to reopen the span. |
| `support` | string | `direct`, `indirect`, `contradicting`, or `context`. |
| `extraction_method` | string | `text`, `ocr`, `visual`, or `manual`. |
| `verification` | string | `exact`, `normalized_whitespace`, `ocr`, `visual`, or `unverified`. |

A location may contain `page`, `printed_page`, `section`, `paragraph`, `figure`, `table`, `cell`, `source_block_id`, `char_start`, and `char_end`. Character offsets are zero-based and end-exclusive against the supplied extracted text. At least one meaningful location component is required. A quotation match establishes text identity only; it does not establish that the quotation semantically supports the assertion.

## Maintenance and compatibility

Change `schema_version` when field meanings or required types change. Update the field dictionary, relation vocabulary, synthetic example, and tests together. The auditor is backward-compatible with unknown extra fields and never removes original contract fields. JSON must remain strict: `NaN`, `Infinity`, and `-Infinity` are rejected; use `null` with a concrete uncertainty for unavailable numeric values. No network service, RDF library, signing key, or external model is required by the deterministic validator.
