from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import BuildContract, SourceDocument


IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "agent5_runs",
    "tmp",
}

TEXT_EXTENSIONS = {
    ".cbl",
    ".cob",
    ".cobol",
    ".cpy",
    ".copybook",
    ".sql",
    ".py",
    ".scala",
    ".java",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".properties",
    ".cfg",
    ".conf",
    ".txt",
    ".md",
    ".jcl",
    ".proc",
}

PROGRAM_EXTENSIONS = {".cbl", ".cob", ".cobol", ".py", ".scala", ".java", ".sql"}
COPYBOOK_EXTENSIONS = {".cpy", ".copybook"}
CONTRACT_EXTENSIONS = {".json", ".xml", ".yaml", ".yml"}
GENERIC_MATCH_TOKENS = {
    "agent",
    "application",
    "and",
    "are",
    "array",
    "component",
    "contract",
    "contracts",
    "curated",
    "data",
    "dataset",
    "default",
    "file",
    "for",
    "input",
    "invalid",
    "job",
    "legacy",
    "migration",
    "output",
    "pipeline",
    "program",
    "records",
    "returned",
    "service",
    "source",
    "target",
    "table",
    "the",
    "with",
}

ERROR_SCHEMA_TOKENS = {"abend", "error", "exception", "fault", "failure", "reject"}
REQUEST_SCHEMA_TOKENS = {"req", "request", "input", "inbound"}
RESPONSE_SCHEMA_TOKENS = {"res", "resp", "response", "output", "outbound", "result"}


def build_source_context(repo_path: Path, context_dir: Path) -> dict[str, Any]:
    repo_root = repo_path.resolve()
    if not repo_root.exists() or not repo_root.is_dir():
        raise ValueError(f"repo_path must be an existing local directory: {repo_path}")

    context_dir.mkdir(parents=True, exist_ok=True)
    files = _discover_source_files(repo_root)
    inventory = _build_source_inventory(repo_root, files)
    copybooks = _build_copybook_schema_catalog(repo_root, files)
    call_graph = _build_program_call_graph(repo_root, files)
    file_access = _build_file_access_catalog(repo_root, files)
    service_contracts = _build_service_contract_catalog(repo_root, files)
    business_rules = _build_business_rule_catalog(repo_root, files)

    catalogs = {
        "source_inventory": inventory,
        "copybook_schema_catalog": copybooks,
        "program_call_graph": call_graph,
        "file_access_catalog": file_access,
        "service_contract_catalog": service_contracts,
        "business_rule_catalog": business_rules,
    }
    refs: dict[str, str] = {}
    for name, payload in catalogs.items():
        path = context_dir / f"{name}.json"
        path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        refs[name] = path.as_posix()
    return {
        "repo_root": repo_root.as_posix(),
        "context_dir": context_dir.as_posix(),
        "catalogs": catalogs,
        "refs": refs,
    }


