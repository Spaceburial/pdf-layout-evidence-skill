# Minimal synthetic example (fictitious; not a benchmark result)

This example demonstrates input, invocation, and output shape only when a strict `evidence.json` is required or the optional auditor is deliberately selected. Ordinary tasks should complete the manuscript and lightweight source mappings first rather than building this graph up front. All papers, names, values, and findings below are invented for a mechanics test and must not be cited as real research.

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

RuleRoute examines operator selection together with constraint verification. The target design couples a component that selects between two supplied operators (Section 2) with CheckGate's rejection of outputs violating constraint C (Section 3; Figure 1). On ToySet, Table 1 reports a score of 0.70 for the target system compared with 0.60 for the supplied comparator. This empirical result is limited to ToySet because the evaluation uses no other dataset.

## Related Work

Example and Model (2024) describe inexpensive lexical routing without enforcement of constraint C. Sample and Check (2025) instead describe a checker that enforces C while its operator route remains fixed. Within these supplied excerpts, route selection and C enforcement are described in separate systems (Example and Model, 2024; Sample and Check, 2025); this bounded comparison positions the target's combined RuleRoute–CheckGate design without claiming global novelty.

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
    {
      "source_id": "T0",
      "path": "target.md",
      "availability": "full_text",
      "locator": "Section 2, Section 3, Figure 1, and Table 1",
      "quote": "RuleRoute selects between two supplied operators.",
      "output": {
        "path": "manuscript.md",
        "locator": "Introduction, paragraph 1",
        "quote": "selects between two supplied operators (Section 2)"
      }
    },
    {
      "source_id": "S01",
      "path": "source-1.md",
      "availability": "abstract_only",
      "locator": "Abstract",
      "quote": "Lexical routing is inexpensive, but the supplied system does not enforce constraint C.",
      "output": {
        "path": "manuscript.md",
        "locator": "Related Work, sentence 1",
        "quote": "inexpensive lexical routing without enforcement of constraint C"
      }
    },
    {
      "source_id": "S02",
      "path": "source-2.md",
      "availability": "partial_text",
      "locator": "Section 2",
      "quote": "The checker enforces constraint C, but its operator route remains fixed.",
      "output": {
        "path": "manuscript.md",
        "locator": "Related Work, sentence 2",
        "quote": "a checker that enforces C while its operator route remains fixed"
      }
    }
  ],
  "mappings": [
    {
      "claim_id": "P02-C1",
      "source_ids": ["S01"],
      "citation_markers": {"S01": "Example and Model (2024)"},
      "output": {
        "path": "manuscript.md",
        "locator": "Related Work, sentence 1",
        "quote": "Example and Model (2024) describe inexpensive lexical routing without enforcement of constraint C."
      }
    },
    {
      "claim_id": "P02-C2",
      "source_ids": ["S02"],
      "citation_markers": {"S02": "Sample and Check (2025)"},
      "output": {
        "path": "manuscript.md",
        "locator": "Related Work, sentence 2",
        "quote": "Sample and Check (2025) instead describe a checker that enforces C while its operator route remains fixed."
      }
    },
    {
      "claim_id": "P02-C3",
      "source_ids": ["S01", "S02"],
      "citation_markers": {
        "S01": "Example and Model, 2024",
        "S02": "Sample and Check, 2025"
      },
      "output": {
        "path": "manuscript.md",
        "locator": "Related Work, sentence 3",
        "quote": "Within these supplied excerpts, route selection and C enforcement are described in separate systems (Example and Model, 2024; Sample and Check, 2025)"
      }
    }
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
  "coverage": {
    "sections_total": 2,
    "sections_completed": 2,
    "sources_total": 3,
    "sources_used": 3,
    "sources_excluded": 0,
    "sources_unreadable": 0,
    "external_claims_total": 3,
    "mapped_external_claims_total": 3,
    "unresolved_external_claim_ids": [],
    "unclosed_contribution_ids": [],
    "unresolved_citation_keys": [],
    "uncited_reference_entries": []
  },
  "verification": {
    "semantic_review": "completed",
    "evidence_mapping_review": "completed",
    "citation_crosscheck": "completed",
    "contract_review": "completed",
    "artifact_reread": "completed",
    "script_audit": "passed",
    "limitations": ["The synthetic venue citation style was not specified."]
  },
  "audit": {"path": "audit.json"}
}
```

This output is valid only for the fictitious fixture. It does not demonstrate performance on a real paper, metadata verification against an external registry, or improvement over a baseline Agent.
