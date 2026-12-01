#!/usr/bin/env python3
"""Offline mechanical audit for grounded Introduction/Related Work outputs.

Exit 0: audit completed without errors (warnings may remain).
Exit 1: audit completed and found mechanical errors.
Exit 2: invalid arguments or unreadable/malformed required JSON input.

This tool does not assess semantic entailment, scientific quality, or scores.
"""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlparse


AVAILABILITY = {"full_text", "partial_text", "abstract_only", "metadata_only", "unreadable"}
SUPPORT = {"supported", "partial", "contradicted", "unverified", "author_inference"}
MATCH = {"exact", "normalized", "unverified"}
GAP_BASIS = {"reported", "cross_source_inference", "insufficiently_established"}
STATUSES = {"success", "partial", "failed"}
PLACEHOLDER = re.compile(
    r"\b(?:TODO|TBD|FIXME|XXX)\b|\[CITE(?::|\])|CITATION NEEDED|待补|待填写|占位符",
    re.IGNORECASE,
)
DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class InputFailure(Exception):
    pass


def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def load_json(path):
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InputFailure("Cannot read JSON {}: {}".format(path, exc))
    if not isinstance(value, dict):
        raise InputFailure("JSON root must be an object: {}".format(path))
    return value


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_path(raw, bases):
    if raw is None or not isinstance(raw, str) or not raw.strip():
        return None
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path
    candidates = [base / path for base in bases] + [Path.cwd() / path]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return candidates[0].resolve()


def unique_index(items, key, label, audit):
    index = {}
    if not isinstance(items, list):
        audit.error("type", "{} must be an array".format(label), label)
        return index
    for position, item in enumerate(items):
        location = "{}[{}]".format(label, position)
        if not isinstance(item, dict):
            audit.error("type", "{} must be an object".format(location), location)
            continue
        identifier = item.get(key)
        if not isinstance(identifier, str) or not identifier.strip():
            audit.error("missing_id", "{} requires a nonempty {}".format(location, key), location)
            continue
        if identifier in index:
            audit.error("duplicate_id", "Duplicate {} {}".format(key, identifier), location)
        else:
            index[identifier] = item
    return index


def nonempty(value):
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def contract_spec(contract):
    """Return common top-level output-contract fields and optional JSON types."""
    fields = {}
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                fields[item] = None
            elif isinstance(item, dict):
                name = item.get("name", item.get("field", item.get("key")))
                if isinstance(name, str):
                    fields[name] = item
        return fields
    if not isinstance(contract, dict):
        return fields
    if isinstance(contract.get("properties"), dict):
        for name, spec in contract["properties"].items():
            fields[name] = spec
        return fields
    if "fields" in contract:
        return contract_spec(contract["fields"])
    for name, spec in contract.items():
        if name != "$schema":
            fields[name] = spec
    return fields


def expected_type(spec):
    if isinstance(spec, str):
        return spec.lower()
    if isinstance(spec, dict):
        value = spec.get("type")
        if isinstance(value, str):
            return value.lower()
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return [item.lower() for item in value]
    return None


def type_matches(value, name):
    if name is None:
        return True
    if isinstance(name, list):
        return bool(name) and any(type_matches(value, item) for item in name)
    if not isinstance(name, str):
        return False
    aliases = {
        "str": "string", "text": "string", "markdown": "string",
        "list": "array", "dict": "object", "bool": "boolean",
    }
    name = aliases.get(name, name)
    checks = {
        "string": lambda: isinstance(value, str),
        "array": lambda: isinstance(value, list),
        "object": lambda: isinstance(value, dict),
        "boolean": lambda: isinstance(value, bool),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "null": lambda: value is None,
    }
    return checks[name]() if name in checks else False


