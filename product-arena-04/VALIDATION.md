# Validation record

Updated: 2026-12-03. Local synthetic tests and packaging checks are distinguished from official platform outcomes.

## Official outcomes

- `v1.0`, attempt `137287`, job `108465`: **62/100**, `status=scored`, `execStatus=completed`, `state=final`, `scoreIsFinal=true`, `harbor_errors=0`.
- `v2.0`, attempt `138475`, job `109429`: **63/100**, `status=scored`, `execStatus=completed`, `state=final`, `scoreIsFinal=true`, `harbor_errors=0`; updated at `2026-12-03T02:39:17+00:00`. V2.0 is the final retained candidate.
- Both scored attempts received: “Received and graded in full. Solid — refine for a more complete and rigorous solution.” No case-level rubric was exposed; `trace_score=null` and `trace_factor=1`.
- Original attempt `133648` was marked `execStatus=failed`, `state=failed` as an identical-bundle duplicate. The platform stated that only latest v1.0 attempt `137287` was scored; the duplicate has no official score.
- The observed aggregate change from v1.0 to v2.0 is **+1 point**. It does not identify the contribution of any individual instruction or hidden case.
- `v3.0` adds lightweight coverage and verification closure to v2.0. It scored **64/100** in attempt `139585`, `state=final`, `scoreIsFinal=true`, `harbor_errors=0`; updated at `2026-12-03T11:52:48+00:00`.
- `v4.0` adds per-claim external-evidence mappings to v3.0. It has passed local checks but has no official score at the time of this candidate publication.

## v2.0 design delta

The scored v1.0 required a full evidence graph and strict audit. V2.0 makes the main manuscript and two semantic review passes mandatory, while strict `evidence.json` and the auditor are optional and contract-dependent. It adds explicit paragraph-level rhetorical review, lighter source-to-output mappings, revision preservation, and scoped `--require-full` use. The auditor itself is unchanged from v1.0.

These changes address a reproducible design difference, not a demonstrated cause of the v1.0 score. No hidden case or baseline answer was inspected.

## Test evidence

- v1.0 source tree and unpacked formal ZIP: **54/54 unittest methods passed** in each run.
- v2.0 source tree: **54/54 unittest methods passed**.
- v2.0 unpacked formal ZIP: **54/54 unittest methods passed**.
- v3.0 source tree and unpacked formal ZIP: **54/54 unittest methods passed** in each run.
- v4.0 source tree and unpacked formal ZIP: **54/54 unittest methods passed** in each run; its synthetic result JSON parses with three mappings for three external claims.
- One malformed-input method contains **11 list-valued subtests**; a focused independent probe repeated them with dictionary values.
- Coverage includes positive full/partial/failed states, unrelated working directories, output-contract types and unions, source/result/audit/manuscript binding, exact and normalized quotations, literal citation placement, availability tiers, route/gap/contribution alignment, nonblocking degradation, malformed nested values, and direct or temporary report-path collision attacks.
- Independent reviews identified concrete failures that were converted into regression tests. A final writing-first review also checked optional-audit consistency, scoped task behavior, source mappings, and synthetic prose support.

Run from this task directory:

```powershell
python -m unittest discover -s tests -v
```

To test an unpacked candidate rather than the source tree:

```powershell
$env:GROUNDED_SKILL_ROOT = 'C:\absolute\path\to\unpacked-skill'
python -m unittest discover -s tests -v
```

## v2.0 formal resource boundary

Six files, totaling **78,694 bytes**:

| File | SHA-256 |
|---|---|
| `SKILL.md` | `15fbe7f9a55812534b363c975b62c84227e9ce92ace508608ac4d4e32ff64631` |
| `GITHUB_URL.txt` | `5e969e7d829d7317606cf14fc71f64f1aba67726bf8da56eb7eb65bac5c31b05` |
| `LICENSE.md` | `8df49a15ff05821a0d3aa49af4585779ada01134915e543ad96d89927d990def` |
| `scripts/audit.py` | `e0a98c801694ad03817b6ac5e6126af8e3d138977c6a862b156fbee4c26413ed` |
| `references/evidence-and-review.md` | `60ff96d966588f03a2032e3199f1e3e03d1ee00871a852f40b9d3d0ac31f3c46` |
| `examples/synthetic.md` | `d01c1ea9b7ca2b9454c443d7b9fffafd5863897bde1072ca34ee18fb87a2a6ee` |

