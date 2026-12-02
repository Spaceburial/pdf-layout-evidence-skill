# Assertion and evidence rules

## Atomicity

Split a sentence whenever two parts can independently be true or false. “A increased B and reduced C” yields two assertions. Distinct groups, time points, outcomes, or numerical values also remain separate when swapping them would change meaning. Do not split a necessary condition away from its proposition: dose, population, comparator, time, units, negation, and uncertainty stay attached to the assertion they qualify.

A self-contained `statement` resolves pronouns and elliptical references from the immediate context without expanding beyond the source. Use the authors' actual entity names; do not invent ontology IDs or expand an ambiguous abbreviation.

## Candidate coverage and decomposition

Create a work-only candidate row for every in-scope key conclusion, with source locator, raw proposition, claim origin, qualifiers, and final disposition. For every coordinated clause, group, outcome, time point, or numerical observation, apply the counterfactual test: “Can this component be false while another remains true?” If yes, split it and copy all truth-changing qualifiers into each child.

Before finishing, reconcile every requested item and candidate to an assertion ID, a documented merge target, or an explicit exclusion/unresolved uncertainty. A separate comparison is useful only when it adds a distinct source-supported relation; do not duplicate component values as a paraphrased comparison. No assertion-count target is permitted.

## Relation direction and strength

Choose the weakest relation that faithfully represents the source. `associated_with` or `positively_associated_with` is not `causes`; `outperforms` requires a stated comparison and its conditions; `has_value` keeps a quantitative observation distinct from a comparative interpretation. Preserve relation direction and comparator roles.

“No statistically significant difference was detected” is not “the two interventions are equivalent” or “there is no effect.” Keep the statistical scope and reported uncertainty. “May,” “suggests,” and “we hypothesize” remain `suggested` or `hypothesized`, even when the surrounding paragraph is assertive.

## Origin and ownership

Mark a result as `own_result` only when the current paper reports it as its own finding. A claim introduced by a citation is `cited_prior_work`; a narrative review's statement is not silently promoted to an inspected original experiment. For cited work, include the attribution/citation wording needed to establish origin. The evidence `source_id` identifies the inspected citing document unless the original was actually inspected and separately registered; never register an uninspected reference as an inspected source. Interpretations, future work, methods, and definitions use their corresponding `claim_type`. If ownership cannot be resolved from the available text, retain the statement with an explicit uncertainty rather than guessing. If supplied metadata and the document disagree, preserve the actual document identity and record the discrepancy.

## Minimum sufficient evidence

Start with the shortest verbatim span that directly supports the proposition. Add a noncontiguous span only when it supplies an essential definition, group label, condition, table value, or footnote. Every added span must do identifiable work. Avoid both failure modes:

- **Too narrow:** the quote contains a value but omits its subject, group, time point, or condition.
- **Too broad:** a whole abstract or paragraph is supplied although one or two spans suffice.

Use a work-only slot-to-evidence map for subject, relation direction/strength, object/value/unit, polarity, modality, population/group/comparator, time/dose/conditions, and claim origin. Every used slot maps to an evidence ID or an explicit inference/uncertainty. Every span performs named work; delete it if removing it loses no necessary support. Include an antecedent span when pronoun resolution requires it.

For figures and tables, record the caption plus the relevant row/column/cell or visual feature. Verify row/column headers, units, and applicable footnotes. A caption alone does not prove a numerical trend visible only in the plotted data. Recheck group↔value and intervention↔comparator assignments. Preserve `%` versus percentage points, relative versus absolute change, mean versus median, uncertainty intervals/error measures, sample size, time, and units when they affect interpretation. When visual or OCR reading is uncertain, mark the verification accordingly and lower the case status if the point is material.

## De-duplication and conflicts

Merge only records with the same normalized subject, predicate, object, polarity, modality, scope, conditions, and claim origin. Preserve provenance from each source when truly identical assertions are combined. Keep assertions separate when populations, doses, time points, versions, or experimental conditions differ. Do not delete a contradictory statement; bind it as `contradicting` evidence or as a separate assertion with its own evidence and explain whether qualifiers reconcile the disagreement.

## Confidence and abstention

Confidence describes support for the extracted record, not probability that a scientific effect is universally true. A high-confidence extraction can faithfully record a weak or speculative source claim. The `basis` must cite concrete factors such as exact direct evidence, coherent location, indirect inference, OCR uncertainty, or unresolved conflict. An indirect-only assertion must disclose the inference in `confidence.basis`, contain a nonempty `uncertainty`, and not use `confidence.level: "high"`.

Do not produce a supported assertion when the requested material is missing or no adequate span exists. Keep the unsupported key candidate out of `assertions`; record its raw proposition, inspected scope, and missing support in root `uncertainties`. Report `unanswerable` with the inspected scope, or `partial` with the completed subset and the exact remaining gap. “Not reported” applies only to the actually inspected, readable scope; it does not describe an inaccessible PDF or failed parser.

## Efficiency and fair reuse

Read and extract only the requested scope, batch related judgments, and save partial output before optional refinement. Do not spend model requests on signing, network publishing, or speculative metadata lookup during the fixed case run. For local comparisons, use identical source versions, task scopes, tools, budgets, and scoring rules for baseline and Skill-assisted runs; quotation validity and semantic correctness remain separate metrics.

## Method sources and boundaries

The design borrows general principles, not code or case answers, from these public materials:

- Nanopublication Guidelines: assertion, provenance, and publication-information separation; immutable content identifiers. This Skill emits local JSON and does not claim full RDF, signature, or Trusty URI conformance. <https://nanopub.net/docs/guidelines>
- Knowledge Pixels `nanopub-skill`: explicit Skill loading and validation workflow. Its Java/signing/publishing stack is intentionally not a dependency here. <https://github.com/knowledgepixels/nanopub-skill>
- OpenClaims (Apache-2.0): verbatim spans, explicit polarity/provenance, unresolved entities, and preservation of contradictions. No repository code is copied. <https://github.com/Luvia-AB/openclaims>
- EvidenceTrace-RAG (NC-PARL 1.0): offset-exact provenance, numeric-in-context checks, abstention, and the distinction between quote identity and semantic support. No repository code or restricted material is copied. <https://github.com/callmesobhan/evidencetrace-rag>
- knowledgeProvenance: source-lineage motivation for multi-source assertions. Its LightRDF serialization pipeline is not required for this extraction task. <https://github.com/mntlra/knowledgeProvenance>
