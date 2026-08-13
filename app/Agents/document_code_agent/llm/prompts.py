# filename: llm/prompts.py

"""Prompt templates for every LLM call in Agent 2.

Each prompt enforces strict JSON output so downstream parsing is deterministic.
The schemas are documented inline so the LLM has the contract in-context.
"""
from __future__ import annotations

SYSTEM_TECHNICAL = (
    "You are a senior data engineer producing technical documentation for an "
    "ETL migration project. You output ONLY valid JSON that matches the "
    "schema described in the user message. Never include prose outside JSON. "
    "Base every claim strictly on the metadata supplied. If a field is "
    "unknown, set it to null rather than inventing content."
)

SYSTEM_FUNCTIONAL = (
    "You are a business analyst documenting an ETL pipeline for non-technical "
    "stakeholders. You output ONLY valid JSON that matches the schema "
    "described in the user message. Use plain English; avoid SQL/code jargon. "
    "Never invent business context not implied by the supplied metadata."
)

# --------------------------------------------------------------------------- #
# Technical Spec - Node 2b
# --------------------------------------------------------------------------- #
PROMPT_TECH_PSEUDOCODE = """\
Convert the following per-step transformation metadata into language-agnostic
pseudocode blocks. Preserve operation semantics exactly. Use only tables,
columns, predicates, joins, aggregations, and terms present in the input. If a
column or formula is not supplied, write a generic placeholder such as
<unresolved_formula> instead of inventing a column name. Do not rewrite into
PySpark or any target language; that is the job of a downstream agent.

INPUT (transformation_metadata):
{transformation_metadata_json}

OUTPUT JSON SCHEMA:
{{
  "pseudocode": [
    {{
      "step_id": "string",
      "language": "pseudocode",
      "code": "string (multiline pseudocode)",
      "notes": "string | null",
      "confidence": "High | Medium | Low | null"
    }}
  ]
}}
"""

PROMPT_TECH_DQ_ISSUES = """\
Read the data-quality metadata below and produce a normalised list of data
quality issues. Each issue must include a severity and a recommended
mitigation aimed at a migration engineer.

INPUT (dq_metadata):
{dq_metadata_json}

ADDITIONAL CONTEXT (anti_patterns_summary, if any):
{anti_patterns_json}

OUTPUT JSON SCHEMA:
{{
  "dq_issues": [
    {{
      "issue_id": "DQ-001",
      "severity": "High | Medium | Low",
      "location": "string | null",
      "description": "string",
      "recommendation": "string | null"
    }}
  ]
}}
"""

PROMPT_TECH_ERROR_PATTERNS = """\
Extract error-handling patterns from the metadata below. Output one entry per
distinct pattern observed (retry, try/catch, row redirect, silent continue,
etc.). Note the risk each one carries for the migration.

INPUT (error_handling_metadata):
{error_handling_metadata_json}

OUTPUT JSON SCHEMA:
{{
  "error_patterns": [
    {{
      "pattern_id": "EH-001",
      "location": "string",
      "behaviour": "string",
      "risk": "string | null"
    }}
  ]
}}
"""

# --------------------------------------------------------------------------- #
# Functional Spec - Node 3a (sequential)
# --------------------------------------------------------------------------- #
PROMPT_FUNC_EXECUTIVE_SUMMARY = """\
Write an executive summary of this ETL pipeline for business stakeholders.
2-3 short paragraphs. Establish the vocabulary other functional-spec sections
will reuse (pipeline name, business purpose, primary consumers).
Do not invent teams, consumers, owners, regulatory regimes, or systems that are
not implied by the supplied metadata. If consumers are not supported by the
metadata, return an empty primary_consumers list.

PIPELINE ID: {pipeline_id}

TECHNICAL SPEC DRAFT (for grounding only - do not copy):
{technical_spec_draft_json}

SEMANTIC FINDINGS:
{semantic_findings_json}

BUSINESS RULES:
{business_rules_json}

OUTPUT JSON SCHEMA:
{{
  "pipeline_name": "string",
  "summary": "string (2-3 paragraphs, business language)",
  "business_purpose": "string (one paragraph)",
  "primary_consumers": ["string", ...]
}}
"""