Resource ZIP SHA-256: `4c74c28b3ee104b3481d402483c5adbba8741a3a6cff58299a5cbd4629552229`.

The builder checks UTF-8 decoding, LF-only line endings, suffixes, per-file and aggregate size, symlinks, frontmatter keys, credential/private-path patterns, exact copies, ZIP membership, and CRC. Tests, caches, development logs, prepared answers, and credentials are not formal resources.

## v3.0 formal resource boundary

Six files, totaling **81,514 bytes**. SHA-256 values: `SKILL.md` `f190690ec1eae469ccf3e97d112776a3b34dddc7b59d8c0ccb3e508a837ad144`; `examples/synthetic.md` `930ee96e456631d69061e8722c589779596595c80a8e328b1a7c34743832a537`; the other four files retain the v2.0 hashes. Resource ZIP SHA-256: `a0201e010b789aa7078b67af689946f21e7f285614b2454856ac422e56ffd319`.

## v4.0 formal resource boundary

Six files, totaling **83,577 bytes**. `SKILL.md` SHA-256: `c86d33028449f2a38ae6307d4902e720e2bf9cd6e062c8867181f5cad8a3cd8b`; `examples/synthetic.md`: `0cd58e779345f5949e692583f4b64835764b279d7297dff9483938602fc4f8cf`; other four files retain v3.0 hashes. Resource ZIP SHA-256: `8a65e0d3a50819c44bc1efefa174d58eb4ec5b32e6a8895ac4a2b3027e7b01bc`.

## CLI dry-run

Pinned Playground CLI: `0.1.59`; its package SHA-256 was checked against the official installer before local use.

### v4.0

- Conversation-record trace validation: **8/8 events usable**.
- ARM dry-run ZIP: 185,785 bytes; SHA-256 `78f3847b987319b3262fafe3674e2c9b33ece88fdc72698423d941a03c5dee6b`.
- ZIP audit: 25 members, valid CRC, no path traversal or credential-pattern matches; output copies matched the frozen candidate.

### v3.0

- Conversation-record trace validation: **8/8 events usable**.
- ARM dry-run ZIP: 181,859 bytes; SHA-256 `f4e1233849c6d0dca0f4854c3dd5316d8a66c9f6ee71c98cf606f3cc0655b7af`.
- ZIP audit: 25 members, valid CRC, no path traversal or credential-pattern matches; 12 output copies matched the frozen candidate.

### v2.0

- Conversation-record trace validation: **13/13 events usable**.
- ARM dry-run ZIP: 180,977 bytes; SHA-256 `3d29c51c7d65d343fe3aceaa766ce0e96bb05b360ba40b4e5348a6906f46fec7`.
- ZIP audit: 25 members, valid CRC, no path traversal or credential-pattern matches; all six files matched the frozen candidate in both `outputs/` and `results/`.

### v1.0 rollback record

- Resource ZIP SHA-256: `c1a9cf616263d998684574e286678cd50f82d68f32da1384fff548970cbf3952`.
- ARM ZIP SHA-256: `5cc629beb12c421eb14347e196f7a4aa2f03cfe17c951b04767ae646b3bd51a3`.
- Public source commit: `4663195820da6a42294a611facbdc29a30c80fd1`.
- Trace validation: 11/11 events usable; ARM output-copy and archive checks passed.

Both traces are redacted visible-context exports, not native complete host logs; tool entries summarize observed outputs. Dry-run itself creates no attempt.

## Interpretation limits

The auditor proves only the mechanical properties it implements. It does not replace semantic review, establish prose quality, or guarantee official evaluation performance. Synthetic fixtures demonstrate controlled behavior, not hidden-case results. Only terminal platform records establish official scores.
