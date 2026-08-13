"""Worker nodes for the Business Analysis & Future-State Agent."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast

from ..schemas.enums import ConfidenceLevel, OperationType, Severity
from ..schemas.inputs import AgentInputBundle, BusinessRule, TransformationStep
from ..schemas.outputs import (
    BriefProvenance,
    AcceptanceCriterion,
    BusinessRuleSynthesisOutput,
    ClassifiedPattern,
    EvaluatorFinding,
    EvaluatorOutput,
    FutureStateDesignBrief,
    GovernanceFinding,
    GovernanceReviewOutput,
    HITLGateOutput,
    InputContractOutput,
    MigrationRisk,
    NormalizationIssue,
    PatternClassificationOutput,
    RecommendationSignal,
    RecommendedArchitectureInputs,
    RiskRedesignRegisterOutput,
    SizingCostAssumption,
    SizingCostEstimateOutput,
    SynthesisedRule,
    TargetOption,
    TargetOptionsRankedOutput,
    WorkloadMetric,
    WorkloadProfileOutput,
)
from ..tools.deterministic import (
    coarse_monthly_cost_band,
    estimate_parallelism_units,
    estimate_volume,
)


GCP_CORE_SERVICES = [
    "Cloud Composer",
    "Dataproc",
    "BigQuery",
    "Cloud Storage",
]

GCP_ADVISORY_SERVICES = [
    "GCS",
    "Managed Service for Apache Spark",
    "Managed Service for Apache Airflow",
    "Dataflow",
    "Pub/Sub",
    "Google Cloud Managed Service for Apache Kafka",
    "Dataform",
    "BigQuery Data Transfer Service",
    "BigQuery Migration Service",
    "Datastream",
    "Cloud Data Fusion",
    "Application Integration",
    "Integration Connectors",
    "Cloud Scheduler",
    "Workflows",
    "Dataproc Metastore",
    "Dataplex",
    "Knowledge Catalog",
    "Data Catalog",
    "Sensitive Data Protection",
    "IAM",
    "Secret Manager",
    "Cloud KMS",
    "VPC Service Controls",
    "Organization Policy Service",
    "Cloud Asset Inventory",
    "Cloud Audit Logs",
    "Cloud Monitoring",
    "Cloud Logging",
    "Cloud Trace",
    "Error Reporting",
    "Cloud Build",
    "Artifact Registry",
    "Cloud Deploy",
    "Cloud Run",
    "Cloud Run functions",
    "API Gateway",
    "Apigee",
    "GKE",
    "Cloud SQL",
    "Memorystore",
]

KNOWN_TARGET_SERVICES = {
    *GCP_CORE_SERVICES,
    *GCP_ADVISORY_SERVICES,
    "Databricks Workflows",
    "Databricks Jobs",
    "Delta Lake",
    "Unity Catalog",
    "Snowflake",
    "Snowpipe",
    "Snowpark",
    "External orchestrator",
}
ARCHITECTURE_SCOPE_TERMS = {
    "iam",
    "vpc",
    "subnet",
    "terraform",
    "deployment manager",
    "rollback plan",
    "network topology",
}


def normalize_input_contract(bundle: AgentInputBundle) -> InputContractOutput:
    """Validate the BA input contract before worker execution."""

    report = bundle.legacy_analysis_report
    issues: list[NormalizationIssue] = []

    if not report.schema_version.startswith("1."):
        issues.append(
            NormalizationIssue(
                field="legacy_analysis_report.schema_version",
                severity="error",
                message=f"Unsupported schema version: {report.schema_version}",
                blocking=True,
            )
        )

    if report.coverage_metrics.field_level_coverage_pct < report.coverage_metrics.threshold_pct:
        issues.append(
            NormalizationIssue(
                field="legacy_analysis_report.coverage_metrics",
                severity="error",
                message="Field-level coverage is below the required threshold.",
                blocking=True,
            )
        )

    if not bundle.target_config:
        issues.append(
            NormalizationIssue(
                field="target_config",
                severity="warning",
                message="No target_config supplied; BA will produce ranked alternatives instead of validating a constrained stack.",
                blocking=False,
            )
        )

    if any(step.evidence.confidence is ConfidenceLevel.LOW for step in report.transformation_steps):
        issues.append(
            NormalizationIssue(
                field="legacy_analysis_report.transformation_steps",
                severity="warning",
                message="Low-confidence transformation logic exists and must be surfaced for SME review.",
                blocking=False,
            )
        )

    if not bundle.technical_spec_md.strip() or not bundle.functional_spec_md.strip():
        issues.append(
            NormalizationIssue(
                field="spec_markdown",
                severity="error",
                message="Technical and functional specs must both be non-empty.",
                blocking=True,
            )
        )

    constraints = _target_constraints(bundle.target_config)
    return InputContractOutput(
        pipeline_id=report.pipeline_id,
        source_report_id=report.report_id,
        schema_version=report.schema_version,
        target_config_present=bool(bundle.target_config),
        target_platform_constraints=constraints,
        issues=issues,
        can_continue=not any(issue.blocking for issue in issues),
    )


def synthesize_business_rules(bundle: AgentInputBundle) -> BusinessRuleSynthesisOutput:
    """Reconcile business rules and extract SME questions."""

    rules = [_synthesize_rule(rule, bundle.functional_spec_md) for rule in bundle.legacy_analysis_report.business_rules]
    open_questions = _dedupe(
        question
        for rule in rules
        for question in rule.open_questions
    )
    open_questions = _dedupe(open_questions + _extract_functional_open_questions(bundle.functional_spec_md))
    recommendations: list[RecommendationSignal] = []
    if open_questions:
        recommendations.append(
            RecommendationSignal(
                title="Resolve flagged business rules before architecture finalization",
                recommendation="Route flagged business rules to named SME owners and record decisions in the Migration Context.",
                evidence_refs=[ref for rule in rules for ref in rule.evidence_refs],
                confidence=ConfidenceLevel.HIGH,
                assumptions=["Flagged upstream business rules represent real business ambiguity, not parser noise."],
                blocking_decision_required=True,
            )
        )

    high_confidence_count = sum(1 for rule in rules if rule.confidence is ConfidenceLevel.HIGH)
    flagged_count = sum(1 for rule in rules if rule.flagged_for_review)
    return BusinessRuleSynthesisOutput(
        rules=rules,
        coverage_note=(
            f"{len(rules)} rules reconciled from upstream analysis; "
            f"{flagged_count} require SME review."
        ),
        rules_flagged_count=flagged_count,
        rules_high_confidence_count=high_confidence_count,
        open_questions_for_sme=open_questions,
        recommendations=recommendations,
    )


def profile_workload(bundle: AgentInputBundle) -> WorkloadProfileOutput:
    """Build volume, SLA, and frequency profile."""

    report = bundle.legacy_analysis_report
    max_avg = max((entry.row_count_estimate for entry in report.schema_inventory), default=0)
    max_peak = max((entry.row_count_peak for entry in report.schema_inventory), default=0)
    execution = report.execution_metadata
    volume = estimate_volume(max_avg, max_peak, execution.sla_minutes)
    parallelism_units = estimate_parallelism_units(max_peak, execution.sla_minutes)
    backfill_horizon = _backfill_horizon(bundle)

    evidence_refs = ["legacy_analysis_report.schema_inventory", execution.evidence_source or "execution_metadata"]
    metrics = [
        WorkloadMetric(name="frequency", value=execution.frequency, evidence_refs=evidence_refs, confidence=ConfidenceLevel.HIGH),
        WorkloadMetric(name="average_daily_rows", value=str(max_avg), evidence_refs=evidence_refs, confidence=ConfidenceLevel.HIGH),
        WorkloadMetric(name="peak_daily_rows", value=str(max_peak), evidence_refs=evidence_refs, confidence=ConfidenceLevel.HIGH),
        WorkloadMetric(name="p99_runtime_minutes", value=str(execution.p99_runtime_minutes), evidence_refs=evidence_refs, confidence=ConfidenceLevel.HIGH),
    ]

    constraints: list[RecommendationSignal]
    if max_peak == 0 and max_avg == 0:
        constraints = [
            RecommendationSignal(
                title="Volume and SLA metrics are missing from upstream analysis",
                recommendation=(
                    "Do not size target compute from this brief alone; Architecture Agent must obtain "
                    "scheduler history, source row counts, file sizes, or production runtime telemetry."
                ),
                evidence_refs=evidence_refs,
                confidence=ConfidenceLevel.MEDIUM,
                assumptions=["Upstream null row counts mean unknown volume, not zero production volume."],
                blocking_decision_required=True,
            )
        ]
    else:
        constraints = [
            RecommendationSignal(
                title="Design for peak-day throughput, not average volume",
                recommendation=(
                    f"Use {max_peak:,} peak rows/day and {volume.peak_rows_per_sla_minute:,.0f} "
                    "rows per SLA minute as architecture sizing inputs."
                ),
                evidence_refs=evidence_refs,
                confidence=ConfidenceLevel.HIGH,
                assumptions=["Peak volume is representative of seasonal spikes."],
                blocking_decision_required=False,
            )
        ]
    if max_peak >= 1_000_000_000:
        constraints.append(
            RecommendationSignal(
                title="Billion-row scale requires distributed execution",
                recommendation="Reject single-node or row-by-row migration patterns; require distributed Spark or warehouse-native set processing.",
                evidence_refs=evidence_refs,
                confidence=ConfidenceLevel.HIGH,
                assumptions=["Target SLA remains close to the current 240 minute requirement."],
                blocking_decision_required=False,
            )
        )

    return WorkloadProfileOutput(
        frequency=execution.frequency,
        average_daily_rows=max_avg,
        peak_daily_rows=max_peak,
        average_runtime_minutes=execution.avg_runtime_minutes,
        p99_runtime_minutes=execution.p99_runtime_minutes,
        sla_minutes=execution.sla_minutes,
        concurrency_observed=execution.concurrency_observed,
        backfill_horizon_months=backfill_horizon,
        metrics=metrics,
        scalability_constraints=constraints,
        sizing_inputs={
            "peak_to_average_ratio": volume.peak_to_average_ratio,
            "peak_rows_per_sla_minute": volume.peak_rows_per_sla_minute,
            "parallelism_pressure_units": parallelism_units,
            "backfill_horizon_months": backfill_horizon or "unknown",
        },
    )


def classify_patterns(bundle: AgentInputBundle) -> PatternClassificationOutput:
    """Map legacy transformation archetypes to target primitives."""

    classifications = [_classify_step(step) for step in bundle.legacy_analysis_report.transformation_steps]
    high_effort = [item.step_id for item in classifications if item.estimated_effort in {"L", "XL"}]
    anti_patterns = sorted({pattern for item in classifications for pattern in item.anti_patterns})
    recommendations: list[RecommendationSignal] = []
    if anti_patterns:
        recommendations.append(
            RecommendationSignal(
                title="Prioritize redesign for non-cloud-native legacy patterns",
                recommendation="Replace row iteration, dynamic SQL, silent filtering, and hardcoded partition assumptions with explicit target primitives.",
                evidence_refs=[ref for item in classifications for ref in item.evidence_refs],
                confidence=ConfidenceLevel.HIGH,
                assumptions=["Anti-patterns reported upstream are accurate enough to drive redesign planning."],
                blocking_decision_required=any(item.blocking_decision_required for item in classifications),
            )
        )

    return PatternClassificationOutput(
        classifications=classifications,
        archetype_summary=(
            f"{len(classifications)} transformation steps classified; "
            f"{len(high_effort)} are high-effort redesign candidates."
        ),
        high_effort_step_ids=high_effort,
        recommendations=recommendations,
    )


def map_target_options(
    bundle: AgentInputBundle,
    workload_profile: WorkloadProfileOutput,
    pattern_classification: PatternClassificationOutput,
) -> TargetOptionsRankedOutput:
    """Produce ranked target options without selecting a final architecture."""

    config = bundle.target_config
    allowed = {str(item).lower() for item in _as_list(config.get("allowed_platforms"))}
    requested = str(config.get("target_platform", "")).lower()
    high_volume = workload_profile.peak_daily_rows >= 1_000_000_000
    has_spark_patterns = any(
        "Spark" in item.target_primitive or item.legacy_operation is OperationType.WINDOW
        for item in pattern_classification.classifications
    )

    base_options = [
        TargetOption(
            rank=1,
            option_name="GCP Dataproc + BigQuery + Cloud Composer",
            platform_family="gcp",
            services=[
                *GCP_CORE_SERVICES,
                "Dataflow",
                "Pub/Sub",
                "Dataform",
                "BigQuery Data Transfer Service",
                "Datastream",
                "Cloud Data Fusion",
                "Dataplex",
                "Knowledge Catalog",
                "Data Catalog",
                "Sensitive Data Protection",
                "Secret Manager",
                "Cloud KMS",
                "VPC Service Controls",
                "Cloud Monitoring",
                "Cloud Logging",
                "Cloud Build",
                "Artifact Registry",
                "Cloud Run",
                "API Gateway",
            ],
            rationale=(
                "Best aligned to the project brief and PySpark target while keeping analytics in BigQuery. "
                "The supporting services are evaluation inputs for governance, ingestion, observability, "
                "delivery, and application/API adjacency; BA is not selecting the deployable topology."
            ),
            constraints=[
                "Validate slot/cluster capacity against peak-day rows.",
                "Architecture Agent must define IAM, VPC, and project topology.",
                "Evaluate Dataplex/Knowledge Catalog/Data Catalog and Sensitive Data Protection if lineage, PII, or audit findings are present.",
                "Evaluate Cloud Monitoring, Cloud Logging, Cloud Build, and Artifact Registry for production operations and release controls.",
            ],
            best_fit_for=[
                "PySpark transformations",
                "BigQuery curated mart",
                "Cloud-native GCP operations",
                "Governed data platform handoff with explicit security and observability inputs",
            ],
            tradeoffs=[
                "Requires clear division between Spark processing and BigQuery serving layers.",
                "Expanded GCP service list improves Architecture Agent inputs but must be pruned during architecture design.",
            ],
            evidence_refs=["technical_spec_md#Runtime characteristics", "legacy_analysis_report.schema_inventory"],
            confidence=ConfidenceLevel.HIGH if high_volume and has_spark_patterns else ConfidenceLevel.MEDIUM,
            assumptions=["GCP remains acceptable as a target platform."],
            blocking_decision_required=False,
        ),
        TargetOption(
            rank=2,
            option_name="Databricks + Delta Lake + Databricks Workflows",
            platform_family="databricks",
            services=["Databricks Jobs", "Databricks Workflows", "Delta Lake", "Unity Catalog"],
            rationale="Strong fit for heavy PySpark redesign, Delta MERGE semantics, and notebook/job-centric engineering teams.",
            constraints=["Confirm cloud provider and governance model before architecture finalization."],
            best_fit_for=["Window-heavy transformations", "MERGE/upsert workloads", "Lakehouse governance"],
            tradeoffs=["May duplicate warehouse-serving decisions if BigQuery remains mandatory."],
            evidence_refs=["legacy_analysis_report.transformation_steps", "technical_spec_md#Transformation Logic"],
            confidence=ConfidenceLevel.MEDIUM,
            assumptions=["Databricks is available in the enterprise service catalog."],
            blocking_decision_required=False,
        ),
        TargetOption(
            rank=3,
            option_name="Snowflake + Snowpark + External orchestrator",
            platform_family="snowflake",
            services=["Snowflake", "Snowpark", "Snowpipe", "External orchestrator"],
            rationale="Viable when warehouse-native governance and SQL workloads dominate, but less direct for PySpark-first generation.",
            constraints=["Confirm whether PySpark generation can be adapted to Snowpark or external Spark execution."],
            best_fit_for=["Warehouse-centric analytics", "Strong SQL governance", "Managed compute isolation"],
            tradeoffs=["Less aligned to the stated PySpark-on-GCP default."],
            evidence_refs=["functional_spec_md#Business Purpose", "legacy_analysis_report.transformation_steps"],
            confidence=ConfidenceLevel.MEDIUM,
            assumptions=["Snowflake is in the approved service catalog."],
            blocking_decision_required=False,
        ),
    ]

    options = _apply_target_config_ranking(base_options, allowed, requested)
    mapping_note = "Options are ranked recommendations; BA intentionally leaves final architecture selection to the Architecture Agent."
    if not config:
        mapping_note += " target_config was missing, so all supported options remain candidates."
    return TargetOptionsRankedOutput(options=options, selected_option_rank=None, mapping_note=mapping_note)


def review_governance(bundle: AgentInputBundle) -> GovernanceReviewOutput:
    """Find compliance, lineage, data quality, and security issues."""

    report = bundle.legacy_analysis_report
    findings: list[GovernanceFinding] = []
    pii_tables = [entry.table for entry in report.schema_inventory if entry.pii_columns]
    if pii_tables:
        findings.append(
            GovernanceFinding(
                finding_id="GOV-001",
                category="compliance",
                title="PII flows through target mart path",
                description=f"PII columns appear in: {', '.join(pii_tables)}.",
                severity=Severity.HIGH,
                evidence_refs=["legacy_analysis_report.schema_inventory", "functional_spec_md#Compliance & Regulatory Context"],
                recommendation="Require Privacy Office decision on masking, access controls, retention, and erasure propagation before architecture finalization.",
                assumptions=["PII columns remain in scope for the migrated pipeline."],
                blocking_decision_required=True,
            )
        )

    if report.coverage_metrics.field_level_coverage_pct < 95:
        findings.append(
            GovernanceFinding(
                finding_id="GOV-002",
                category="lineage",
                title="Lineage coverage below migration success target",
                description=(
                    f"Current coverage is {report.coverage_metrics.field_level_coverage_pct:.1f}% "
                    "while the functional success target is 95%+."
                ),
                severity=Severity.MEDIUM,
                evidence_refs=["legacy_analysis_report.coverage_metrics", "functional_spec_md#Success Criteria for Migration"],
                recommendation="Close low-confidence lineage gaps before code generation for affected fields.",
                assumptions=["95%+ lineage coverage remains a migration acceptance criterion."],
                blocking_decision_required=False,
            )
        )

    if any(rule.flagged_for_review for rule in report.business_rules):
        findings.append(
            GovernanceFinding(
                finding_id="GOV-003",
                category="data_quality",
                title="Flagged business rules affect data quality semantics",
                description="At least one upstream business rule is flagged for SME validation.",
                severity=Severity.HIGH,
                evidence_refs=[rule.source_ref for rule in report.business_rules if rule.flagged_for_review],
                recommendation="Capture SME decisions in the Migration Context before Architecture Agent sign-off.",
                assumptions=["Flagged rules may change target behavior."],
                blocking_decision_required=True,
            )
        )

    return GovernanceReviewOutput(
        findings=findings,
        summary=f"{len(findings)} governance and data quality findings identified.",
        blocking_finding_ids=[finding.finding_id for finding in findings if finding.blocking_decision_required],
    )


def estimate_sizing_cost(
    workload_profile: WorkloadProfileOutput,
    target_options: TargetOptionsRankedOutput,
) -> SizingCostEstimateOutput:
    """Create explicit sizing and cost assumptions for downstream validation."""

    peak_rows = workload_profile.peak_daily_rows
    if peak_rows == 0:
        assumptions = [
            SizingCostAssumption(
                assumption_id="SIZE-001",
                title="Peak-day sizing basis",
                value="unknown",
                rationale="Upstream schema inventory did not provide row-count estimates; zero is treated as missing, not real volume.",
                evidence_refs=["legacy_analysis_report.schema_inventory"],
                confidence=ConfidenceLevel.MEDIUM,
                blocking_decision_required=True,
            ),
            SizingCostAssumption(
                assumption_id="SIZE-002",
                title="SLA throughput pressure",
                value="unknown",
                rationale="SLA and runtime metrics are missing, so rows-per-SLA-minute cannot be trusted.",
                evidence_refs=["execution_metadata", "legacy_analysis_report.schema_inventory"],
                confidence=ConfidenceLevel.MEDIUM,
                blocking_decision_required=True,
            ),
        ]
    else:
        assumptions = [
            SizingCostAssumption(
                assumption_id="SIZE-001",
                title="Peak-day sizing basis",
                value=f"{peak_rows:,} rows/day",
                rationale="Peak volume drives capacity, SLA, and cost risk more than average volume.",
                evidence_refs=["legacy_analysis_report.schema_inventory"],
                confidence=ConfidenceLevel.HIGH,
                blocking_decision_required=False,
            ),
            SizingCostAssumption(
                assumption_id="SIZE-002",
                title="SLA throughput pressure",
                value=f"{workload_profile.sizing_inputs['peak_rows_per_sla_minute']:,.0f} rows per SLA minute",
                rationale="Architecture Agent should validate whether chosen compute and warehouse capacity can meet this pressure.",
                evidence_refs=["execution_metadata", "legacy_analysis_report.schema_inventory"],
                confidence=ConfidenceLevel.HIGH,
                blocking_decision_required=False,
            ),
        ]
    if workload_profile.backfill_horizon_months is None:
        assumptions.append(
            SizingCostAssumption(
                assumption_id="SIZE-003",
                title="Backfill horizon not fixed",
                value="unknown",
                rationale="Storage, compute, and parallel-run cost are sensitive to retained/backfilled months.",
                evidence_refs=["functional_spec_md#Open Questions for Business Review"],
                confidence=ConfidenceLevel.MEDIUM,
                blocking_decision_required=True,
            )
        )

    option_notes = {
        option.option_name: [
            f"Cost band: {coarse_monthly_cost_band(peak_rows, option.option_name)}.",
            f"Validate at least {workload_profile.sizing_inputs['parallelism_pressure_units']} parallelism pressure units.",
        ]
        for option in target_options.options
    }
    cost_caveats = [
        "Cost bands are directional only; use provider pricing APIs during Architecture Agent validation.",
        "Backfill, parallel run duration, retention, and regional data residency can materially change cost.",
    ]
    sizing_risk = Severity.HIGH if peak_rows >= 4_000_000_000 else Severity.MEDIUM
    return SizingCostEstimateOutput(
        assumptions=assumptions,
        option_sizing_notes=option_notes,
        cost_caveats=cost_caveats,
        sizing_risk_level=sizing_risk,
        requires_finops_review=sizing_risk is Severity.HIGH or any(item.blocking_decision_required for item in assumptions),
    )


def build_risk_redesign_register(
    business_rules: BusinessRuleSynthesisOutput,
    workload_profile: WorkloadProfileOutput,
    pattern_classification: PatternClassificationOutput,
    target_options: TargetOptionsRankedOutput,
    governance_review: GovernanceReviewOutput,
    sizing_cost: SizingCostEstimateOutput,
) -> RiskRedesignRegisterOutput:
    """Aggregate worker outputs into risk and redesign register."""

    risks: list[MigrationRisk] = []
    risk_idx = 1

    for finding in governance_review.findings:
        risks.append(
            MigrationRisk(
                risk_id=f"RISK-{risk_idx:03d}",
                category=finding.category if finding.category in {"compliance", "data_quality", "security"} else "operational",
                title=finding.title,
                description=finding.description,
                severity=finding.severity,
                likelihood="High" if finding.blocking_decision_required else "Medium",
                impact="Architecture may implement the wrong control or data semantics.",
                mitigation=finding.recommendation,
                redesign_recommendation=finding.recommendation,
                evidence_refs=finding.evidence_refs,
                assumptions=finding.assumptions,
                blocking_decision_required=finding.blocking_decision_required,
            )
        )
        risk_idx += 1

    for item in pattern_classification.classifications:
        if item.anti_patterns or item.blocking_decision_required:
            severity = Severity.HIGH if item.blocking_decision_required or item.estimated_effort == "XL" else Severity.MEDIUM
            risks.append(
                MigrationRisk(
                    risk_id=f"RISK-{risk_idx:03d}",
                    category="performance" if "row_by_row_iteration" in item.anti_patterns else "data_quality",
                    title=f"{item.step_id} requires redesign",
                    description=item.refactor_recommendation,
                    severity=severity,
                    likelihood="High",
                    impact="Direct migration may miss SLA or preserve undocumented behavior.",
                    mitigation="Treat as redesign input for Architecture and ETL Developer agents.",
                    redesign_recommendation=item.target_primitive,
                    evidence_refs=item.evidence_refs,
                    related_step_ids=[item.step_id],
                    assumptions=item.assumptions,
                    blocking_decision_required=item.blocking_decision_required,
                )
            )
            risk_idx += 1

    if workload_profile.peak_daily_rows >= 1_000_000_000:
        risks.append(
            MigrationRisk(
                risk_id=f"RISK-{risk_idx:03d}",
                category="performance",
                title="Peak transaction volume can dominate platform cost and SLA risk",
                description=f"Peak daily volume is {workload_profile.peak_daily_rows:,} rows.",
                severity=sizing_cost.sizing_risk_level,
                likelihood="High",
                impact="Under-sized target capacity can miss the daily close SLA.",
                mitigation="Architecture Agent must benchmark representative peak and backfill workloads.",
                redesign_recommendation="Favor distributed set processing and partitioning strategy validation.",
                evidence_refs=["legacy_analysis_report.schema_inventory", "execution_metadata"],
                assumptions=["Peak-day volume remains in scope."],
                blocking_decision_required=sizing_cost.requires_finops_review,
            )
        )
        risk_idx += 1

    if business_rules.rules_flagged_count:
        risks.append(
            MigrationRisk(
                risk_id=f"RISK-{risk_idx:03d}",
                category="business_continuity",
                title="Unresolved business rules can change target output",
                description=f"{business_rules.rules_flagged_count} business rules require SME validation.",
                severity=Severity.HIGH,
                likelihood="Medium",
                impact="Parallel run reconciliation may fail if migrated behavior diverges from intended business semantics.",
                mitigation="Resolve SME questions before final architecture sign-off.",
                redesign_recommendation="Make ambiguous rules explicit configuration or documented transformations.",
                evidence_refs=[ref for rule in business_rules.rules for ref in rule.evidence_refs if rule.flagged_for_review],
                related_rule_ids=[rule.rule_id for rule in business_rules.rules if rule.flagged_for_review],
                blocking_decision_required=True,
            )
        )

    high_count = sum(1 for risk in risks if risk.severity is Severity.HIGH)
    return RiskRedesignRegisterOutput(
        risks=risks,
        summary=f"{len(risks)} risks registered; {high_count} high severity.",
        high_severity_count=high_count,
        blocking_risk_ids=[risk.risk_id for risk in risks if risk.blocking_decision_required],
    )


def evaluate_brief_parts(
    target_options: TargetOptionsRankedOutput,
    risk_register: RiskRedesignRegisterOutput,
    governance_review: GovernanceReviewOutput,
    sizing_cost: SizingCostEstimateOutput,
) -> EvaluatorOutput:
    """Critic/evaluator checks before final assembly."""

    findings: list[EvaluatorFinding] = []
    criteria: list[AcceptanceCriterion] = []

    missing_evidence = []
    for option in target_options.options:
        if not option.evidence_refs:
            missing_evidence.append(option.option_name)
    for risk in risk_register.risks:
        if not risk.evidence_refs:
            missing_evidence.append(risk.risk_id)
    findings.append(
        EvaluatorFinding(
            check_name="evidence_coverage",
            passed=not missing_evidence,
            message="All major recommendations include evidence refs." if not missing_evidence else f"Missing evidence refs: {', '.join(missing_evidence)}",
            severity="info" if not missing_evidence else "error",
            target_node=None if not missing_evidence else "synthesizer",
        )
    )
    criteria.append(
        AcceptanceCriterion(
            criterion_id="AC-001",
            name="Evidence coverage",
            description="Every major recommendation and risk must include source evidence references.",
            passed=not missing_evidence,
            severity_on_fail="error",
            basis=["target_options.options[*].evidence_refs", "risk_redesign_register.risks[*].evidence_refs"],
        )
    )

    unknown_services = sorted(
        {
            service
            for option in target_options.options
            for service in option.services
            if service not in KNOWN_TARGET_SERVICES
        }
    )
    findings.append(
        EvaluatorFinding(
            check_name="hallucinated_target_services",
            passed=not unknown_services,
            message="All target services are in the structured service matrix." if not unknown_services else f"Unknown target services: {', '.join(unknown_services)}",
            severity="info" if not unknown_services else "error",
            target_node=None if not unknown_services else "target_option_mapper",
        )
    )
    criteria.append(
        AcceptanceCriterion(
            criterion_id="AC-002",
            name="Approved target services",
            description="Target services must exist in the structured service capability matrix.",
            passed=not unknown_services,
            severity_on_fail="error",
            basis=["TargetOption.services", "KNOWN_TARGET_SERVICES"],
        )
    )

    scope_text = " ".join(
        [target_options.mapping_note]
        + [option.rationale for option in target_options.options]
        + [risk.redesign_recommendation for risk in risk_register.risks]
    ).lower()
    scope_leaks = sorted(term for term in ARCHITECTURE_SCOPE_TERMS if term in scope_text)
    findings.append(
        EvaluatorFinding(
            check_name="architecture_boundary",
            passed=not scope_leaks,
            message="BA output stays at decision-brief scope." if not scope_leaks else f"Architecture-owned terms leaked into BA recommendations: {', '.join(scope_leaks)}",
            severity="info" if not scope_leaks else "warning",
            target_node="target_option_mapper" if scope_leaks else None,
        )
    )
    criteria.append(
        AcceptanceCriterion(
            criterion_id="AC-003",
            name="BA versus Architecture boundary",
            description="BA can rank and constrain options, but must not produce deployable topology, IAM, VPC, Terraform, or rollback plans.",
            passed=not scope_leaks,
            severity_on_fail="warning",
            basis=["target_options.mapping_note", "risk.redesign_recommendation", "ARCHITECTURE_SCOPE_TERMS"],
        )
    )

    sizing_ok = bool(sizing_cost.assumptions and sizing_cost.option_sizing_notes)
    findings.append(
        EvaluatorFinding(
            check_name="cost_sizing_plausibility",
            passed=sizing_ok,
            message="Sizing assumptions and option notes are present.",
            severity="info" if sizing_ok else "error",
        )
    )
    criteria.append(
        AcceptanceCriterion(
            criterion_id="AC-004",
            name="Sizing and cost plausibility",
            description="Sizing assumptions and per-option sizing notes must exist for Architecture and FinOps validation.",
            passed=sizing_ok,
            severity_on_fail="error",
            basis=["sizing_cost_assumptions.assumptions", "sizing_cost_assumptions.option_sizing_notes"],
        )
    )
    compliance_ok = not governance_review.blocking_finding_ids
    findings.append(
        EvaluatorFinding(
            check_name="compliance_gaps",
            passed=compliance_ok,
            message="No blocking compliance gaps." if not governance_review.blocking_finding_ids else f"Blocking governance findings: {', '.join(governance_review.blocking_finding_ids)}",
            severity="info" if not governance_review.blocking_finding_ids else "warning",
            target_node="governance_reviewer" if governance_review.blocking_finding_ids else None,
        )
    )
    criteria.append(
        AcceptanceCriterion(
            criterion_id="AC-005",
            name="Compliance and governance disposition",
            description="Blocking compliance findings must either be resolved or routed to HITL before downstream architecture finalization.",
            passed=compliance_ok,
            severity_on_fail="warning",
            basis=["governance_review.blocking_finding_ids", "hitl_gate.reasons"],
        )
    )

    return EvaluatorOutput(
        passed=not any(finding.severity == "error" and not finding.passed for finding in findings),
        findings=findings,
        acceptance_criteria=criteria,
    )


def decide_hitl_gate(
    input_contract: InputContractOutput,
    business_rules: BusinessRuleSynthesisOutput,
    governance_review: GovernanceReviewOutput,
    risk_register: RiskRedesignRegisterOutput,
    sizing_cost: SizingCostEstimateOutput,
) -> HITLGateOutput:
    """Require HITL only for blockers or material uncertainty."""

    reasons: list[str] = []
    reviewers: list[str] = []

    if not input_contract.target_config_present:
        reasons.append("Missing target_config; ranked alternatives require architecture owner confirmation.")
        reviewers.append("Architecture Owner")
    if business_rules.open_questions_for_sme:
        reasons.append("SME questions exist for flagged business rules.")
        reviewers.extend(["Business Owner", "Data Steward"])
    if governance_review.blocking_finding_ids:
        reasons.append("Governance findings require sign-off.")
        reviewers.extend(["Privacy Office", "Compliance Lead"])
    if risk_register.blocking_risk_ids:
        reasons.append("Blocking migration risks exist.")
        reviewers.append("Migration Lead")
    if sizing_cost.requires_finops_review:
        reasons.append("Sizing/cost assumptions require FinOps validation.")
        reviewers.append("FinOps")

    return HITLGateOutput(required=bool(reasons), reasons=_dedupe(reasons), reviewer_roles=_dedupe(reviewers))


def assemble_future_state_brief(
    *,
    run_id: str,
    bundle: AgentInputBundle,
    input_contract: InputContractOutput,
    business_rules: BusinessRuleSynthesisOutput,
    workload_profile: WorkloadProfileOutput,
    pattern_classification: PatternClassificationOutput,
    target_options: TargetOptionsRankedOutput,
    governance_review: GovernanceReviewOutput,
    sizing_cost: SizingCostEstimateOutput,
    risk_register: RiskRedesignRegisterOutput,
    evaluator: EvaluatorOutput,
    hitl_gate: HITLGateOutput,
) -> FutureStateDesignBrief:
    """Compose the final BA artifact for the Architecture Agent."""

    report = bundle.legacy_analysis_report
    open_questions = _dedupe(
        list(business_rules.open_questions_for_sme)
        + [
            risk.title
            for risk in risk_register.risks
            if risk.blocking_decision_required
        ]
        + [
            recommendation.title
            for recommendation in pattern_classification.recommendations
            if recommendation.blocking_decision_required
        ]
    )
    architecture_inputs = RecommendedArchitectureInputs(
        ranked_target_option_names=[option.option_name for option in target_options.options],
        architecture_decisions_needed=[
            "Choose the final target option and document tradeoffs.",
            "Define deployable environment topology, IAM, networking, and rollback outside the BA brief.",
        ],
        non_functional_constraints=[
            signal.recommendation
            for signal in workload_profile.scalability_constraints
        ],
        data_governance_requirements=[
            finding.recommendation
            for finding in governance_review.findings
            if finding.blocking_decision_required or finding.severity is Severity.HIGH
        ],
        sizing_assumptions_to_validate=[
            assumption.title + ": " + assumption.value
            for assumption in sizing_cost.assumptions
        ],
        out_of_scope_for_ba=[
            "Architecture diagrams",
            "IAM and VPC/network topology",
            "Terraform or Deployment Manager resources",
            "Rollback plan and deployment phase ownership",
        ],
    )
    return FutureStateDesignBrief(
        provenance=BriefProvenance(
            run_id=run_id,
            generated_at_utc=datetime.now(UTC),
            source_report_id=report.report_id,
            source_pipeline_id=report.pipeline_id,
        ),
        input_contract=input_contract,
        business_rules=business_rules,
        workload_profile=workload_profile,
        pattern_classification=pattern_classification,
        target_options_ranked=target_options,
        governance_review=governance_review,
        sizing_cost_assumptions=sizing_cost,
        risk_redesign_register=risk_register,
        open_questions_for_sme=open_questions,
        recommended_architecture_inputs=architecture_inputs,
        evaluator=evaluator,
        hitl_gate=hitl_gate,
    )


def _synthesize_rule(rule: BusinessRule, functional_spec_md: str) -> SynthesisedRule:
    description_lower = rule.description.lower()
    normalized_rule_id = rule.rule_id.upper().replace("_", "-")
    stakeholders = _stakeholders_for_rule(description_lower)
    open_questions: list[str] = []
    if rule.flagged_for_review:
        open_questions.append(f"Confirm intended behavior for {normalized_rule_id}: {rule.description}")
    if "currency" in description_lower and "configurable" in functional_spec_md.lower():
        open_questions.append("Should currency fallback be configurable per region or currency?")

    return SynthesisedRule(
        rule_id=normalized_rule_id,
        title=_title_from_description(rule.description),
        description=rule.description,
        rationale=_rationale_for_rule(description_lower),
        confidence=rule.confidence,
        flagged_for_review=rule.flagged_for_review,
        evidence_refs=[rule.source_ref],
        stakeholders=stakeholders,
        open_questions=open_questions,
        assumptions=["Upstream extracted business rule text is authoritative until SME review."],
        blocking_decision_required=rule.flagged_for_review,
    )


def _classify_step(step: TransformationStep) -> ClassifiedPattern:
    anti_patterns = [str(item.pattern.value if hasattr(item.pattern, "value") else item.pattern) for item in step.anti_patterns_detected]
    confidence = step.evidence.confidence
    primitive = {
        OperationType.EXTRACT: "Parallel batch ingestion to raw object storage",
        OperationType.LOAD: "Warehouse or lakehouse load operation",
        OperationType.FILTER: "Spark SQL filter",
        OperationType.AGGREGATE: "Spark SQL aggregate",
        OperationType.FILTER_AGGREGATE: "Spark SQL set-based transformation",
        OperationType.JOIN: "Distributed join with broadcast/shuffle strategy validation",
        OperationType.WINDOW: "PySpark window function",
        OperationType.MERGE: "Target-native MERGE/upsert primitive",
        OperationType.PIVOT: "Spark SQL pivot",
        OperationType.UNION: "Distributed UNION ALL",
        OperationType.CUSTOM: "Configuration-driven custom transformation",
    }.get(step.operation_type, "Target-specific transformation")

    effort: str = "M"
    blocking = False
    assumptions = ["Transformation evidence is taken from upstream reverse engineering."]
    if "row_by_row_iteration" in anti_patterns:
        effort = "XL"
    elif anti_patterns or step.operation_type is OperationType.CUSTOM:
        effort = "L"
    elif step.operation_type in {OperationType.EXTRACT, OperationType.FILTER, OperationType.LOAD}:
        effort = "S"
    if confidence is ConfidenceLevel.LOW or "dynamic_sql" in anti_patterns or "silent_null_drop" in anti_patterns:
        blocking = True
        assumptions.append("SME validation is required before preserving or changing this behavior.")

    return ClassifiedPattern(
        step_id=step.step_id,
        legacy_operation=step.operation_type,
        legacy_description=step.description,
        target_primitive=primitive,
        refactor_recommendation=_refactor_recommendation(step, anti_patterns, primitive),
        anti_patterns=anti_patterns,
        estimated_effort=cast("Literal['S', 'M', 'L', 'XL']", effort),
        evidence_refs=[step.evidence.source_ref],
        confidence=confidence,
        assumptions=assumptions,
        blocking_decision_required=blocking,
    )


def _refactor_recommendation(step: TransformationStep, anti_patterns: list[str], primitive: str) -> str:
    if "row_by_row_iteration" in anti_patterns:
        return "Replace row iteration with partition-aware PySpark joins and window functions."
    if "dynamic_sql" in anti_patterns:
        return "Convert dynamic SQL formulas into governed configuration rows with SME-approved tests."
    if "silent_null_drop" in anti_patterns:
        return "Make null handling explicit and observable with rejection metrics or documented filters."
    if "hardcoded_monthly_partition" in anti_patterns:
        return "Reassess partitioning against query patterns and target storage layout."
    return f"Implement as {primitive} while preserving documented business semantics."


def _apply_target_config_ranking(
    options: list[TargetOption],
    allowed: set[str],
    requested: str,
) -> list[TargetOption]:
    def score(option: TargetOption) -> int:
        text = f"{option.option_name} {option.platform_family}".lower()
        value = 0
        if requested and (requested in text or option.platform_family in requested):
            value += 100
        if allowed and (option.platform_family in allowed or any(item in text for item in allowed)):
            value += 50
        value += 10 - option.rank
        return value

    ranked = sorted(options, key=score, reverse=True)
    return [option.model_copy(update={"rank": idx}) for idx, option in enumerate(ranked, start=1)]


def _target_constraints(config: dict[str, Any]) -> list[str]:
    constraints = []
    for key in ("target_platform", "allowed_platforms", "cloud_provider", "region", "orchestrator"):
        if key in config:
            constraints.append(f"{key}={config[key]}")
    return constraints


def _backfill_horizon(bundle: AgentInputBundle) -> int | None:
    configured = bundle.target_config.get("backfill_horizon_months")
    if isinstance(configured, int) and configured > 0:
        return configured
    text = bundle.functional_spec_md.lower()
    if "36 months" in text:
        return 36
    if "24 months" in text:
        return 24
    if "18 months" in text:
        return 18
    return None


def _stakeholders_for_rule(description_lower: str) -> list[str]:
    stakeholders: list[str] = []
    if any(term in description_lower for term in ("revenue", "currency", "voided")):
        stakeholders.append("Finance Operations Lead")
    if "loyalty" in description_lower:
        stakeholders.append("Customer Data Office")
    if any(term in description_lower for term in ("pii", "email", "phone", "gdpr", "ccpa")):
        stakeholders.append("Privacy Office")
    return stakeholders or ["Business Owner"]


def _rationale_for_rule(description_lower: str) -> str:
    if "voided" in description_lower:
        return "Voided transactions must not overstate downstream financial metrics."
    if "currency" in description_lower:
        return "Consistent currency normalization is required for finance reconciliation."
    if "loyalty" in description_lower:
        return "Loyalty handling affects customer analytics completeness and campaign activation."
    if "pii" in description_lower or "email" in description_lower or "phone" in description_lower:
        return "Personal data handling must satisfy privacy and access-control obligations."
    return "Rule affects target-state business semantics and reconciliation."


def _title_from_description(description: str) -> str:
    title = description.strip().rstrip(".")
    return title[:77] + "..." if len(title) > 80 else title


def _extract_functional_open_questions(functional_spec_md: str) -> list[str]:
    questions: list[str] = []
    for raw_line in functional_spec_md.splitlines():
        line = raw_line.strip().lstrip("|").strip()
        if not line.startswith("Q") or "?" not in line:
            continue
        parts = [part.strip() for part in line.split("|") if part.strip()]
        if len(parts) >= 2 and parts[0].startswith("Q"):
            questions.append(parts[1])
    return questions


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _dedupe(values: Any) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result
