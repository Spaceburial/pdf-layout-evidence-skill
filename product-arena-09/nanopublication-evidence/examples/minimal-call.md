# Minimal synthetic call

This example is entirely synthetic and is not a formal challenge result. The input is `synthetic_source.txt`; `synthetic_case.json` demonstrates an `output_contract`; `synthetic_result.json` is the complete, machine-readable output with 20 assertions.

From any working directory, set `SKILL_DIR` to the loaded Skill directory. The example task is: “Split the synthetic Methods, Results and Discussion into atomic assertions, preserve conditions and origin, and bind minimum sufficient verbatim evidence.” Prepare the source, then audit the completed example:

```bash
python3 "$SKILL_DIR/scripts/nanopub_prepare.py" \
  --source S001="$SKILL_DIR/examples/synthetic_source.txt" \
  --output-dir /app/work/nanopub

python3 "$SKILL_DIR/scripts/nanopub_audit.py" validate \
  --result "$SKILL_DIR/examples/synthetic_result.json" \
  --case "$SKILL_DIR/examples/synthetic_case.json" \
  --source S001=/app/work/nanopub/S001.txt \
  --report /app/output/validation.json
```

A normal result summary has this form:

```json
{
  "valid": true,
  "errors": 0,
  "warnings": 0,
  "evidence_rechecked": 21,
  "report": "/app/output/validation.json"
}
```

The following is a shortened display of one record only; use `synthetic_result.json`, not this excerpt, for a complete valid example:

```json
{
  "assertion_id": "A009",
  "identifier": "local:synthetic-fixture-001#A009",
  "statement": "After 500 h under illumination L1, PX-7 retained 90% of its initial efficiency.",
  "subject": "PX-7",
  "predicate": "has_value",
  "object": {"label": "initial efficiency retained", "value": 90, "unit": "%"},
  "polarity": "positive",
  "modality": "asserted",
  "claim_type": "own_result",
  "scope": "Synthetic PX-7 device",
  "conditions": ["500 h", "illumination L1"],
  "evidence": [{
    "evidence_id": "E009",
    "source_id": "S001",
    "quote": "After 500 h under illumination L1, PX-7 retained 90% of its initial efficiency, whereas CT-0 retained 72%.",
    "location": {"page": 1, "section": "Results", "paragraph": 2},
    "support": "direct",
    "extraction_method": "text",
    "verification": "exact"
  }],
  "confidence": {"level": "high", "basis": "The retention value, time point, and illumination are directly bound to PX-7."},
  "uncertainty": []
}
```

The validator's zero-error result establishes structural and quotation consistency for this fixture only. It does not establish scientific accuracy on unseen papers or a platform score.