def enrich_contract_with_source_context(
    contract: BuildContract,
    source_context: dict[str, Any],
    context_dir: Path,
) -> tuple[BuildContract, list[str]]:
    context_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir = context_dir / "evidence_packs"
    ir_dir = context_dir / "implementation_ir"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    ir_dir.mkdir(parents=True, exist_ok=True)

    catalogs = source_context.get("catalogs") if isinstance(source_context.get("catalogs"), dict) else {}
    pipelines = contract.pipelines or [{"pipeline_id": contract.pipeline_id, "pipeline_name": contract.pipeline_name}]
    enriched_pipelines: list[dict[str, Any]] = []
    refs: list[str] = []
    evidence_documents: list[SourceDocument] = []

    for pipeline in pipelines:
        if not isinstance(pipeline, dict):
            continue
        pipeline_id = _safe_id(str(pipeline.get("pipeline_id") or contract.pipeline_id))
        evidence_pack = _build_pipeline_evidence_pack(pipeline, catalogs)
        implementation_ir = _build_pipeline_implementation_ir(pipeline, evidence_pack)
        evidence_path = evidence_dir / f"{pipeline_id}.json"
        ir_path = ir_dir / f"{pipeline_id}_ir.json"
        evidence_path.write_text(json.dumps(evidence_pack, indent=2, sort_keys=True), encoding="utf-8")
        ir_path.write_text(json.dumps(implementation_ir, indent=2, sort_keys=True), encoding="utf-8")
        refs.extend([evidence_path.as_posix(), ir_path.as_posix()])
        evidence_documents.extend(
            [
                SourceDocument(
                    filename=f"agent5_context/evidence_packs/{pipeline_id}.json",
                    document_type="agent5_pipeline_evidence_pack",
                    content=json.dumps(evidence_pack, indent=2, sort_keys=True),
                ),
                SourceDocument(
                    filename=f"agent5_context/implementation_ir/{pipeline_id}_ir.json",
                    document_type="agent5_implementation_ir",
                    content=json.dumps(implementation_ir, indent=2, sort_keys=True),
                ),
            ]
        )
        enriched = dict(pipeline)
        enriched["source_evidence"] = evidence_pack
        enriched["implementation_ir"] = implementation_ir
        existing_fidelity = str(enriched.get("logic_fidelity") or "").lower()
        implementation_fidelity = str(implementation_ir.get("confidence") or "").lower()
        if existing_fidelity == "complete":
            enriched["logic_fidelity"] = "complete"
            enriched["missing_logic"] = enriched.get("missing_logic", [])
        else:
            enriched["logic_fidelity"] = implementation_fidelity or enriched.get("logic_fidelity", "partial")
            enriched["missing_logic"] = implementation_ir.get("missing_evidence", enriched.get("missing_logic", []))
        enriched_pipelines.append(enriched)

    updated_contract = contract.model_copy(
        update={
            "pipelines": enriched_pipelines,
            "upstream_documents": [*contract.upstream_documents, *evidence_documents],
            "contract_history": [
                *contract.contract_history,
                {
                    "event": "source_context_enriched",
                    "repo_root": source_context.get("repo_root"),
                    "pipeline_count": len(enriched_pipelines),
                },
            ],
        },
        deep=True,
    )
    return updated_contract, refs


def context_documents(source_context: dict[str, Any]) -> list[SourceDocument]:
    docs: list[SourceDocument] = []
    catalogs = source_context.get("catalogs") if isinstance(source_context.get("catalogs"), dict) else {}
    for name, payload in catalogs.items():
        docs.append(
            SourceDocument(
                filename=f"agent5_context/{name}.json",
                document_type=f"agent5_{name}",
                content=json.dumps(payload, indent=2, sort_keys=True),
            )
        )
    return docs


def _discover_source_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.relative_to(repo_root).parts[:-1]):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            if path.stat().st_size > 750_000:
                continue
        except OSError:
            continue
        files.append(path)
    return sorted(files)


