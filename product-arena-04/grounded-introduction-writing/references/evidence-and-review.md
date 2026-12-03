# Evidence schema, review protocol, and reuse limits

This resource is loaded only when constructing or auditing a strict `evidence.json`. It defines a small interchange format; it does not prescribe manuscript headings or replace scientific judgment. For ordinary tasks, complete the main manuscript and lightweight source-to-text mappings first; do not create this evidence graph solely to run the auditor.

## 1. Evidence schema fragments (not a runnable document)

The following JSON block illustrates field shapes, not a self-contained evidence document. Resolve or remove every referenced ID before auditing; omitting an irrelevant optional record is valid, but leaving a dangling reference is not. A complete runnable fixture is maintained in the public tests.

```json
{
  "schema_version": "grounded-writing-evidence/v1",
  "case_id": "demo-synthetic",
  "sources": [
    {
      "source_id": "S01",
      "path": "sources/source-1.md",
      "url": null,
      "sha256": "64 lowercase hexadecimal characters when obtainable",
      "availability": "full_text",
      "text_path": "work/source-1.txt",
      "metadata": {
        "citation_key": "Alphanumeric-stable-key",
        "authors": ["Actual Author"],
        "year": "2025",
        "title": "Actual title",
        "venue": "Actual source or arXiv",
        "doi": null
      },
      "metadata_provenance": ["sources/source-1.md, title block"]
    }
  ],
  "evidence": [
    {
      "evidence_id": "E-S01-01",
      "source_id": "S01",
      "locator": "Section 2, page 3",
      "quote": "A short verbatim passage supporting one claim.",
      "match": "exact"
    }
  ],
  "target_facts": [
    {
      "fact_id": "F01",
      "kind": "method",
      "statement": "The target method contains the stated component.",
      "label": null,
      "evidence_ids": ["E-T0-01"]
    }
  ],
  "claims": [
    {
      "claim_id": "C01",
      "section": "related_work",
      "role": "comparison",
      "text": "An atomic sentence or clause copied from the clean manuscript (Actual Author, 2025).",
      "citation_keys": ["Alphanumeric-stable-key"],
      "citation_markers": {"Alphanumeric-stable-key": "(Actual Author, 2025)"},
      "source_ids": ["S01"],
      "evidence_ids": ["E-S01-01"],
      "support": "supported"
    }
  ],
  "routes": [
    {
      "route_id": "R01",
      "name": "A meaningful methodological route",
      "source_ids": ["S01"],
      "axes": ["assumptions", "evaluation"],
      "claim_ids": ["C01"]
    }
  ],
  "gaps": [
    {
      "gap_id": "G01",
      "claim_ids": ["C02"],
      "evidence_ids": ["E-S01-01", "E-S02-01"],
      "basis": "cross_source_inference",
      "countercheck": {
        "closest_source_ids": ["S01", "S02"],
        "finding": "The closest works cover separate components but not the bounded combination.",
        "status": "checked"
      },
      "target_fact_ids": ["F01"]
    }
  ],
  "contributions": [
    {
      "contribution_id": "K01",
      "kind": "method",
      "claim_ids": ["C03"],
      "target_fact_ids": ["F01"]
    }
  ]
}
```

Use `T0` as the target source and `E-T0-*` for its evidence. Valid availability values are `full_text`, `partial_text`, `abstract_only`, `metadata_only`, and `unreadable`. Valid claim support values are `supported`, `partial`, `contradicted`, `unverified`, and `author_inference`. Valid evidence match values are:

- `exact`: the quote occurs verbatim in the readable `text_path`;
- `normalized`: it occurs after Unicode NFC and whitespace normalization only;
- `unverified`: no suitable text layer is available or the locator needs human inspection.

A normalized or unverified match is not a semantic failure, but it limits mechanical verification. Do not dehyphenate or fuzzy-match a quote and call it exact. If a quote supports only part of a compound claim, split the claim or mark it `partial`.

## 2. Claim and citation rules

An atomic manuscript claim may be a full sentence or an independently supported clause. Its `text` must occur in the clean manuscript after whitespace normalization. External claims identify the cited source and the minimal supporting evidence. `citation_markers` maps each external `citation_key` to the literal marker attached to that atomic claim; the same combined marker may serve several sources in a synthesis. Numeric, author–date, footnote, and LaTeX markers are supported. Multiple citations are appropriate for a genuine synthesis or independent support, not for increasing citation counts.

Target approach and contribution claims may cite `T0` through evidence without an external citation key. Method contributions map to method evidence; empirical contributions map to result, figure, or table evidence; resource and availability claims map to evidence that the resource actually exists. A theoretical contribution maps to the actual derivation, theorem, or proof.

Bibliographic identity and claim support are separate checks. Confirm authors, year, title, venue/source, DOI or other identifier from the supplied paper or an appropriate original record. A syntactically valid DOI does not prove that it belongs to the cited paper. Preserve preprint and published versions as distinct assertions when their year or venue differ.

