# Validation record

Date: 2026-12-01. This record describes local synthetic validation and packaging only; it is not an official platform score.

## Test evidence

- Source tree: **54/54 unittest methods passed**.
- Unpacked formal `v1.0` resource ZIP: **54/54 unittest methods passed**.
- One malformed-input method contains **11 list-valued subtests**; a focused independent probe repeated them with dictionary values.
- Coverage includes positive full/partial/failed states, unrelated working directories, output-contract types and unions, source/result/audit/manuscript binding, exact and normalized quotations, literal citation placement, availability tiers, route/gap/contribution alignment, nonblocking degradation, malformed nested values, and direct or temporary report-path collision attacks.
- Two independent adversarial reviews and one focused re-review were used. Their reproduced failures were converted into regression tests. The final temporary-path alias issue was fixed and tested before freezing `v1.0`.

Run from this task directory:

```powershell
python -m unittest discover -s tests -v
```

To test an unpacked candidate rather than the source tree:

```powershell
$env:GROUNDED_SKILL_ROOT = 'C:\absolute\path\to\unpacked-skill'
python -m unittest discover -s tests -v
```

## Formal resource boundary

The `v1.0` allowlist contains six files, totaling **76,489 bytes**:

| File | SHA-256 |
|---|---|
| `SKILL.md` | `56c2a429ed4b1c19bdb56a36636c653d4779463d359b98006b87063aebc26b66` |
| `GITHUB_URL.txt` | `5e969e7d829d7317606cf14fc71f64f1aba67726bf8da56eb7eb65bac5c31b05` |
| `LICENSE.md` | `8df49a15ff05821a0d3aa49af4585779ada01134915e543ad96d89927d990def` |
| `scripts/audit.py` | `e0a98c801694ad03817b6ac5e6126af8e3d138977c6a862b156fbee4c26413ed` |
| `references/evidence-and-review.md` | `7f180f125b53106669d03585b14e1d961be7e8222e847dad6b3698e916d433c5` |
| `examples/synthetic.md` | `362854e37e8efd3bd251ff5d8fe0f2378d625a76b8c87481a0833943509fa08b` |

Resource ZIP SHA-256: `c1a9cf616263d998684574e286678cd50f82d68f32da1384fff548970cbf3952`.

The builder checks UTF-8 decoding, LF-only line endings, suffixes, per-file and aggregate size, symlinks, frontmatter keys, credential/private-path patterns, exact copies, ZIP membership, and CRC. Tests, caches, development logs, prepared answers, and credentials are not formal resources.

## CLI dry-run

Pinned Playground CLI: `0.1.59`; package SHA-256 was checked against the official installer before local use.

- Conversation-record trace validation: **11/11 events usable**.
- The trace is a redacted visible-context export, not a native complete host log; tool entries summarize observed outputs.
- ARM dry-run ZIP: 176,149 bytes; SHA-256 `5cc629beb12c421eb14347e196f7a4aa2f03cfe17c951b04767ae646b3bd51a3`.
- No attempt was created by dry-run.
- ZIP audit found no path traversal or credential patterns. All six files matched the frozen candidate in both `outputs/` and `results/` (12 verified copies).

## Interpretation limits

The auditor proves only the mechanical properties it implements. It does not replace semantic review, verify that a prose passage is well written, or guarantee official evaluation performance. Synthetic fixtures demonstrate behavior on controlled inputs, not hidden-case results. Official scores must be reported separately from terminal attempt records.