def _build_source_inventory(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for path in files:
        text = _read_text(path)
        rel = path.relative_to(repo_root).as_posix()
        items.append(
            {
                "path": rel,
                "stem": path.stem,
                "extension": path.suffix.lower(),
                "kind": _classify_source_file(path),
                "line_count": len(text.splitlines()),
                "symbols": _extract_symbols(path, text),
            }
        )
    return {"repo_root": repo_root.as_posix(), "files": items}


def _build_copybook_schema_catalog(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    schemas: list[dict[str, Any]] = []
    for path in files:
        if path.suffix.lower() not in COPYBOOK_EXTENSIONS:
            continue
        text = _read_text(path)
        fields = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            match = re.search(r"\b(?P<level>\d{2})\s+(?P<name>[A-Z0-9_-]+)(?:\s+PIC\s+(?P<pic>[A-Z0-9()VXS9+-]+))?", line, re.IGNORECASE)
            if not match:
                continue
            fields.append(
                {
                    "name": match.group("name"),
                    "level": match.group("level"),
                    "picture": match.group("pic"),
                    "line": line_number,
                    "type_hint": _picture_type_hint(match.group("pic") or ""),
                }
            )
        schemas.append(
            {
                "copybook": path.stem,
                "path": path.relative_to(repo_root).as_posix(),
                "fields": fields,
                "source_refs": [_source_ref(repo_root, path, 1, min(len(text.splitlines()), 80))],
                "schema_role": _schema_role(path.stem, path.relative_to(repo_root).as_posix(), fields),
            }
        )
    return {"schemas": schemas}


def _build_program_call_graph(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    programs: dict[str, dict[str, Any]] = {}
    for path in files:
        if path.suffix.lower() not in PROGRAM_EXTENSIONS:
            continue
        text = _read_text(path)
        program_id = _program_id(path, text)
        calls = _unique(re.findall(r"\bCALL\s+['\"]?([A-Z0-9_-]+)['\"]?", text, re.IGNORECASE))
        copies = _unique(re.findall(r"\bCOPY\s+([A-Z0-9_-]+)", text, re.IGNORECASE))
        programs[program_id.lower()] = {
            "program_id": program_id,
            "path": path.relative_to(repo_root).as_posix(),
            "calls": calls,
            "copybooks": copies,
            "source_refs": [_source_ref(repo_root, path, 1, min(len(text.splitlines()), 120))],
        }
    return {"programs": list(programs.values())}


def _build_file_access_catalog(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for path in files:
        if path.suffix.lower() not in PROGRAM_EXTENSIONS:
            continue
        text = _read_text(path)
        program_id = _program_id(path, text)
        for line_number, line in enumerate(text.splitlines(), start=1):
            upper = line.upper()
            if not any(token in upper for token in ["EXEC CICS", " READ", "WRITE", "REWRITE", "DELETE", "STARTBR", "READNEXT", "SELECT "]):
                continue
            file_names = _unique(
                re.findall(r"\b(?:FILE|DATASET|INTO|FROM|SELECT)\s*\(?['\"]?([A-Z0-9_-]+)['\"]?\)?", line, re.IGNORECASE)
            )
            entries.append(
                {
                    "program_id": program_id,
                    "path": path.relative_to(repo_root).as_posix(),
                    "line": line_number,
                    "operation": _file_operation_type(upper),
                    "file_names": file_names,
                    "statement": line.strip()[:500],
                    "source_ref": _source_ref(repo_root, path, max(1, line_number - 3), line_number + 3),
                }
            )
    return {"file_access": entries}


def _build_service_contract_catalog(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    contracts: list[dict[str, Any]] = []
    for path in files:
        if path.suffix.lower() not in CONTRACT_EXTENSIONS:
            continue
        text = _read_text(path)
        contracts.append(
            {
                "path": path.relative_to(repo_root).as_posix(),
                "name": path.stem,
                "extension": path.suffix.lower(),
                "keys": _json_keys(text) if path.suffix.lower() == ".json" else [],
                "source_ref": _source_ref(repo_root, path, 1, min(len(text.splitlines()), 120)),
            }
        )
    return {"contracts": contracts}


def _build_business_rule_catalog(repo_root: Path, files: list[Path]) -> dict[str, Any]:
    rules: list[dict[str, Any]] = []
    pattern = re.compile(r"\b(must|shall|required|reject|invalid|limit|max|min|fixed|validate|error|return|response|audit)\b", re.IGNORECASE)
    for path in files:
        text = _read_text(path)
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not pattern.search(line):
                continue
            rules.append(
                {
                    "path": path.relative_to(repo_root).as_posix(),
                    "line": line_number,
                    "rule_text": line.strip()[:500],
                    "source_ref": _source_ref(repo_root, path, max(1, line_number - 2), line_number + 2),
                }
            )
    return {"rules": rules[:500]}


def _build_pipeline_evidence_pack(pipeline: dict[str, Any], catalogs: dict[str, Any]) -> dict[str, Any]:
    tokens = _pipeline_tokens(pipeline)
    inventory_files = _matching_inventory_files(catalogs.get("source_inventory", {}), tokens)
    call_entries = _matching_call_entries(catalogs.get("program_call_graph", {}), tokens, inventory_files)
    file_access = _matching_file_access(catalogs.get("file_access_catalog", {}), tokens, inventory_files)
    copybook_names = _pipeline_copybook_names(inventory_files, call_entries, file_access)
    source_roots = _pipeline_source_roots(inventory_files, call_entries, file_access)
    copybooks = _matching_copybooks(
        catalogs.get("copybook_schema_catalog", {}),
        tokens | {name.lower() for name in copybook_names},
        copybook_names,
        source_roots,
    )
    contracts = _matching_contracts(catalogs.get("service_contract_catalog", {}), tokens)
    rules = _matching_rules(catalogs.get("business_rule_catalog", {}), tokens, inventory_files)
    source_files = _focused_source_files(inventory_files, call_entries, copybooks, contracts, file_access)
    source_refs = _unique(
        [
            *[item.get("path", "") for item in source_files],
            *[ref for entry in call_entries for ref in entry.get("source_refs", [])],
            *[entry.get("source_ref", "") for entry in file_access],
            *[entry.get("source_ref", "") for entry in rules[:20]],
        ]
    )
    return {
        "pipeline_id": pipeline.get("pipeline_id"),
        "source_job_name": pipeline.get("source_job_name"),
        "tokens": sorted(tokens),
        "source_files": source_files,
        "program_call_graph": call_entries,
        "copybooks": copybooks,
        "file_access": file_access,
        "service_contracts": contracts,
        "business_rules": rules[:80],
        "source_refs": [ref for ref in source_refs if ref],
        "evidence_quality": "high" if source_files else "low",
    }


def _build_pipeline_implementation_ir(pipeline: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    operations: list[dict[str, Any]] = []
    for access in evidence.get("file_access", []):
        operations.append(
            {
                "type": "file_access",
                "operation": access.get("operation"),
                "files": access.get("file_names", []),
                "source_ref": access.get("source_ref"),
                "statement": access.get("statement"),
            }
        )
    for call_entry in evidence.get("program_call_graph", []):
        for called in call_entry.get("calls", []):
            operations.append({"type": "call_program", "program": called, "source": call_entry.get("program_id")})
    for copybook in evidence.get("copybooks", []):
        operations.append(
            {
                "type": "schema_from_copybook",
                "copybook": copybook.get("copybook"),
                "field_count": len(copybook.get("fields", [])),
                "source_refs": copybook.get("source_refs", []),
            }
        )
    missing = []
    if not evidence.get("source_files"):
        missing.append("No matching source files found for this pipeline.")
    business_schemas = [schema for schema in evidence.get("copybooks", []) if not _is_error_schema(schema)]
    if not evidence.get("copybooks"):
        missing.append("No matching schema/copybook catalog entries found.")
    elif not business_schemas:
        missing.append("Only error/exception schema evidence was found; business schemas are unresolved.")
    missing.extend(_missing_file_access_schemas(evidence.get("file_access", []), business_schemas))
    if not operations:
        missing.append("No source-evidenced operations extracted.")
    confidence = "complete" if operations and evidence.get("source_files") and not missing else "partial" if evidence.get("source_files") else "low"
    return {
        "ir_version": "implementation_ir.v1",
        "pipeline_id": pipeline.get("pipeline_id"),
        "source_language": _infer_source_language(evidence),
        "source_files": [item.get("path") for item in evidence.get("source_files", [])],
        "schemas": evidence.get("copybooks", []),
        "operations": operations,
        "file_access": evidence.get("file_access", []),
        "calls": evidence.get("program_call_graph", []),
        "business_rules": evidence.get("business_rules", []),
        "service_contracts": evidence.get("service_contracts", []),
        "test_scenarios": _test_scenarios_from_evidence(evidence),
        "source_refs": evidence.get("source_refs", []),
        "confidence": confidence,
        "missing_evidence": missing,
    }


def _migration_ir_from_implementation_ir(implementation_ir: dict[str, Any], pipeline: dict[str, Any]) -> dict[str, Any]:
    target_outputs = [str(item) for item in _as_list(pipeline.get("target_outputs")) if str(item).strip()]
    sources = []
    for source_file in implementation_ir.get("source_files", []):
        columns = []
        for schema in implementation_ir.get("schemas", []):
            for field in schema.get("fields", [])[:80]:
                columns.append({"name": field.get("name"), "type": field.get("type_hint") or "string"})
        sources.append({"source": Path(str(source_file)).stem, "path": source_file, "columns": columns or _generic_columns()})
    operations = [{"type": "read", "source": source.get("source")} for source in sources]
    operations.extend(implementation_ir.get("operations", []))
    operations.extend({"type": "write", "target": output} for output in (target_outputs or [str(pipeline.get("pipeline_id"))]))
    return {
        "ir_version": "migration_ir.v1",
        "sources": sources or [{"source": str(pipeline.get("pipeline_id") or "primary"), "columns": _generic_columns()}],
        "targets": [{"name": output, "columns": _generic_columns()} for output in (target_outputs or [str(pipeline.get("pipeline_id"))])],
        "operations": operations,
        "quality_rules": implementation_ir.get("business_rules", []),
        "implementation_ir_ref": implementation_ir.get("pipeline_id"),
        "confidence": implementation_ir.get("confidence", "partial"),
        "missing_logic": implementation_ir.get("missing_evidence", []),
    }


def _ir_is_more_specific(implementation_ir: dict[str, Any], existing_ir: Any) -> bool:
    if not implementation_ir.get("operations"):
        return False
    if not isinstance(existing_ir, dict):
        return True
    return str(existing_ir.get("confidence") or "").lower() in {"", "partial", "low"}


def _pipeline_tokens(pipeline: dict[str, Any]) -> set[str]:
    identifier_values = [
        pipeline.get("pipeline_id"),
        pipeline.get("source_job_name"),
        pipeline.get("target_component"),
        *_as_list(pipeline.get("source_files")),
    ]
    descriptive_values = [*_as_list(pipeline.get("target_outputs"))]
    tokens: set[str] = set()
    for value in identifier_values:
        text = str(value or "").strip()
        if not text:
            continue
        if not re.search(r"\s", text):
            tokens.add(text.lower())
        stem = Path(text).stem.lower()
        if stem and not re.search(r"\s", stem):
            tokens.add(stem)
        tokens.update(
            part
            for part in re.split(r"[^A-Za-z0-9]+", text.lower())
            if len(part) > 2 and part not in GENERIC_MATCH_TOKENS
        )
    for value in descriptive_values:
        text = str(value or "").strip()
        if text and not re.search(r"\s", text) and text.lower() not in GENERIC_MATCH_TOKENS:
            tokens.add(text.lower())
    tokens = {token for token in tokens if token not in GENERIC_MATCH_TOKENS}
    return tokens


def _matching_inventory_files(inventory: dict[str, Any], tokens: set[str]) -> list[dict[str, Any]]:
    matches = []
    for item in inventory.get("files", []):
        haystack = " ".join(str(item.get(key) or "") for key in ["path", "stem", "kind"]).lower()
        if any(token and token in haystack for token in tokens):
            matches.append(item)
    return matches[:30]


def _pipeline_copybook_names(
    inventory_files: list[dict[str, Any]],
    call_entries: list[dict[str, Any]],
    file_access: list[dict[str, Any]],
) -> list[str]:
    names: list[str] = []
    for entry in call_entries:
        names.extend(str(name) for name in _as_list(entry.get("copybooks")) if str(name or "").strip())
    for item in inventory_files:
        names.extend(str(name) for name in _as_list(item.get("symbols")) if str(name or "").strip())
    for access in file_access:
        statement = str(access.get("statement") or "")
        names.extend(re.findall(r"\b(?:INTO|FROM)\s*\(?['\"]?([A-Z0-9_-]+)['\"]?\)?", statement, re.IGNORECASE))
    return _unique(name for name in names)


def _pipeline_source_roots(
    inventory_files: list[dict[str, Any]],
    call_entries: list[dict[str, Any]],
    file_access: list[dict[str, Any]],
) -> set[str]:
    paths = [
        *[str(item.get("path") or "") for item in inventory_files],
        *[str(entry.get("path") or "") for entry in call_entries],
        *[str(access.get("path") or "") for access in file_access],
    ]
    return {_source_root(path) for path in paths if path}


def _schema_role(copybook: str, path: str, fields: list[dict[str, Any]]) -> str:
    text = " ".join(
        [
            copybook,
            path,
            *[str(field.get("name") or "") for field in fields[:20]],
        ]
    ).lower()
    if any(token in text for token in ERROR_SCHEMA_TOKENS):
        return "error_metadata"
    copybook_lower = copybook.lower()
    if any(token in copybook_lower for token in RESPONSE_SCHEMA_TOKENS):
        return "response"
    if any(token in copybook_lower for token in REQUEST_SCHEMA_TOKENS):
        return "request"
    return "business_schema"


def _is_error_schema(schema: dict[str, Any]) -> bool:
    if str(schema.get("schema_role") or "").lower() == "error_metadata":
        return True
    text = " ".join(
        [
            str(schema.get("copybook") or ""),
            str(schema.get("path") or ""),
            *[str(field.get("name") or "") for field in _as_list(schema.get("fields"))[:20] if isinstance(field, dict)],
        ]
    ).lower()
    return any(token in text for token in ERROR_SCHEMA_TOKENS)


def _missing_file_access_schemas(file_access: list[dict[str, Any]], schemas: list[dict[str, Any]]) -> list[str]:
    schema_names = {_normalize_token(str(schema.get("copybook") or "")) for schema in schemas}
    missing: list[str] = []
    for access in file_access:
        for file_name in _as_list(access.get("file_names")):
            normalized_file = _normalize_token(str(file_name or ""))
            if not normalized_file or normalized_file in schema_names:
                continue
            if any(normalized_file in schema_name or schema_name in normalized_file for schema_name in schema_names):
                continue
            missing.append(f"No concrete schema found for accessed dataset {file_name}.")
    return _unique(missing)[:20]


def _normalize_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _focused_source_files(
    inventory_files: list[dict[str, Any]],
    call_entries: list[dict[str, Any]],
    copybooks: list[dict[str, Any]],
    contracts: list[dict[str, Any]],
    file_access: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    path_order = _unique(
        [
            *[str(entry.get("path") or "") for entry in call_entries],
            *[str(entry.get("path") or "") for entry in copybooks],
            *[str(entry.get("path") or "") for entry in contracts],
            *[str(entry.get("path") or "") for entry in file_access],
        ]
    )
    by_path = {str(item.get("path") or ""): item for item in inventory_files}
    focused: list[dict[str, Any]] = []
    for path in path_order:
        if not path:
            continue
        item = by_path.get(path)
        if item:
            focused.append(item)
        else:
            focused.append(
                {
                    "path": path,
                    "stem": Path(path).stem,
                    "extension": Path(path).suffix.lower(),
                    "kind": "source_evidence",
                    "symbols": [Path(path).stem],
                }
            )
    return focused or inventory_files[:12]


def _matching_call_entries(call_graph: dict[str, Any], tokens: set[str], files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    file_paths = {str(item.get("path") or "").lower() for item in files}
    matches = []
    for entry in call_graph.get("programs", []):
        haystack = json.dumps(entry, sort_keys=True).lower()
        if any(token and token in haystack for token in tokens) or str(entry.get("path") or "").lower() in file_paths:
            matches.append(entry)
    called = {called.lower() for entry in matches for called in entry.get("calls", [])}
    for entry in call_graph.get("programs", []):
        if str(entry.get("program_id") or "").lower() in called and entry not in matches:
            matches.append(entry)
    return matches[:30]


def _matching_copybooks(
    catalog: dict[str, Any],
    tokens: set[str],
    copybook_names: list[str] | None = None,
    source_roots: set[str] | None = None,
) -> list[dict[str, Any]]:
    requested = {name.lower() for name in (copybook_names or []) if name}
    roots = {root.lower() for root in (source_roots or set()) if root}
    scored: list[tuple[int, dict[str, Any]]] = []
    for schema in catalog.get("schemas", []):
        copybook = str(schema.get("copybook") or "").lower()
        path = str(schema.get("path") or "").lower()
        haystack = json.dumps({"copybook": copybook, "path": path}).lower()
        exact_requested = copybook in requested
        token_match = any(token and token in haystack for token in tokens)
        same_root = not roots or _source_root(path) in roots
        if not exact_requested and not token_match:
            continue
        score = 0
        if exact_requested:
            score += 20
        if same_root:
            score += 10
        if token_match:
            score += 3
        if _is_error_schema(schema):
            score -= 8
        scored.append((score, schema))
    scored.sort(key=lambda item: item[0], reverse=True)
    matches = [schema for _score, schema in scored]
    has_business_schema = any(not _is_error_schema(schema) for schema in matches)
    if has_business_schema:
        matches = [schema for schema in matches if not _is_error_schema(schema)]
    return matches[:30]


def _matching_file_access(catalog: dict[str, Any], tokens: set[str], files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    file_paths = {str(item.get("path") or "").lower() for item in files}
    source_roots = {_source_root(path) for path in file_paths if path}
    matches = []
    for entry in catalog.get("file_access", []):
        path = str(entry.get("path") or "").lower()
        program_id = str(entry.get("program_id") or "").lower()
        if path in file_paths or program_id in tokens:
            matches.append(entry)
            continue
        if source_roots and _source_root(path) in source_roots and any(token and token in path for token in tokens):
            matches.append(entry)
    return matches[:80]


def _matching_contracts(catalog: dict[str, Any], tokens: set[str]) -> list[dict[str, Any]]:
    matches = []
    for entry in catalog.get("contracts", []):
        haystack = json.dumps(entry, sort_keys=True).lower()
        if any(token and token in haystack for token in tokens):
            matches.append(entry)
    return matches[:30]


def _matching_rules(catalog: dict[str, Any], tokens: set[str], files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    file_paths = {str(item.get("path") or "").lower() for item in files}
    matches = []
    for entry in catalog.get("rules", []):
        path = str(entry.get("path") or "").lower()
        path_stem = Path(path).stem.lower()
        if path in file_paths or any(token and (token in path or token == path_stem) for token in tokens):
            matches.append(entry)
    return matches[:120]


def _source_root(path: str) -> str:
    parts = Path(path).parts
    lowered = [part.lower() for part in parts]
    if "src" in lowered and "extracted_ed_projects" in lowered:
        index = lowered.index("extracted_ed_projects")
        if len(parts) > index + 1:
            return "/".join(part.lower() for part in parts[: index + 2])
    if len(parts) >= 2:
        return "/".join(part.lower() for part in parts[:2])
    return path.lower()


def _classify_source_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in COPYBOOK_EXTENSIONS:
        return "schema_copybook"
    if suffix in {".cbl", ".cob", ".cobol"}:
        return "legacy_program"
    if suffix == ".sql":
        return "sql"
    if suffix in CONTRACT_EXTENSIONS:
        return "service_or_schema_contract"
    if suffix in PROGRAM_EXTENSIONS:
        return "program"
    return "supporting_text"


def _extract_symbols(path: Path, text: str) -> list[str]:
    symbols = {path.stem}
    symbols.update(re.findall(r"\bPROGRAM-ID\.\s*([A-Z0-9_-]+)", text, re.IGNORECASE))
    symbols.update(re.findall(r"\b(?:CALL|COPY)\s+['\"]?([A-Z0-9_-]+)['\"]?", text, re.IGNORECASE))
    return sorted(symbols)[:80]


def _program_id(path: Path, text: str) -> str:
    match = re.search(r"\bPROGRAM-ID\.\s*([A-Z0-9_-]+)", text, re.IGNORECASE)
    return match.group(1) if match else path.stem


def _picture_type_hint(pic: str) -> str:
    value = pic.upper()
    if "9" in value or "S" in value or "V" in value:
        return "decimal" if "V" in value else "double"
    return "string"


def _file_operation_type(statement: str) -> str:
    for token, operation in [
        ("STARTBR", "start_browse"),
        ("READNEXT", "read_next"),
        ("REWRITE", "rewrite"),
        ("DELETE", "delete"),
        ("WRITE", "write"),
        (" READ", "read"),
        ("SELECT ", "select"),
    ]:
        if token in statement:
            return operation
    return "file_operation"


def _json_keys(text: str) -> list[str]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    keys: set[str] = set()
    _collect_json_keys(payload, keys)
    return sorted(keys)[:120]


def _collect_json_keys(value: Any, keys: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(str(key))
            _collect_json_keys(item, keys)
    elif isinstance(value, list):
        for item in value[:20]:
            _collect_json_keys(item, keys)


def _test_scenarios_from_evidence(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    scenarios = []
    for rule in evidence.get("business_rules", [])[:12]:
        scenarios.append({"name": "business_rule", "assertion": rule.get("rule_text"), "source_ref": rule.get("source_ref")})
    for access in evidence.get("file_access", [])[:12]:
        scenarios.append({"name": f"file_{access.get('operation')}", "source_ref": access.get("source_ref")})
    return scenarios


def _infer_source_language(evidence: dict[str, Any]) -> str:
    extensions = {Path(str(item.get("path") or "")).suffix.lower() for item in evidence.get("source_files", [])}
    if extensions & {".cbl", ".cob", ".cobol", ".cpy"}:
        return "cobol"
    if ".sql" in extensions:
        return "sql"
    if ".py" in extensions:
        return "python"
    if ".scala" in extensions:
        return "scala"
    return "unknown"


def _source_ref(repo_root: Path, path: Path, start_line: int, end_line: int) -> str:
    return f"{path.relative_to(repo_root).as_posix()}#L{start_line}-L{end_line}"


def _safe_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_").lower()
    return cleaned or "pipeline"


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _unique(values: Any) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            unique.append(text)
    return unique


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _generic_columns() -> list[dict[str, str]]:
    return [{"name": "record_id", "type": "string"}, {"name": "value", "type": "string"}]