# --------------------------------------------------------------------------- #
# Functional Spec - Node 3b (parallel x 6)
# --------------------------------------------------------------------------- #
PROMPT_FUNC_DATA_FLOW_NARRATIVE = """\
Tell the chronological story of this pipeline in plain English. No SQL, no
column names unless essential. Use the executive summary's vocabulary.

EXECUTIVE SUMMARY:
{executive_summary_json}

EXECUTION METADATA:
{execution_metadata_json}

TRANSFORMATION STEPS (ordered):
{transformation_steps_json}

OUTPUT JSON SCHEMA:
{{
  "narrative": "string (3-5 paragraphs)",
  "steps": ["one-line description of each step in order", ...]
}}
"""

PROMPT_FUNC_MERMAID = """\
Generate two Mermaid diagrams for this pipeline:

1. A `flowchart LR` showing data flow from sources to target.
2. A `sequenceDiagram` showing the order of execution between systems.

Use ONLY the node IDs supplied below. Do not invent nodes or edges.

DEPENDENCY GRAPH:
{dependency_graph_json}

OUTPUT JSON SCHEMA:
{{
  "diagrams": [
    {{ "diagram_type": "flowchart", "mermaid_source": "string (valid Mermaid)" }},
    {{ "diagram_type": "sequence",  "mermaid_source": "string (valid Mermaid)" }}
  ]
}}
"""

PROMPT_FUNC_GLOSSARY = """\
Build a business glossary from the schema catalog and semantic findings.
Each entry maps a business term (not a column name) to a plain-English
definition. Include related column names where applicable.

SCHEMA CATALOG:
{schema_catalog_json}

SEMANTIC FINDINGS:
{semantic_findings_json}

OUTPUT JSON SCHEMA:
{{
  "glossary": [
    {{
      "term": "string",
      "definition": "string",
      "related_columns": ["string", ...]
    }}
  ]
}}
"""

PROMPT_FUNC_CONSTRAINTS = """\
Convert each business rule below into a business constraint, with origin and
a migration note describing how the target platform should preserve it.
Keep the source rule identifier in business_rule_id. Use source_ref as
origin_source_ref. If a rule is flagged_for_review or low confidence, the
migration note must say it requires orchestrator HITL/SME resolution before
the target behaviour is finalised. For PII rules, do not recommend preserving
"unmasked" behaviour; recommend classification, masking/tokenisation where
required, access controls, and auditability.

BUSINESS RULES:
{business_rules_json}

OUTPUT JSON SCHEMA:
{{
  "constraints": [
    {{
      "constraint_id": "BC-001",
      "business_rule_id": "br_001",
      "description": "string",
      "origin": "string | null",
      "origin_source_ref": "string | null",
      "migration_note": "string | null",
      "priority": "High | Medium | Low",
      "evidence_status": "source_backed | inferred | unknown"
    }}
  ]
}}
"""

PROMPT_FUNC_DQ_RISKS = """\
Summarise the data-quality risks below in non-technical language for a
business audience. Lead with the most material risks.

DQ ISSUES (from technical spec):
{dq_issues_json}

OUTPUT JSON SCHEMA:
{{
  "risks": ["string", ...],
  "narrative": "string (one paragraph)"
}}
"""

PROMPT_FUNC_OWNERSHIP = """\
Infer the likely domain, consumers, and compliance context for this pipeline
from the schema catalog, semantic findings and confidence metadata. Mark
ownership as null if you cannot infer it confidently.
Do not name specific regulations (for example GDPR, CCPA, PCI DSS) unless they
appear in the input. If PII columns exist but no regulation is supplied, set
compliance_context to ["PII present; specific regulations not supplied"].
Return an empty consumers list unless consumers are explicitly supported by the
input metadata.

SCHEMA CATALOG:
{schema_catalog_json}

SEMANTIC FINDINGS:
{semantic_findings_json}

CONFIDENCE METADATA:
{confidence_scores_json}

OUTPUT JSON SCHEMA:
{{
  "domain": "string | null",
  "consumers": ["string", ...],
  "compliance_context": ["string", ...],
  "inferred_owner": "string | null"
}}
"""
