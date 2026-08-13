from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Agent5Status(str, Enum):
    INITIALISED = "INITIALISED"
    VALIDATING_INPUT = "VALIDATING_INPUT"
    FREEZING_CONTRACT = "FREEZING_CONTRACT"
    GENERATING = "GENERATING"
    VALIDATING_OUTPUT = "VALIDATING_OUTPUT"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"


class TargetStack(BaseModel):
    model_config = ConfigDict(extra="allow")

    runtime: str
    orchestrator: str
    storage: str
    warehouse: str
    iac: str


class OrchestrationConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    schedule: str = "@daily"
    retries: int = 2

    @field_validator("schedule", mode="before")
    @classmethod
    def default_null_schedule(cls, value: Any) -> str:
        return "@daily" if value is None or value == "" else value

    @field_validator("retries", mode="before")
    @classmethod
    def default_null_retries(cls, value: Any) -> int:
        return 2 if value is None or value == "" else value


class Agent5InputBundle(BaseModel):
    model_config = ConfigDict(extra="allow")

    pipeline_id: str
    pipeline_name: str | None = None
    target_stack: TargetStack
    source: dict[str, Any] = Field(default_factory=dict)
    target: dict[str, Any] = Field(default_factory=dict)
    transformations: list[dict[str, Any]]
    quality_rules: list[dict[str, Any]] = Field(default_factory=list)
    orchestration: OrchestrationConfig = Field(default_factory=OrchestrationConfig)
    infrastructure: dict[str, Any] = Field(default_factory=dict)
    sample_data: list[dict[str, Any]] = Field(default_factory=list)
    pipelines: list[dict[str, Any]] = Field(default_factory=list)
    upstream_documents: list["SourceDocument"] = Field(default_factory=list)

    @field_validator("pipeline_id")
    @classmethod
    def pipeline_id_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("pipeline_id must not be blank")
        return value

    @field_validator("transformations", "quality_rules", "sample_data", "pipelines", mode="before")
    @classmethod
    def normalize_list_items(cls, value: Any) -> list[dict[str, Any]]:
        if value is None:
            return []
        if isinstance(value, str):
            return [{"description": value}]
        if not isinstance(value, list):
            return value

        normalized: list[dict[str, Any]] = []
        for index, item in enumerate(value, start=1):
            if isinstance(item, dict):
                normalized.append(item)
            elif isinstance(item, str):
                normalized.append({"name": f"item_{index}", "description": item})
            else:
                normalized.append({"name": f"item_{index}", "value": item})
        return normalized


class UploadedMockFile(BaseModel):
    filename: str
    content: bytes


class SourceDocument(BaseModel):
    filename: str
    document_type: str
    content: str


class LLMConfig(BaseModel):
    enabled: bool
    provider: Literal["openai", "template"]
    model: str
    repair_attempts: int = 1


class ValidationFailureClass(str, Enum):
    MISSING_COLUMN = "MISSING_COLUMN"
    AMBIGUOUS_SOURCE = "AMBIGUOUS_SOURCE"
    TARGET_SCHEMA_MISMATCH = "TARGET_SCHEMA_MISMATCH"
    JOIN_KEY_MISSING = "JOIN_KEY_MISSING"
    ALIAS_UNRESOLVED = "ALIAS_UNRESOLVED"
    BRANCH_COVERAGE = "BRANCH_COVERAGE"


class ValidationSeverity(str, Enum):
    BLOCKING = "BLOCKING"
    WARNING = "WARNING"


class RemediationPatchOperation(BaseModel):
    op: Literal["add", "remove", "replace", "move", "copy", "test"]
    path: str
    value: Any | None = None
    from_: str | None = Field(default=None, alias="from")


class CandidateRemediation(BaseModel):
    remediation_id: str
    remediation_type: Literal[
        "ADD_EXPLICIT_ALIAS",
        "SELECT_SOURCE",
        "ADD_GROUP_BY",
        "ADD_AGGREGATE_METRIC",
        "ADD_CONSTANT",
        "ADD_ANY_VALUE",
        "FIX_JOIN_KEY",
        "ADD_ROUTER_DEFAULT",
        "MANUAL_REVIEW",
    ]
    description: str
    confidence_hint: float = Field(ge=0.0, le=1.0)
    deterministic: bool
    patch: list[RemediationPatchOperation] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    risks: list[str] = Field(default_factory=list)


