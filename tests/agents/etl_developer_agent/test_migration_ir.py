from __future__ import annotations

from app.Agents.etl_developer_agent.migration_ir import build_pipeline_migration_ir, ir_semantic_operations


def test_migration_ir_builds_source_and_target_tables() -> None:
    ir = build_pipeline_migration_ir(
        pipeline_id="claims_pipeline",
        source_job_name="legacy_claims_job",
        pipeline_name="Claims Pipeline",
        target_outputs=["claims_curated"],
        implementation_note="Filter paid claims.",
        acceptance_criteria=["Only paid claims are published."],
        transformations=[{"source_tables": ["claims_src"], "source_columns": ["CLAIM_ID", "STATUS"]}],
        quality_rules=[],
        migration_actions=[],
        source_inventory=[{"name": "claims_src"}],
        schema_definitions=[],
    )

    assert ir["sources"][0]["source"] == "claims_src"
    assert ir["targets"][0]["name"] == "claims_curated"
    assert {column["name"] for column in ir["sources"][0]["columns"]} >= {"CLAIM_ID", "STATUS"}


def test_migration_ir_extracts_transformations_and_column_lineage() -> None:
    ir = build_pipeline_migration_ir(
        pipeline_id="claims_pipeline",
        source_job_name="legacy_claims_job",
        pipeline_name="Claims Pipeline",
        target_outputs=["claims_curated"],
        implementation_note="Filter STATUS = PAID and sum AMOUNT by CLAIM_ID.",
        acceptance_criteria=["Target output has sum_AMOUNT by CLAIM_ID."],
        transformations=[{"source_tables": ["claims_src"], "source_columns": ["CLAIM_ID", "STATUS", "AMOUNT"]}],
        quality_rules=[],
        migration_actions=["Reconcile record_count and checksum."],
        source_inventory=[{"name": "claims_src"}],
        schema_definitions=[],
    )

    operation_types = {operation["type"] for operation in ir["operations"]}
    assert "filter" in operation_types
    assert ir_semantic_operations(ir)
    assert ir["reconciliation_metrics"]


def test_migration_ir_adds_join_when_join_evidence_exists() -> None:
    ir = build_pipeline_migration_ir(
        pipeline_id="customer_join_pipeline",
        source_job_name="legacy_customer_join_job",
        pipeline_name="Customer Join Pipeline",
        target_outputs=["customer_join_curated"],
        implementation_note="Join CustomerId1 to CustomerId and produce matched customer rows.",
        acceptance_criteria=[],
        transformations=[
            {"source_tables": ["customer_left"], "source_columns": ["CustomerId1", "Balance"]},
            {"source_tables": ["customer_right"], "source_columns": ["CustomerId", "Region"]},
        ],
        quality_rules=[],
        migration_actions=[],
        source_inventory=[{"name": "customer_left"}, {"name": "customer_right"}],
        schema_definitions=[],
    )

    joins = [operation for operation in ir["operations"] if operation["type"] == "join"]
    assert joins
    assert joins[0]["conditions"][0]["left_column"] == "CustomerId1"


def test_migration_ir_supports_multi_pipeline_inputs() -> None:
    outputs = []
    for pipeline_id, target in [("claims_pipeline", "claims_curated"), ("policy_pipeline", "policy_curated")]:
        outputs.append(
            build_pipeline_migration_ir(
                pipeline_id=pipeline_id,
                source_job_name=pipeline_id,
                pipeline_name=pipeline_id.replace("_", " ").title(),
                target_outputs=[target],
                implementation_note="Filter active records.",
                acceptance_criteria=[],
                transformations=[{"source_tables": [pipeline_id], "source_columns": ["ID", "STATUS"]}],
                quality_rules=[],
                migration_actions=[],
                source_inventory=[{"name": pipeline_id}],
                schema_definitions=[],
            )
        )

    assert [ir["pipeline_id"] for ir in outputs] == ["claims_pipeline", "policy_pipeline"]
    assert [ir["targets"][0]["name"] for ir in outputs] == ["claims_curated", "policy_curated"]