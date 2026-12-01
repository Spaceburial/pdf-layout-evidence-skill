# Nanopublication Skill v1 validation record

Date: 2026-12-01. Challenge: `product-arena-09-0e8befd4`.

## Evidence type

These are local synthetic and deterministic engineering checks, not official-case results, human benchmark annotations, or platform scores. Two independent subagent reviews were used for defect discovery; they are not human peer review.

## Executed checks

- Auditor suite: 45/45 passed.
- Source-preparation suite: 8/8 passed.
- Same suites after extracting the formal resource ZIP into a fresh directory: 53/53 passed.
- Synthetic example: 20 atomic assertions, 21 evidence records, 0 validation errors, 0 warnings, all quotations matched exactly.
- Real file-format integration: a newly generated synthetic PDF was processed with the actual `pdftotext` executable; original-PDF and extracted-text SHA-256 values were separately recomputed and verified.
- Contract tests cover original field presence, JSON types and enums, nested `required`/`properties`/`items`, custom noncanonical contracts, canonical inference, the `nanopublications` alias, and early honest failure states.
- Adversarial tests cover tampered and whitespace-normalized quotes, offsets, page mismatch, source-block mismatch, duplicate IDs/statements, modality-aware deduplication, reconciled and unresolved conflicts, numeric notation, malformed JSON types, missing material, and unsafe source IDs.
- The formal allowlist contains 12 UTF-8/LF text files, 106,395 bytes in total, no symlinks or detected credentials. ZIP CRC and entry permissions were checked.

Resource ZIP SHA-256: `ef1ace88fa921fffc86348af59fe5d32783d775ee09372646bfdf504b7dd9c68`.

## Reproduce locally

From `product-arena-09/`:

```bash
python3 development/test_nanopub_audit.py
python3 development/test_nanopub_prepare.py
python3 development/build_submission.py
```

The PDF integration test requires Matplotlib and `pdftotext`; the Skill's text auditor itself uses only the Python standard library. Runtime PDF preparation requires the declared `pdftotext` tool.

## Limits

No official fixed case, whiteboard, baseline answer, or native DeepSeek Harness output was available or used. The tests do not estimate a platform score. Semantic entailment still requires source review; a quote match proves text identity only. Scanned-PDF OCR quality, complex multi-column reading order, and the official Linux runtime remain unverified locally. Local JSON Schema support is limited to `type`, `enum`, `required`, `properties`, and `items`; other constraints must be checked manually.
