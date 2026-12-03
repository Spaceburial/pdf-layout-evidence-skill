# Grounded Introduction Writing

Reusable Agent Skill for **product-arena-04-4b82ad21｜写作08：引言与相关工作写作**.

The submission is a workflow and an offline mechanical auditor, not prepared paper answers. It reads the supplied manuscript and literature, extracts target-first evidence, synthesizes bounded related-work routes and gaps, aligns contributions with target evidence, and preserves honest partial or failed states when sources are insufficient.

Final retained version: **v2.0**, official score **63/100**, attempt `138475`, scored source commit `2d4655c796e0c97cde88f80fb4e173cce29a9c63`. The earlier v1.0 scored 62/100. A coverage-focused v3.0 candidate is prepared for the remaining effective scoring opportunity; it has no official score yet. See `VALIDATION.md` for the evidence boundary.

## Contents

- `grounded-introduction-writing/SKILL.md`: runtime contract and end-to-end workflow.
- `grounded-introduction-writing/scripts/audit.py`: Python-standard-library auditor.
- `grounded-introduction-writing/references/evidence-and-review.md`: evidence schema, review rules, and fair-baseline protocol.
- `grounded-introduction-writing/examples/synthetic.md`: explicitly fictitious end-to-end example.
- `tests/test_audit.py`: synthetic positive and adversarial tests.
- `build_submission.py`: allowlist builder for the formal resource directory and ZIP.
- `VALIDATION.md`: validation scope and reproducibility record.

## Reproduce local checks

```powershell
python -m unittest discover -s tests -v
python build_submission.py --candidate v2.0
```

Use a new candidate name rather than overwriting an existing frozen build. The formal resource directory contains only six allowlisted files. Tests, build records, credentials, local traces, and ARM dry-run bundles are excluded.

## License

The Skill source is distributed under the MIT License in `grounded-introduction-writing/LICENSE.md`.