class LLMIrPatchProposal(BaseModel):
    selected_remediation_id: str
    ir_patch: list[RemediationPatchOperation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = Field(max_length=500)
    assumptions: list[str] = Field(default_factory=list)


class IRRepairAttempt(BaseModel):
    attempt_number: int
    pipeline_id: str
    failure_key: str
    failure: "ValidationResult"
    strategy: Literal["DETERMINISTIC", "LLM", "HUMAN_ESCALATION"]
    selected_remediation_id: str | None = None
    patch: list[RemediationPatchOperation] = Field(default_factory=list)
    before_ir: dict[str, Any] = Field(default_factory=dict)
    after_ir: dict[str, Any] | None = None
    llm_proposal: LLMIrPatchProposal | None = None
    decision: Literal["PATCH_APPLIED", "ESCALATED", "NOOP"]
    reason: str


class PipelineStatusEntry(BaseModel):
    pipeline_id: str
    status: Literal["PUBLISHED", "SKIPPED"]
    artifacts: list[str] = Field(default_factory=list)
    review_ref: str | None = None
    contract_version: str
    ir_version: str


class GeneratedArtifactBundle(BaseModel):
    pyspark_job: str
    airflow_dag: str
    terraform_main: str
    terraform_variables: str
    pytest_tests: str
    developer_notes: str = ""
    pyspark_jobs: dict[str, str] = Field(default_factory=dict)
    airflow_dags: dict[str, str] = Field(default_factory=dict)
    pytest_files: dict[str, str] = Field(default_factory=dict)


class PipelineArtifactEnhancement(BaseModel):
    pipeline_id: str
    pyspark_job: str
    airflow_dag: str
    pytest_tests: str
    semantic_coverage_notes: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class BuildContract(BaseModel):
    contract_schema_version: str = "build_contract.v2"
    contract_version: str = "contract.v1"
    contract_history: list[dict[str, Any]] = Field(default_factory=list)
    run_id: str
    pipeline_id: str
    pipeline_name: str
    dag_id: str
    pyspark_job_file: str
    dag_file: str
    test_file: str
    terraform_files: list[str]
    output_root: str
    schedule: str
    retries: int
    target_stack: TargetStack
    source: dict[str, Any]
    target: dict[str, Any]
    transformations: list[dict[str, Any]]
    quality_rules: list[dict[str, Any]]
    infrastructure: dict[str, Any]
    orchestration_spec: dict[str, Any] = Field(default_factory=dict)
    infrastructure_spec: dict[str, Any] = Field(default_factory=dict)
    sample_data: list[dict[str, Any]]
    pipelines: list[dict[str, Any]] = Field(default_factory=list)
    upstream_documents: list[SourceDocument] = Field(default_factory=list)
    llm_config: LLMConfig


class ArtifactRef(BaseModel):
    artifact_type: str
    path: str
    status: Literal["generated", "failed"] = "generated"


class ValidationResult(BaseModel):
    check_name: str
    status: Literal["PASS", "FAIL"]
    message: str
    path: str | None = None
    failure_class: ValidationFailureClass | None = None
    severity: ValidationSeverity = ValidationSeverity.WARNING
    pipeline_id: str | None = None
    step_id: str | None = None
    referenced_symbol: str | None = None
    available_symbols: list[str] = Field(default_factory=list)
    candidate_remediations: list[CandidateRemediation] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Agent5State(BaseModel):
    run_id: str
    status: Agent5Status = Agent5Status.INITIALISED
    input_bundle: Agent5InputBundle
    build_contract: BuildContract | None = None
    generated_artifacts: list[ArtifactRef] = Field(default_factory=list)
    validation_results: list[ValidationResult] = Field(default_factory=list)
    input_refs: list[str] = Field(default_factory=list)
    final_output_dir: str | None = None
    manifest_ref: str | None = None


class Agent5RunResult(BaseModel):
    run_id: str
    status: Literal["PUBLISHED", "FAILED"]
    quality_gate: Literal["PASS", "FAIL"]
    output_root: str
    manifest_ref: str
    validation_report_ref: str
    summary_ref: str
    artifacts: list[ArtifactRef]
    recommended_action: Literal["ACCEPTABLE_FOR_REVIEW", "NEEDS_AGENT5_RERUN", "NEEDS_UPSTREAM_REVIEW"]


class Agent5RunStatus(BaseModel):
    run_id: str
    status: str
    stage: str
    message: str
    started_at: str
    updated_at: str
    quality_gate: str | None = None
    recommended_action: str | None = None
    generation_attempts: int = 0
    max_generation_attempts: int | None = None
    output_root: str | None = None
    manifest_ref: str | None = None
    validation_report_ref: str | None = None
    summary_ref: str | None = None
    failed_checks: list[str] = Field(default_factory=list)


class RunPaths(BaseModel):
    run_root: Path
    input_dir: Path
    output_dir: Path
    dags_dir: Path
    docs_json_dir: Path
    docs_readme_dir: Path
    manifest_dir: Path
    pyspark_dir: Path
    terraform_dir: Path
    tests_dir: Path
