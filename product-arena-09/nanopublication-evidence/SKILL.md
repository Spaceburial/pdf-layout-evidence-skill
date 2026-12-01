---
name: nanopublication-evidence
description: Use when a request asks to convert scientific papers or passages into machine-readable atomic assertions, nanopublication-like records, claim–evidence tables, or JSON with verbatim evidence, precise locations, provenance, and quality checks. Do not trigger for ordinary summaries, translations, or question answering that does not request structured assertions with traceable evidence.
---

# Nanopublication evidence builder

Produce faithful atomic assertions whose evidence can be reopened and checked. Favor the requested main result over auxiliary paperwork. This Skill creates local, unpublished JSON records; it does not sign or publish RDF nanopublications or mint Trusty URIs.

## Runtime contract

1. Read `/input/task.md`, `/input/case.json`, and `/input/environment/resources.yaml` when present. Resolve bundled paths relative to the `environment/` directory. Inspect the actual materials; labels and domain tags are not evidence.
2. Preserve the original `case_id` and every original `output_contract` field and type in `/app/output/result.json`. If the contract gives a different schema, that schema takes precedence; add the canonical fields below only when compatible.
3. Work under `/app/work`; put final results and inspection artifacts under `/app/output`. Save an honest `partial` result early, then improve it atomically. Never overwrite the source material.
4. Set `SKILL_DIR` to the actual loaded Skill directory (`/skills/weekly-skill` in the official runtime), not the current directory. Python 3.9+ and the standard library are sufficient for the auditor. Use `python3`, falling back to `python` only after checking availability.

## Workflow

### 1. Establish scope and an early deliverable

Identify the requested paper passages, assertion types, exclusions, and output fields. Do not extract the whole paper indiscriminately. Write `/app/output/result.json` immediately with the original `case_id` and all contract fields using type-compatible partial values. Use the contract-designated nonfinal status and limitation fields. With the canonical schema, use `status: "partial"`, `sources`, `assertions`, concrete `uncertainties`, and `change_records`; with a custom contract, preserve its field names, types, and enum values rather than forcing canonical names or a `"partial"` enum that it does not allow. Record the input scope and every material limitation.

### 2. Register and read each source

Create one `S...` source record per actual document version. Copy title, authors, year, DOI/other identifiers, and version only from available material or supplied metadata; use `null` or an empty collection plus a specific uncertainty when unknown. Record the actual locator, original-file `content_sha256`, and separate `extracted_text_sha256` when computable.

For deterministic registration and page/block preparation, use a dedicated work directory:

```bash
python3 "$SKILL_DIR/scripts/nanopub_prepare.py" \
  --source S001=/actual/source/path/from/resources.yaml \
  --output-dir /app/work/nanopub
```

Replace the placeholder with an actual bundled path. Repeat `--source` for multiple actual files. The preparer supports UTF-8 text and PDF; PDF extraction calls the declared `pdftotext` tool with at most 120 seconds per file and a default cumulative preparation budget of 480 seconds, reserving time for reading and final writing. Inspect `manifest.json` and the block indexes. Exit code 0 means processing ran; a `partial` manifest or any listed page issue still requires visual/OCR review and must not be treated as complete coverage. If preparation fails, continue with the provided parsing/rendering tools when possible and preserve the concrete failure in the partial result.

For PDFs, extract text with page breaks and inspect relevant rendered pages, figures, tables, captions, and footnotes. Preserve printed page numbers where available. Use OCR for image-only regions when the provided tools permit. Never convert an unreadable or unexamined region into `not reported`. Keep extraction method and failures visible.

### 3. Build a scoped candidate list

Cover every requested key conclusion, including negative results, limitations, conditions, and conflicting statements when in scope. Distinguish the paper's own results from cited prior work, authors' interpretations, hypotheses, recommendations, methods, and definitions. Do not treat entity co-occurrence as a relationship.

### 4. Split into atomic assertions

One assertion must have one independently truth-evaluable proposition. Split coordinated results, distinct numerical observations, and separate causal or comparative claims. Keep subject, relation direction, object, polarity, modality, population/system, intervention/comparator, time, dose, experimental conditions, values, and units together when they affect truth.

Map `predicate` to `references/relation-vocabulary.json`; retain `predicate_raw` when useful. Use `other` only with `predicate_raw` and `mapping_rationale`. Never upgrade association to causation, a nonsignificant result to proven equivalence, or a suggestion to an established fact. Apply `references/extraction-rules.md` for splitting, de-duplication, conflicts, and difficult cases.

### 5. Bind minimum sufficient evidence

Give every assertion one or more evidence records containing a verbatim `quote`, `source_id`, and precise `location` (page plus section/paragraph, or figure/table/cell, with character offsets when available). Use the smallest set of spans that supports every essential part of the assertion; add a separate methods/caption/footnote span only when needed. Do not paste an entire abstract as a substitute for evidence selection.

`support: direct` means the source directly states the proposition; `indirect` marks an inference; `contradicting` marks opposing evidence; `context` alone is insufficient. Preserve conflicts rather than averaging them away. If qualifiers genuinely reconcile opposing spans, record a concrete `conflict_resolution`; otherwise the conflict remains material. A key assertion without adequate support must remain uncertain and make the case `partial` or `unanswerable`, not become a confident fact.

### 6. Assemble the canonical result

Unless the original contract specifies otherwise, use `nanopub-result/v1` as `schema_version` and follow `references/field-dictionary.md`:

- Root: `case_id`, `schema_version`, `status`, `sources`, `assertions`, `uncertainties`, `change_records`.
- Assertion: `assertion_id`, `identifier`, `statement`, `subject`, `predicate`, `object`, `polarity`, `modality`, `claim_type`, `scope`, `conditions`, `evidence`, `confidence`, `uncertainty`.
- Use stable local IDs such as `A001`, `E001`, and `S001`; `identifier` must be explicitly local, for example `local:case-id#A001`. Do not invent external identifiers or calibrated probabilities.
- `confidence` contains a categorical `level` and a concrete `basis` tied to evidence quality and directness. Unknown values remain unknown; do not fill them from domain expectations.

### 7. Audit deterministically and review semantically

For each source with a readable UTF-8 text extraction, pass it as `ID=path`; repeat `--source` for multiple sources. Run from any working directory:

```bash
python3 "$SKILL_DIR/scripts/nanopub_audit.py" validate \
  --result /app/output/result.json \
  --case /input/case.json \
  --source S001=/app/work/S001.txt \
  --report /app/output/validation.json
```

Fix all errors without weakening the evidence. Review every warning and either resolve it or record why it is acceptable. The auditor checks structure and quotation identity, not scientific entailment. Manually recheck each assertion for subject/object swapping, omitted negation or qualifiers, group/time-point mix-ups, relation strength, own-versus-cited origin, and minimum sufficient evidence.

### 8. Finish honestly

Use `success` only when the requested scope is covered and no unresolved material limitation remains. Use `partial` when a usable subset exists but coverage, access, support, or conflicts remain; name the exact limits and manual takeover locations. Use `unanswerable` when the material cannot support the requested answer, `refused` for a boundary refusal, and `failed` for execution failure. Keep `sources`, `uncertainties`, and `change_records` truthful in all cases.

A compact, fully synthetic input, 20-assertion output, and reusable question set are under `examples/`; they are not formal cases or scientific findings. `examples/minimal-call.md` shows the complete invocation.