class Audit:
    def __init__(self, case_path, result_path, evidence_path, manuscript_path, report_path):
        self.case_path = case_path
        self.result_path = result_path
        self.evidence_path = evidence_path
        self.manuscript_path = manuscript_path
        self.report_path = report_path
        self.errors = []
        self.warnings = []
        self.checks = 0

    def error(self, code, message, location=None):
        self.errors.append({"code": code, "message": message, "location": location})

    def warn(self, code, message, location=None):
        self.warnings.append({"code": code, "message": message, "location": location})

    def require(self, condition, code, message, location=None):
        self.checks += 1
        if not condition:
            self.error(code, message, location)

    def run(self, case, result, evidence, require_full):
        status = result.get("status")
        self.require(isinstance(status, str) and status in STATUSES, "status", "result.status must be success, partial, or failed", "result.status")
        if not isinstance(status, str) or status not in STATUSES:
            status = None

        case_id = case.get("case_id")
        self.require(nonempty(case_id), "case_id", "case.json requires case_id", "case.case_id")
        self.require(result.get("case_id") == case_id, "case_id", "result case_id differs from case.json", "result.case_id")
        self.require(evidence.get("case_id") == case_id, "case_id", "evidence case_id differs from case.json", "evidence.case_id")

        fields = contract_spec(case.get("output_contract", {}))
        for name, spec in fields.items():
            location = "result.{}".format(name)
            if name not in result:
                self.error("contract_field", "Missing original output_contract field", location)
                continue
            self.checks += 1
            if not type_matches(result[name], expected_type(spec)):
                self.error("contract_type", "Field does not match declared type {}".format(expected_type(spec)), location)

        for name, kind in (("artifacts", list), ("sources", list), ("uncertainties", list), ("change_records", list)):
            self.require(isinstance(result.get(name), kind), "result_field", "result.{} is required and must be an array".format(name), "result." + name)
        self.audit_result_links(result, status, fields)

        manuscript_text = ""
        if self.manuscript_path.exists():
            try:
                manuscript_text = self.manuscript_path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                self.error("manuscript_read", "Cannot read manuscript: {}".format(exc), str(self.manuscript_path))
        elif status != "failed":
            self.error("manuscript_missing", "Editable manuscript does not exist", str(self.manuscript_path))

        if status in {"success", "partial"}:
            self.require(bool(manuscript_text.strip()), "manuscript_empty", "A nonfailed result requires a nonempty manuscript", str(self.manuscript_path))
        if manuscript_text and PLACEHOLDER.search(manuscript_text):
            message = "Clean manuscript contains an unresolved placeholder"
            if status == "success":
                self.error("placeholder", message, str(self.manuscript_path))
            else:
                self.warn("placeholder", message, str(self.manuscript_path))

        self.audit_artifacts(result.get("artifacts"), status)
        sources = unique_index(evidence.get("sources"), "source_id", "sources", self)
        self.audit_result_sources(result.get("sources"), sources)
        self.audit_source_files(sources)

        evidence_items = unique_index(evidence.get("evidence"), "evidence_id", "evidence", self)
        facts = unique_index(evidence.get("target_facts"), "fact_id", "target_facts", self)
        claims = unique_index(evidence.get("claims"), "claim_id", "claims", self)
        routes = unique_index(evidence.get("routes"), "route_id", "routes", self)
        gaps = unique_index(evidence.get("gaps"), "gap_id", "gaps", self)
        contributions = unique_index(evidence.get("contributions"), "contribution_id", "contributions", self)

        self.audit_evidence(evidence_items, sources)
        self.audit_facts(facts, evidence_items)
        self.audit_claims(claims, sources, evidence_items, manuscript_text, status)
        self.audit_metadata(sources, claims)
        self.audit_routes(routes, sources, claims)
        self.audit_gaps(gaps, claims, evidence_items, sources, facts, status)
        self.audit_contributions(contributions, claims, facts)
        valid_ids = set(sources) | set(evidence_items) | set(facts) | set(claims) | set(routes) | set(gaps) | set(contributions)
        self.audit_uncertainties(result.get("uncertainties"), status, claims, gaps, valid_ids)
        self.audit_changes(result.get("change_records"), evidence_items, status)

        if require_full and status != "failed":
            def coverage_require(condition, message, location):
                self.checks += 1
                if not condition:
                    if status == "success":
                        self.error("coverage", message, location)
                    else:
                        self.warn("coverage", message + "; partial result must disclose it", location)

            roles = {claim.get("role") for claim in claims.values() if isinstance(claim.get("role"), str)}
            for label, accepted in (
                ("background", {"background"}),
                ("route-level comparison", {"route", "comparison"}),
                ("research gap", {"gap"}),
                ("contribution", {"contribution"}),
            ):
                coverage_require(bool(roles & accepted), "Full writing task lacks {} claims".format(label), "claims")
            coverage_require(bool(routes), "Full writing task requires at least one route", "routes")
            coverage_require(bool(gaps), "Full writing task requires at least one gap", "gaps")
            coverage_require(bool(contributions), "Full writing task requires at least one contribution", "contributions")

    def bases(self):
        return [self.evidence_path.parent, self.case_path.parent, self.result_path.parent]

    def audit_result_links(self, result, status, fields):
        audit_value = result.get("audit")
        if not isinstance(audit_value, dict) or not nonempty(audit_value.get("path")):
            self.error("audit_link", "result.audit.path must reference the actual report", "result.audit")
        else:
            linked = resolve_path(audit_value.get("path"), [self.result_path.parent])
            if linked != self.report_path.resolve():
                self.error("audit_link", "result.audit.path differs from --report", "result.audit.path")
        if status == "failed":
            return
        artifacts = result.get("artifacts", [])
        artifact_paths = set()
        if isinstance(artifacts, list):
            for artifact in artifacts:
                if isinstance(artifact, dict):
                    path = resolve_path(artifact.get("path"), [self.result_path.parent])
                    if path is not None:
                        artifact_paths.add(path)
        for name in fields:
            raw = result.get(name)
            is_path_field = name.lower().endswith(("_path", "_file")) or name.lower() == "path"
            if is_path_field and nonempty(raw):
                if not isinstance(raw, str):
                    continue
                linked = resolve_path(raw, [self.result_path.parent])
                if not linked.exists():
                    self.error("contract_artifact", "Contract path does not exist: {}".format(linked), "result." + name)
                if linked not in artifact_paths:
                    self.error("contract_artifact", "Contract path is not listed in artifacts: {}".format(name), "result." + name)
        for name in ("manuscript_path", "manuscript_file", "draft_path"):
            raw = result.get(name)
            if not nonempty(raw) or not isinstance(raw, str):
                continue
            linked = resolve_path(raw, [self.result_path.parent])
            if linked != self.manuscript_path.resolve():
                self.error("manuscript_link", "{} differs from --manuscript".format(name), "result." + name)

    def audit_artifacts(self, artifacts, status):
        if not isinstance(artifacts, list):
            return
        manuscript_linked = False
        for position, artifact in enumerate(artifacts):
            location = "result.artifacts[{}]".format(position)
            if not isinstance(artifact, dict):
                self.error("type", "Artifact must be an object", location)
                continue
            raw = artifact.get("path")
            path = resolve_path(raw, [self.result_path.parent])
            if path is None:
                self.error("artifact_path", "Artifact requires a path", location)
                continue
            if not path.exists():
                self.error("artifact_missing", "Referenced artifact does not exist: {}".format(path), location)
            role = artifact.get("role")
            if isinstance(role, str) and role in {"manuscript", "revision", "citation-result", "citation_result", "structured-writing", "writing-result"} and path == self.manuscript_path.resolve():
                manuscript_linked = True
        if status in {"success", "partial"}:
            self.require(manuscript_linked, "artifact_link", "artifacts must link the audited main text with a manuscript/revision/citation-result/writing-result role", "result.artifacts")

    def audit_result_sources(self, result_sources, sources):
        if not isinstance(result_sources, list):
            return
        seen = set()
        for position, item in enumerate(result_sources):
            location = "result.sources[{}]".format(position)
            if not isinstance(item, dict):
                self.error("type", "Result source must be an object", location)
                continue
            source_id = item.get("source_id")
            if not isinstance(source_id, str) or not source_id.strip():
                self.error("source_reference", "Result source requires a string source_id", location)
                continue
            if source_id in seen:
                self.error("duplicate_id", "Duplicate result source {}".format(source_id), location)
            seen.add(source_id)
            if source_id not in sources:
                self.error("source_reference", "Result source is absent from evidence registry: {}".format(source_id), location)
                continue
            if not nonempty(item.get("path")) and not nonempty(item.get("url")):
                self.error("source_path", "Result source requires a real path or URL", location)
            registry = sources[source_id]
            if item.get("availability") != registry.get("availability"):
                self.error("source_mismatch", "Availability differs from evidence registry", location)
            result_path = resolve_path(item.get("path"), [self.result_path.parent])
            registry_path = self.source_path(registry)
            if (registry_path is None) != (result_path is None) or (result_path is not None and result_path != registry_path):
                self.error("source_mismatch", "Result source path presence or target differs from evidence registry", location)
            if result_path is not None and not result_path.exists():
                self.error("source_missing", "Result source path does not exist: {}".format(result_path), location)
            result_url = item.get("url")
            registry_url = registry.get("url")
            if (nonempty(result_url) or nonempty(registry_url)) and result_url != registry_url:
                self.error("source_mismatch", "Result source URL differs from evidence registry", location)
            for url in (result_url, registry_url):
                if nonempty(url):
                    if not isinstance(url, str) or urlparse(url).scheme not in {"http", "https"} or not urlparse(url).netloc:
                        self.error("source_url", "Source URL must be an absolute HTTP(S) URL", location)
        for source_id in sources:
            if source_id not in seen:
                self.error("source_coverage", "result.sources omits {}".format(source_id), "result.sources")

    def source_path(self, source):
        return resolve_path(source.get("path"), self.bases())

    def audit_source_files(self, sources):
        for source_id, source in sources.items():
            location = "sources.{}".format(source_id)
            availability = source.get("availability")
            self.require(isinstance(availability, str) and availability in AVAILABILITY, "availability", "Invalid availability tier", location)
            path = self.source_path(source)
            if path is None:
                if not nonempty(source.get("url")):
                    self.error("source_path", "Source requires a path or URL", location)
                continue
            if not path.exists():
                self.error("source_missing", "Source path does not exist: {}".format(path), location)
                continue
            supplied_hash = source.get("sha256")
            if supplied_hash is not None:
                if not isinstance(supplied_hash, str) or not SHA256.fullmatch(supplied_hash):
                    self.error("sha256", "sha256 must be 64 lowercase hexadecimal characters", location)
                elif path.is_file():
                    self.checks += 1
                    try:
                        if file_hash(path) != supplied_hash:
                            self.error("sha256", "Source SHA-256 does not match", location)
                    except OSError as exc:
                        self.error("source_read", "Cannot hash source: {}".format(exc), location)

    def audit_evidence(self, evidence_items, sources):
        for evidence_id, item in evidence_items.items():
            location = "evidence.{}".format(evidence_id)
            source_id = item.get("source_id")
            if not isinstance(source_id, str) or source_id not in sources:
                self.error("source_reference", "Evidence requires a valid string source_id", location)
                continue
            source = sources[source_id]
            self.require(nonempty(item.get("locator")), "locator", "Evidence requires a locator", location)
            quote = item.get("quote")
            self.require(isinstance(quote, str) and bool(quote.strip()), "quote", "Evidence requires a verbatim quote", location)
            match = item.get("match", "unverified")
            self.require(isinstance(match, str) and match in MATCH, "match", "Invalid evidence match value", location)
            if not isinstance(quote, str) or not quote.strip():
                continue
            availability = source.get("availability")
            if isinstance(availability, str) and availability in {"metadata_only", "unreadable"} and match != "unverified":
                self.error("availability", "Unavailable/metadata-only source cannot have verified text evidence", location)
            text_path = resolve_path(source.get("text_path"), self.bases() + ([self.source_path(source).parent] if self.source_path(source) else []))
            if text_path is None or not text_path.exists():
                self.warn("quote_unverified", "No readable text layer; quote requires source inspection", location)
                continue
            try:
                text = text_path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                self.warn("quote_unverified", "Cannot read text layer: {}".format(exc), location)
                continue
            exact = quote in text
            normalized = normalize(quote) in normalize(text)
            self.checks += 1
            if match == "exact" and not exact:
                self.error("quote_mismatch", "Declared exact quote is not verbatim in text_path (normalized match={})".format(normalized), location)
            elif match == "normalized" and not normalized:
                self.error("quote_mismatch", "Declared normalized quote is absent after NFC/whitespace normalization", location)
            elif match == "unverified":
                self.warn("quote_unverified", "Quote is marked unverified despite a readable text layer", location)

    def audit_facts(self, facts, evidence_items):
        for fact_id, fact in facts.items():
            location = "target_facts.{}".format(fact_id)
            self.require(nonempty(fact.get("statement")), "fact", "Target fact requires a statement", location)
            ids = fact.get("evidence_ids")
            self.require(string_list(ids) and bool(ids), "fact_evidence", "Target fact requires evidence_ids", location)
            if not string_list(ids):
                continue
            linked = False
            for evidence_id in ids:
                if evidence_id not in evidence_items:
                    self.error("evidence_reference", "Unknown target-fact evidence {}".format(evidence_id), location)
                elif evidence_items[evidence_id].get("source_id") == "T0":
                    linked = True
            self.require(linked, "fact_evidence", "Target fact must link T0 evidence", location)
            kind = fact.get("kind")
            self.require(isinstance(kind, str) and nonempty(kind), "fact_kind", "Target fact kind must be a nonempty string", location)
            if isinstance(kind, str) and kind in {"figure", "table"}:
                self.require(nonempty(fact.get("label")), "fact_label", "Figure/table fact requires its actual label", location)

    def audit_claims(self, claims, sources, evidence_items, manuscript_text, status):
        normalized_manuscript = normalize(manuscript_text)
        for claim_id, claim in claims.items():
            location = "claims.{}".format(claim_id)
            text = claim.get("text")
            self.require(isinstance(text, str) and bool(text.strip()), "claim_text", "Claim requires manuscript text", location)
            text_found = isinstance(text, str) and normalize(text) in normalized_manuscript
            if isinstance(text, str) and text.strip() and manuscript_text:
                self.require(text_found, "claim_text", "Claim text is absent from the manuscript", location)
            support = claim.get("support")
            self.require(isinstance(support, str) and support in SUPPORT, "support", "Invalid claim support value", location)
            self.require(isinstance(claim.get("role"), str) and nonempty(claim.get("role")), "claim_role", "Claim role must be a nonempty string", location)
            self.require(isinstance(claim.get("section"), str) and nonempty(claim.get("section")), "claim_section", "Claim section must be a nonempty string", location)
            if not isinstance(support, str):
                support = None
            source_ids = claim.get("source_ids")
            evidence_ids = claim.get("evidence_ids")
            citation_keys = claim.get("citation_keys", [])
            citation_markers = claim.get("citation_markers", {})
            self.require(string_list(source_ids), "source_ids", "claim source_ids must be an array of strings", location)
            self.require(string_list(evidence_ids), "evidence_ids", "claim evidence_ids must be an array of strings", location)
            self.require(string_list(citation_keys), "citation_keys", "claim citation_keys must be an array of strings", location)
            markers_valid = isinstance(citation_markers, dict) and all(isinstance(key, str) and isinstance(marker, str) for key, marker in citation_markers.items())
            self.require(markers_valid, "citation_markers", "citation_markers must map citation keys to literal manuscript markers", location)
            if not string_list(source_ids) or not string_list(evidence_ids) or not string_list(citation_keys) or not markers_valid:
                continue
            for source_id in source_ids:
                if source_id not in sources:
                    self.error("source_reference", "Unknown claim source {}".format(source_id), location)
            for evidence_id in evidence_ids:
                if evidence_id not in evidence_items:
                    self.error("evidence_reference", "Unknown claim evidence {}".format(evidence_id), location)
                elif evidence_items[evidence_id].get("source_id") not in source_ids:
                    self.error("evidence_binding", "Evidence source is not listed in claim source_ids", location)
            if support in {"supported", "author_inference"}:
                self.require(bool(evidence_ids), "claim_evidence", "{} claim requires evidence".format(support), location)
            if support in {"partial", "contradicted", "unverified"}:
                message = "Claim {} is {}".format(claim_id, support)
                if status == "success":
                    self.error("claim_support", "Successful result contains an unresolved claim: " + message, location)
                else:
                    self.warn("claim_support", message, location)
            for source_id in source_ids:
                if source_id not in sources:
                    continue
                source = sources[source_id]
                metadata = source.get("metadata")
                candidate_key = metadata.get("citation_key") if isinstance(metadata, dict) else None
                key = candidate_key if isinstance(candidate_key, str) else None
                availability = source.get("availability")
                if support in {"supported", "author_inference"}:
                    if isinstance(availability, str) and availability in {"metadata_only", "unreadable"}:
                        self.error("availability_support", "{} claim cannot use {} source {}".format(support, availability, source_id), location)
                    if not any(evidence_id in evidence_items and evidence_items[evidence_id].get("source_id") == source_id for evidence_id in evidence_ids):
                        self.error("evidence_binding", "Claim has no evidence for source {}".format(source_id), location)
                if source_id == "T0":
                    continue
                if support in {"supported", "author_inference"} and (not key or key not in citation_keys):
                    self.error("citation_binding", "External claim does not cite source {}".format(source_id), location)
                if support in {"supported", "author_inference"} and key:
                    marker = citation_markers.get(key)
                    if not nonempty(marker):
                        self.error("citation_marker", "External claim lacks literal citation marker for {}".format(source_id), location)
                    elif isinstance(text, str) and marker not in text:
                        self.error("citation_marker", "Citation marker for {} is not attached to the atomic claim text".format(source_id), location)
            for key in citation_keys:
                if not any(isinstance(sources[source_id].get("metadata"), dict) and sources[source_id].get("metadata", {}).get("citation_key") == key for source_id in source_ids if source_id in sources):
                    self.error("citation_binding", "Citation key {} is not bound to a claim source".format(key), location)

    def audit_metadata(self, sources, claims):
        cited_source_ids = set()
        for claim in claims.values():
            source_ids = claim.get("source_ids", [])
            support = claim.get("support")
            if isinstance(support, str) and support in {"supported", "author_inference"} and string_list(source_ids):
                cited_source_ids.update(source_id for source_id in source_ids if source_id != "T0")
        keys = {}
        identifiers = {}
        for source_id in cited_source_ids:
            source = sources.get(source_id)
            if source is None:
                continue
            location = "sources.{}.metadata".format(source_id)
            metadata = source.get("metadata")
            if not isinstance(metadata, dict):
                self.error("metadata", "Cited source requires metadata", location)
                continue
            for field in ("citation_key", "authors", "year", "title", "venue"):
                self.require(nonempty(metadata.get(field)), "metadata", "Cited source requires {}".format(field), location + "." + field)
            key = metadata.get("citation_key")
            if nonempty(key) and not isinstance(key, str):
                self.error("metadata", "citation_key must be a string", location + ".citation_key")
            elif isinstance(key, str) and key.strip():
                if key in keys:
                    self.error("duplicate_citation", "Citation key also used by {}".format(keys[key]), location)
                keys[key] = source_id
            year = metadata.get("year")
            if nonempty(year) and not re.search(r"\d{4}", str(year)):
                self.error("metadata", "Year must contain a four-digit year", location + ".year")
            doi = metadata.get("doi")
            if nonempty(doi):
                normalized_doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", str(doi).strip(), flags=re.IGNORECASE)
                if not DOI.fullmatch(normalized_doi):
                    self.error("doi_syntax", "DOI has invalid syntax; existence is not checked", location + ".doi")
                elif normalized_doi.lower() in identifiers:
                    self.error("duplicate_doi", "DOI also used by {}".format(identifiers[normalized_doi.lower()]), location)
                else:
                    identifiers[normalized_doi.lower()] = source_id
            self.require(nonempty(source.get("metadata_provenance")), "metadata_provenance", "Cited source requires metadata provenance", "sources.{}.metadata_provenance".format(source_id))

    def audit_routes(self, routes, sources, claims):
        for route_id, route in routes.items():
            location = "routes.{}".format(route_id)
            self.require(nonempty(route.get("name")), "route", "Route requires a meaningful name", location)
            source_ids = route.get("source_ids")
            claim_ids = route.get("claim_ids")
            self.require(string_list(source_ids) and bool(source_ids), "route", "Route requires member sources", location)
            self.require(string_list(route.get("axes")) and bool(route.get("axes")), "route", "Route requires comparison axes", location)
            self.require(string_list(claim_ids) and bool(claim_ids), "route", "Route requires manuscript claims", location)
            if string_list(source_ids):
                for source_id in source_ids:
                    if source_id not in sources:
                        self.error("source_reference", "Unknown route source {}".format(source_id), location)
            linked_claims = []
            if string_list(source_ids) and string_list(claim_ids):
                for claim_id in claim_ids:
                    if claim_id not in claims:
                        self.error("claim_reference", "Unknown route claim {}".format(claim_id), location)
                        continue
                    claim = claims[claim_id]
                    linked_claims.append(claim)
                    claim_sources = claim.get("source_ids", [])
                    if not string_list(claim_sources) or not set(source_ids) & set(claim_sources):
                        self.error("route_binding", "Route claim {} does not reference a route source".format(claim_id), location)
                self.require(any(isinstance(claim.get("role"), str) and claim.get("role") in {"route", "comparison"} for claim in linked_claims), "route_binding", "Route requires at least one route/comparison claim", location)

    def audit_gaps(self, gaps, claims, evidence_items, sources, facts, status):
        for gap_id, gap in gaps.items():
            location = "gaps.{}".format(gap_id)
            basis = gap.get("basis")
            self.require(isinstance(basis, str) and basis in GAP_BASIS, "gap_basis", "Invalid gap basis", location)
            claim_ids = gap.get("claim_ids")
            evidence_ids = gap.get("evidence_ids")
            fact_ids = gap.get("target_fact_ids")
            self.require(string_list(claim_ids) and bool(claim_ids), "gap_claim", "Gap requires manuscript claim_ids", location)
            self.require(string_list(evidence_ids) and bool(evidence_ids), "gap_evidence", "Gap requires evidence_ids", location)
            self.require(string_list(fact_ids) and bool(fact_ids), "gap_response", "Gap requires target_fact_ids showing the response", location)
            claim_evidence = set()
            if string_list(claim_ids):
                for claim_id in claim_ids:
                    if claim_id not in claims:
                        self.error("claim_reference", "Unknown gap claim {}".format(claim_id), location)
                        continue
                    if claims[claim_id].get("role") != "gap":
                        self.error("gap_claim", "Gap-linked claim {} must have role=gap".format(claim_id), location)
                        continue
                    linked_ids = claims[claim_id].get("evidence_ids", [])
                    if string_list(linked_ids):
                        claim_evidence.update(linked_ids)
            if string_list(evidence_ids):
                for evidence_id in evidence_ids:
                    if evidence_id not in evidence_items:
                        self.error("evidence_reference", "Unknown gap evidence {}".format(evidence_id), location)
                    elif evidence_id not in claim_evidence:
                        self.error("gap_binding", "Gap evidence is not linked to its manuscript claims", location)
            if string_list(fact_ids):
                for fact_id in fact_ids:
                    if fact_id not in facts:
                        self.error("fact_reference", "Unknown gap target fact {}".format(fact_id), location)
            countercheck = gap.get("countercheck")
            if not isinstance(countercheck, dict):
                self.error("countercheck", "Gap requires a closest-work countercheck", location)
                continue
            checked = countercheck.get("status") == "checked"
            if not checked:
                message = "Gap countercheck is not completed"
                if status == "success":
                    self.error("countercheck", message, location)
                else:
                    self.warn("countercheck", message, location)
            if checked:
                closest = countercheck.get("closest_source_ids")
                self.require(string_list(closest) and bool(closest), "countercheck", "Checked gap requires closest_source_ids", location)
                if string_list(closest):
                    for source_id in closest:
                        if source_id not in sources:
                            self.error("source_reference", "Unknown closest source {}".format(source_id), location)
                        elif string_list(evidence_ids) and not any(evidence_items[evidence_id].get("source_id") == source_id for evidence_id in evidence_ids if evidence_id in evidence_items):
                            self.error("countercheck", "Closest source {} lacks linked gap evidence".format(source_id), location)
            self.require(nonempty(countercheck.get("finding")), "countercheck", "Countercheck requires an actual finding", location)
            if status == "success" and gap.get("basis") == "insufficiently_established":
                self.error("gap_basis", "Successful result cannot retain an insufficiently established gap", location)

    def audit_contributions(self, contributions, claims, facts):
        for contribution_id, contribution in contributions.items():
            location = "contributions.{}".format(contribution_id)
            claim_ids = contribution.get("claim_ids")
            fact_ids = contribution.get("target_fact_ids")
            self.require(string_list(claim_ids) and bool(claim_ids), "contribution_claim", "Contribution requires claim_ids", location)
            self.require(string_list(fact_ids) and bool(fact_ids), "contribution_fact", "Contribution requires target_fact_ids", location)
            claim_evidence = set()
            if string_list(claim_ids):
                for claim_id in claim_ids:
                    if claim_id not in claims:
                        self.error("claim_reference", "Unknown contribution claim {}".format(claim_id), location)
                        continue
                    if claims[claim_id].get("role") != "contribution":
                        self.error("contribution_claim", "Linked claim {} lacks role=contribution".format(claim_id), location)
                    linked_ids = claims[claim_id].get("evidence_ids", [])
                    if string_list(linked_ids):
                        claim_evidence.update(linked_ids)
            kinds = []
            if string_list(fact_ids):
                for fact_id in fact_ids:
                    if fact_id not in facts:
                        self.error("fact_reference", "Unknown contribution target fact {}".format(fact_id), location)
                        continue
                    fact_kind = facts[fact_id].get("kind")
                    if isinstance(fact_kind, str):
                        kinds.append(fact_kind)
                    fact_evidence = facts[fact_id].get("evidence_ids", [])
                    if string_list(fact_evidence) and not set(fact_evidence) <= claim_evidence:
                        self.error("contribution_binding", "Contribution claim does not contain all evidence underlying target fact {}".format(fact_id), location)
            contribution_kind = contribution.get("kind")
            self.require(isinstance(contribution_kind, str) and nonempty(contribution_kind), "contribution_kind", "Contribution kind must be a nonempty string", location)
            expected = {
                "method": {"method", "figure"},
                "empirical": {"result", "figure", "table"},
                "resource": {"resource"},
                "theoretical": {"theory", "derivation", "theorem", "proof"},
            }.get(contribution_kind) if isinstance(contribution_kind, str) else None
            if expected and kinds and not any(kind in expected for kind in kinds):
                self.error("contribution_alignment", "Contribution kind does not match linked target-fact kinds", location)

    def audit_uncertainties(self, uncertainties, status, claims, gaps, valid_ids):
        if not isinstance(uncertainties, list):
            return
        if status in {"partial", "failed"} and not uncertainties:
            self.error("uncertainty", "Partial/failed result must identify its limits", "result.uncertainties")
        affected_by_uncertainty = set()
        for position, item in enumerate(uncertainties):
            location = "result.uncertainties[{}]".format(position)
            if not isinstance(item, dict) or not nonempty(item.get("issue")):
                self.error("uncertainty", "Uncertainty requires a specific issue", location)
                continue
            affected = item.get("affected_ids")
            if not string_list(affected):
                self.error("uncertainty", "Uncertainty affected_ids must be an array of strings", location)
                affected = []
            affected_by_uncertainty.update(affected)
            for identifier in affected:
                if identifier not in valid_ids:
                    self.error("uncertainty", "Unknown affected ID {}".format(identifier), location)
            severity = item.get("severity")
            if not isinstance(severity, str) or severity not in {"blocking", "nonblocking"}:
                self.error("uncertainty", "Uncertainty severity must be blocking or nonblocking", location)
            if status == "success" and item.get("severity") == "blocking":
                self.error("uncertainty", "Successful result contains a blocking uncertainty", location)
        if status in {"partial", "failed"} and not affected_by_uncertainty:
            self.error("uncertainty", "Partial/failed result must identify at least one affected source or record", "result.uncertainties")
        if status == "partial":
            unresolved = set()
            for claim_id, claim in claims.items():
                support = claim.get("support")
                if isinstance(support, str) and support in {"partial", "contradicted", "unverified"}:
                    unresolved.add(claim_id)
            unresolved.update(gap_id for gap_id, gap in gaps.items() if gap.get("basis") == "insufficiently_established" or not isinstance(gap.get("countercheck"), dict) or gap.get("countercheck", {}).get("status") != "checked")
            for identifier in unresolved:
                if identifier not in affected_by_uncertainty:
                    self.error("uncertainty", "Unresolved record {} is not named in uncertainty affected_ids".format(identifier), "result.uncertainties")

    def audit_changes(self, changes, evidence_items, status):
        if not isinstance(changes, list):
            return
        if status in {"success", "partial"} and not changes:
            self.error("change_record", "Nonfailed result requires at least one change record", "result.change_records")
        for position, item in enumerate(changes):
            location = "result.change_records[{}]".format(position)
            if not isinstance(item, dict):
                self.error("change_record", "Change record must be an object", location)
                continue
            for field in ("target", "action", "reason"):
                if not nonempty(item.get(field)):
                    self.error("change_record", "Change record requires {}".format(field), location)
            ids = item.get("evidence_ids", [])
            if not string_list(ids):
                self.error("change_record", "evidence_ids must be an array of strings", location)
            else:
                for evidence_id in ids:
                    if evidence_id not in evidence_items:
                        self.error("evidence_reference", "Unknown change-record evidence {}".format(evidence_id), location)

    def report(self, status_override=None):
        return {
            "schema_version": "grounded-writing-audit/v1",
            "status": status_override or ("fail" if self.errors else "pass"),
            "checks_performed": self.checks,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "semantic_assessment": "not_performed_by_this_tool",
            "inputs": {
                "case": self.input_record(self.case_path),
                "result": self.input_record(self.result_path),
                "evidence": self.input_record(self.evidence_path),
                "manuscript": self.input_record(self.manuscript_path),
            },
        }

    @staticmethod
    def input_record(path):
        record = {"path": str(path), "sha256": None}
        if path.exists() and path.is_file():
            try:
                record["sha256"] = file_hash(path)
            except OSError:
                pass
        return record


