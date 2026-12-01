---
name: grounded-introduction-writing
description: Use when writing, revising, reorganizing, translating, or auditing an Introduction, Related Work, research background, research gap, contribution statements, or their citations from a target manuscript and supplied scientific sources; supports bilingual and venue-specific deliverables. Do not use for general chat, a standalone full-paper translation, or data analysis without a manuscript-writing or citation-audit deliverable.
---

# Grounded Introduction and Related Work

Produce clean scholarly prose and a compact, inspectable chain from each important claim to its evidence. Favor a complete useful manuscript over elaborate planning files.

## 1. Establish the task and evidence contract

1. Read the actual task, target manuscript, notes, bibliography, and supplied reference texts. For the challenge runtime, read `/input/task.md` and `/input/case.json` first. If `/input/environment/resources.yaml` exists, resolve bundled paths relative to its `environment/` directory; inspect the referenced files rather than trusting labels.
2. Preserve the original `case_id` and every original `output_contract` field and type. Follow the requested action, audience, section boundaries, language, length, citation style, and editable format. A citation-only or revision task does not require unrelated new sections.
3. Work under `/app/work` and write final artifacts under `/app/output` in the challenge runtime. In ordinary use, use the user's paths. Save a supported partial manuscript early; never postpone all output until every reference is resolved.
4. Inventory sources and assign stable IDs (`T0` for the target, `S01`... for other works). Record path/URL, SHA-256 when obtainable, metadata provenance, and one availability tier: `full_text`, `partial_text`, `abstract_only`, `metadata_only`, or `unreadable`. Deduplicate only after checking identifiers and version differences.
5. Read PDFs with the available parser or `pdftotext`; inspect relevant pages, captions, tables, or figures when extraction is ambiguous. An unreadable PDF is not an empty paper. Record the limitation and use only genuinely available evidence.

Do not use model memory as a source. External retrieval is optional only when the task permits it; verify the original record and supporting text before citing a discovered work.

## 2. Extract facts before writing

Read the target first. Record its problem, scope, assumptions, method components, actual figures/tables, datasets or study objects, metrics, numerical results with direction and conditions, stated limitations, and availability claims. A contribution requires target-section evidence, not merely an abstract promise.

For each potentially relevant reference, selectively read the sections needed for the intended comparison rather than concatenating every full text. Preserve a short verbatim quote and the most precise available locator (page, section, table/figure, paragraph, or supplied block). Keep observation, the source authors' interpretation, and your cross-source inference distinct.

Build `/app/work/evidence.json` using the schema in `references/evidence-and-review.md`; export the final copy to `/app/output/evidence.json` before the audit. For a small task, keep only the needed records, but retain these links:

- `source -> evidence quote + locator -> atomic manuscript claim -> citation`;
- `route -> member sources + shared comparison axes`;
- `gap -> supporting claims/evidence + closest-work countercheck + target response`;
- `contribution -> target method/result/figure/table evidence`.

`abstract_only` supports high-level objectives, approaches, and findings explicitly present in the abstract; it does not support unseen implementation details, figure readings, or numerical results. `metadata_only` cannot support substantive claims. Preserve conflicting author/year/venue/version assertions with provenance instead of silently choosing one.

## 3. Plan the argument, then draft the main artifact

Create a compact paragraph plan before a full Introduction or Related Work. Group literature by research question, assumptions, mechanism, or technical route—not by year or one-paper-per-paragraph. Select comparison axes meaningful for the actual field, such as problem setting, data/population, method, evidence, evaluation, and limitations. Give closely related or contested works more detail; use representative citations for background or tools without forcing equal treatment.

Derive each gap from an explicit limitation, a recurring boundary, an unsupported combination, an evaluation mismatch, or conflicting findings. Actively inspect the closest supplied works for counterexamples; narrow or abandon the gap if one already addresses it. Absence from the supplied set or an abstract is not proof of global novelty. Label the gap as reported or cross-source inference in the evidence file, while writing the manuscript at the strength the evidence supports.

Map every contribution to actual target evidence. Preserve comparator, metric, unit, direction, dataset/population, and conditions. Do not turn “improved over the supplied comparator” into “state of the art”, an observed association into causation, or a planned resource into a released one.

Draft the requested editable manuscript now:

- **Introduction:** specific problem and constraint -> concise field map -> evidence-bounded gap -> target approach -> aligned contributions. Avoid generic importance openings and a long mechanical chapter map.
- **Related Work:** route-level claim -> multi-paper comparison on common axes -> boundary or trade-off -> transition/positioning relative to the target. Avoid a sequence of isolated abstracts.
- Put citations on the exact externally verifiable claims they support. Split compound claims when their evidence differs. Record each claim's literal `citation_markers` (for example, `[1]`, `(Author, 2025)`, or `\cite{key}`) in the evidence map. Avoid both unsupported claims and irrelevant citation padding.
- Use the requested language and citation style. If style is unknown, use consistent author–year citations and a real bibliography; record this choice outside the manuscript. Keep original author names and titles unless an official translation is supplied.
- Match verbs to evidence: established results state what the source shows; preliminary results remain preliminary; inferred gaps and prospects remain identifiable as inference or prospect.
- Keep internal IDs, audit comments, placeholders, and process instructions out of clean manuscript prose. Narrow or omit unsupported statements and disclose the omission in `uncertainties`.

For revision, retain the user's voice and unaffected text, and record substantive changes with target, reason, and evidence. For bilingual output, translate scientific meaning and terminology rather than altering claim strength or metadata.

## 4. Separate semantic review from mechanical audit

After a complete draft, review it against the sources as a skeptical reviewer. Check entity binding, polarity, causality, numerical direction and units, scope, citation necessity and sufficiency, route coherence, closest-work counterexamples, and every contribution link. Repair affected claims rather than adding generic caveats.

Before the mechanical audit, write a complete `/app/output/result.json` with all contract fields, honest status, sources, uncertainties, changes, and `audit: {"path": "/app/output/audit.json"}`. The report records the actual audit result; do not insert a self-declared audit score or status into `result.json`.

Then run the standard-library-only auditor when Python is available:

```bash
python3 /skills/weekly-skill/scripts/audit.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --evidence /app/output/evidence.json \
  --manuscript /app/output/manuscript.md \
  --report /app/output/audit.json \
  --require-full
```

Use the actual installed Skill path and task-specific artifact names in every runtime; `manuscript.md` above is the default for a Markdown deliverable. Omit `--require-full` when the task does not request all four argument elements. For DOCX or another binary editable format, also export a faithful UTF-8 Markdown/text manuscript for this audit and generate the requested real PDF/PNG preview. If `python3` is unavailable, use `python`; if neither exists, perform the listed checks manually. The auditor is not a semantic oracle and must never delay saving the manuscript. Read `references/evidence-and-review.md` for exit codes and limitations.

## 5. Final output and honest completion

After auditing, repair errors and rerun the auditor whenever an audited input changes, so the report hashes bind the final files. Preserve all original contract fields in `/app/output/result.json` and add or populate:

- `status`: `success`, `partial`, or `failed`;
- `artifacts`: actual editable paths, with manuscript/revision/citation-result roles;
- `sources`: source IDs, real paths/URLs, availability, metadata and evidence locators;
- `uncertainties`: specific missing material, conflicts, unverified citations, style assumptions, and affected claims;
- `change_records`: created/revised/deleted/verified content and reasons;
- `audit`: actual report path; the linked report contains the mechanical result and final input hashes, without presenting it as semantic certification.

Use `success` only when the requested deliverable is complete and no unresolved substantive blocker remains. Use `partial` when a usable result exists but a material limitation remains; identify exactly what is limited. Use `failed` when no usable requested artifact can be produced. Do not leave initialization placeholders or claim unperformed checks. Ensure the final JSON parses and all referenced artifacts exist.

Plan to use no more than 32 model requests, batch related reading and review, and reserve finalization time. In the challenge runtime, stop expanding the literature by about 600 seconds and reserve the remaining budget for verification and output; the external limits remain 64 requests, 900 seconds, and 16384 tokens per response.

## Minimal synthetic invocation

Input: “Using `target.md` and the two supplied source excerpts in `examples/synthetic.md`, write a short English Introduction and Related Work with author–year citations. Preserve `case_id=demo-synthetic` and the two requested output fields.” This fixture is fictitious and demonstrates the interface, not a formal case or measured score. Expected outputs are a clean manuscript, its claim/evidence map, a contract-preserving `result.json`, and an audit report; unsupported global novelty and additional results are explicitly disallowed.