## 3. Gap and contribution review

For each gap, ask which supplied work is closest to invalidating it. Record that work and the actual finding of the countercheck. A defensible bounded gap may state that the reviewed studies treat two capabilities separately, use incompatible assumptions, or do not evaluate a specified setting. Do not infer that no work anywhere has addressed the problem unless the supplied evidence and task-authorized search genuinely support that scope.

For each contribution, compare its wording with the linked target fact. Retain baselines/comparators, datasets or populations, metrics, units, numerical direction, statistical qualifiers, and limitations. Remove unsupported superlatives, causal language, deployment claims, code/data availability, and breadth beyond the reported setting.

## 4. Auditor behavior

The script checks:

- strict JSON parsing, unique IDs, cross-references, and common output-contract field presence/types, including JSON Schema union types;
- consistency of `case_id`, source registry, real manuscript/source/audit paths, availability values, and local SHA-256 values when supplied;
- source metadata completeness for cited works and DOI syntax when a DOI is supplied;
- occurrence of claim text and literal citation markers in the manuscript, and evidence quotes in readable text layers;
- evidence and availability-tier support for claims, route-to-source claims, gap counterchecks, and contribution-to-target evidence links;
- specific affected IDs for uncertainties, blocking uncertainties, placeholder text, missing artifacts, and full-coverage elements with `--require-full`.

Write a complete result object before auditing, with `result.audit.path` pointing to `--report`. Every contracted `*_path` or `*_file` must identify an existing file listed in `artifacts`; the main text may use a manuscript, revision, citation-result, or writing-result role. The report path must be distinct from every audited input. If any audited file changes, rerun the auditor so the report's SHA-256 values match the final files. The report is authoritative for the mechanical result; do not add a self-declared audit score to `result.json`.

Run from any working directory with explicit paths. Exit `0` means no mechanical errors; warnings may remain. Exit `1` means the audit ran and found one or more mechanical errors. Exit `2` means invalid arguments, unreadable/malformed input, or an internal failure prevented a normal audit. The report distinguishes errors from warnings whenever it can be written. With `--require-full`, missing elements are errors for `success` but warnings for an honestly disclosed `partial` result.

The auditor does **not** establish semantic entailment, research significance, literature completeness, narrative quality, venue compliance, or a platform score. A textual overlap heuristic is deliberately not used as a citation verifier.

## 5. Failure handling and graceful degradation

- **Missing reference full text:** use only genuinely available abstract or metadata claims; identify the tier and affected claims.
- **Missing target methods/results:** continue supported background or Related Work, suppress unsupported contributions, and use `partial`.
- **Unreadable source or parser failure:** record the actual failure; do not treat an empty extraction as evidence of an empty paper.
- **Conflicting metadata:** preserve both assertions and their provenance; do not silently merge versions.
- **Unknown venue or citation format:** use neutral structure and consistent author–year citations; disclose the assumption outside clean prose.
- **Unsupported gap:** narrow it to the reviewed evidence or omit it; never fill the gap from model memory.
- **Tool failure:** preserve the manuscript and perform semantic/mechanical checks manually. Do not enter a retry loop.

Material missing input, inability to judge, and execution failure are different states. A usable but limited manuscript is `partial`, not `failed`; an incomplete draft with unresolved substantive support is not `success`.

## 6. Fair gain evaluation for reuse

When comparing against a baseline outside the formal platform, use identical source files, task instructions, model, tools, response limits, and time/request budgets. Evaluate accepted-draft quality rather than first-draft speed alone. Record actual wall time, model requests, output tokens, number of human correction rounds, supported/partial/contradicted claims, irrelevant citations, metadata errors, route synthesis, gap validity, and contribution fidelity. Blind the reviewer to condition where feasible.

No baseline comparison is bundled as a claimed result. The synthetic example and local tests demonstrate mechanics and degradation only. Similarity to an existing Related Work section is not a correctness metric, and an LLM judge is not a substitute for source inspection.

## 7. Method references and scope

The workflow adapts general findings from full-text Related Work generation, evidence-linked synthesis, and citation-support evaluation. Selective section reading and bounded working memory motivate the reading stage. [Liu 2025](https://doi.org/10.18653/v1/2025.findings-acl.366) Quotation-to-theme-to-section synthesis motivates the evidence map. [Singh 2025](https://doi.org/10.18653/v1/2025.acl-demo.49) Citation recall/precision and explicit insufficient-evidence outcomes motivate separate support checks. [Gao 2023](https://doi.org/10.18653/v1/2023.emnlp-main.398) [Wadden 2020](https://doi.org/10.18653/v1/2020.emnlp-main.609)

No external project code, model, database, or remote API is required. These works motivate design choices; they do not provide evidence of this Skill's formal performance.