def write_report(path, report):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        temporary.replace(path)
    except OSError as exc:
        raise InputFailure("Cannot write audit report {}: {}".format(path, exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--manuscript", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--require-full", action="store_true")
    args = parser.parse_args(argv)
    input_paths = {args.case.resolve(), args.result.resolve(), args.evidence.resolve(), args.manuscript.resolve()}
    temporary_report = args.report.with_name(args.report.name + ".tmp").resolve()
    if args.report.resolve() in input_paths or temporary_report in input_paths:
        print("--report and its temporary path must be distinct from every audited input; no file was changed", file=sys.stderr)
        return 2
    audit = Audit(args.case, args.result, args.evidence, args.manuscript, args.report)
    try:
        case = load_json(args.case)
        result = load_json(args.result)
        evidence = load_json(args.evidence)
        audit.run(case, result, evidence, args.require_full)
        report = audit.report()
        write_report(args.report, report)
    except InputFailure as exc:
        audit.error("input_failure", str(exc))
        try:
            write_report(args.report, audit.report("error"))
        except InputFailure as report_exc:
            print(str(report_exc), file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        message = "Unexpected audit failure ({}): {}".format(type(exc).__name__, exc)
        audit.error("internal_error", message)
        try:
            write_report(args.report, audit.report("error"))
        except InputFailure as report_exc:
            print(str(report_exc), file=sys.stderr)
        print(message, file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "errors": len(audit.errors), "warnings": len(audit.warnings), "report": str(args.report)}, ensure_ascii=False))
    return 1 if audit.errors else 0


if __name__ == "__main__":
    sys.exit(main())
