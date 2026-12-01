# Minimal synthetic example (fictitious; not a benchmark result)

This example demonstrates input, invocation, and output shape. All papers, names, values, and findings below are invented for a mechanics test and must not be cited as real research.

## Input

`case.json`:

```json
{
  "case_id": "demo-synthetic",
  "output_contract": {
    "manuscript_path": "string",
    "references": "array"
  }
}
```

`task.md`:

> Using only the target and two supplied excerpts below, write a short English Introduction and Related Work with author–year citations. Do not claim global novelty or add experiments.

Target `T0` (`target.md`):

> **RuleRoute: A Synthetic Constraint-Routing System.** A. Prototype and B. Fixture, 2026, Synthetic Workshop.
>
> **Section 2.** RuleRoute selects between two supplied operators.
>
> **Section 3.** CheckGate rejects outputs that violate constraint C. Figure 1 shows RuleRoute followed by CheckGate.
>
> **Table 1.** On ToySet, the supplied comparator scores 0.60 and the target system scores 0.70.
>
> **Limitations.** The evaluation uses only ToySet.

Source `S01` (`source-1.md`, abstract only):

> A. Example and C. Model. **Synthetic Lexical Routing.** Synthetic Letters, 2024.
>
> Abstract: Lexical routing is inexpensive, but the supplied system does not enforce constraint C.

Source `S02` (`source-2.md`, supplied full-text excerpt):

> B. Sample and D. Check. **Synthetic Constraint Checking.** Synthetic Proceedings, 2025.
>
> Section 2: The checker enforces constraint C, but its operator route remains fixed.

## Invocation

For a local Skill installation, use its actual path rather than assuming the challenge path:

> Load `grounded-introduction-writing`. Read the synthetic input above and produce `manuscript.md`, `evidence.json`, and `result.json`. Preserve `case_id` and the two contract fields. Then run `scripts/audit.py` with explicit input/output paths and `--require-full`.

## Illustrative output

`manuscript.md`:

```markdown
## Introduction

Constraint-sensitive operator selection requires both route selection and verification against task constraints (Example and Model, 2024; Sample and Check, 2025). Example and Model (2024) report inexpensive lexical routing without enforcement of constraint C, whereas Sample and Check (2025) describe constraint checking with a fixed operator route. Within these two supplied studies, adaptive routing and constraint checking are treated separately (Example and Model, 2024; Sample and Check, 2025). The synthetic target addresses this bounded gap by combining RuleRoute with CheckGate (Figure 1). Its method contributions are the RuleRoute operator-selection component (Section 2) and the subsequent CheckGate rejection step (Section 3). On ToySet, Table 1 reports a score of 0.70 for the target system compared with 0.60 for the supplied comparator; this empirical result is limited to ToySet.

## Related Work

The supplied routing work emphasizes inexpensive lexical selection, but does not enforce constraint C (Example and Model, 2024). In contrast, the constraint-checking route enforces C while retaining a fixed route (Sample and Check, 2025). The routes therefore differ in whether adaptivity or constraint enforcement is prioritized. The target combines both components; this positioning concerns the two supplied studies and is not a claim of global novelty.

## References

Example, A., and Model, C. (2024). Synthetic Lexical Routing. Synthetic Letters.

Sample, B., and Check, D. (2025). Synthetic Constraint Checking. Synthetic Proceedings.
```

The corresponding `evidence.json` should contain:

- `T0` facts for Section 2, Section 3/Figure 1, Table 1, and the ToySet limitation;
- `S01` as `abstract_only`, with the abstract quote and metadata provenance;
- `S02` as `partial_text`, with the Section 2 quote and metadata provenance;
- separate claims for routing cost, missing C enforcement, fixed-route checking, the bounded gap, each method contribution, and the numerical result, with literal author–year `citation_markers` attached to each external claim;
- one countercheck naming both supplied works and explaining why neither covers the combined setting;
- contribution links only to actual target facts.

An illustrative successful `result.json` has this shape (paths are relative here only to keep the example compact):

```json
{
  "case_id": "demo-synthetic",
  "manuscript_path": "manuscript.md",
  "references": [
    "Example and Model (2024), Synthetic Lexical Routing, Synthetic Letters",
    "Sample and Check (2025), Synthetic Constraint Checking, Synthetic Proceedings"
  ],
  "status": "success",
  "artifacts": [
    {"path": "manuscript.md", "role": "manuscript"},
    {"path": "evidence.json", "role": "evidence_map"}
  ],
  "sources": [
    {"source_id": "T0", "path": "target.md", "availability": "full_text"},
    {"source_id": "S01", "path": "source-1.md", "availability": "abstract_only"},
    {"source_id": "S02", "path": "source-2.md", "availability": "partial_text"}
  ],
  "uncertainties": [
    {
      "issue": "The synthetic venue citation format is unspecified; neutral author-year formatting is used.",
      "affected_ids": [],
      "severity": "nonblocking",
      "resolution": "Apply a real venue style if one is later supplied."
    }
  ],
  "change_records": [
    {
      "target": "Introduction and Related Work",
      "action": "created",
      "reason": "Requested synthetic writing task",
      "evidence_ids": ["E-T0-01", "E-S01-01", "E-S02-01"]
    }
  ],
  "audit": {"path": "audit.json"}
}
```

This output is valid only for the fictitious fixture. It does not demonstrate performance on a real paper, metadata verification against an external registry, or improvement over a baseline Agent.
