"""Versioned reference knowledge base for BA agent RAG."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


KnowledgeCategory = Literal[
    "anti_pattern",
    "service_capability",
    "sizing_heuristic",
    "historical_migration",
]


class KnowledgeDocument(BaseModel):
    """One retrievable knowledge-base document."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    category: KnowledgeCategory
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    source: str = "ba_agent_local_kb_v1"
    version: str = "1.0.0"
    priority: int = Field(default=1, ge=1, le=5)


LOCAL_KB_DOCUMENTS: list[KnowledgeDocument] = [
    KnowledgeDocument(
        doc_id="ap_row_iteration",
        category="anti_pattern",
        title="Row-by-row processing at billion-row scale",
        body=(
            "Row-by-row loops such as pandas.iterrows, cursors, and per-record API calls "
            "must be redesigned into distributed joins, aggregations, or Spark window "
            "functions. Direct migration usually misses SLA and increases operational risk."
        ),
        tags=["row_by_row_iteration", "pandas", "spark", "performance"],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="ap_dynamic_sql",
        category="anti_pattern",
        title="Dynamic SQL with runtime formulas",
        body=(
            "Dynamic SQL formulas should be externalized to governed configuration tables "
            "or rule engines with testable rule versions. Low-confidence branches require "
            "SME validation before target code generation."
        ),
        tags=["dynamic_sql", "rules", "sme_review"],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="ap_silent_null_drop",
        category="anti_pattern",
        title="Silent null filtering",
        body=(
            "Silent null drops should become explicit data-quality rules with rejection "
            "counts, lineage, and business approval. Undocumented filters can break "
            "parallel-run reconciliation."
        ),
        tags=["silent_null_drop", "data_quality", "reconciliation"],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_dataproc_bigquery",
        category="service_capability",
        title="GCP core data processing and serving stack",
        body=(
            "Dataproc and Managed Service for Apache Spark fit Spark and PySpark "
            "transformation workloads; BigQuery fits curated serving, dimensional marts, "
            "SQL analytics, and reservation-based warehouse capacity; Cloud Storage stores "
            "raw, staged, and processed zones. Validate Spark execution mode, BigQuery slots, "
            "storage layout, region, and data residency during architecture."
        ),
        tags=[
            "gcp",
            "dataproc",
            "managed_spark",
            "bigquery",
            "cloud_storage",
            "gcs",
            "pyspark",
            "warehouse",
        ],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_orchestration_integration",
        category="service_capability",
        title="GCP orchestration, integration, and pipeline scheduling services",
        body=(
            "Cloud Composer or Managed Service for Apache Airflow fits DAG orchestration; "
            "Dataform fits SQL transformation workflow management in BigQuery; BigQuery "
            "Data Transfer Service, Datastream, Cloud Data Fusion, Application Integration, "
            "Integration Connectors, Cloud Scheduler, and Workflows are candidates when "
            "the migration needs managed ingestion, SaaS integration, event scheduling, "
            "or cross-service orchestration. BA should flag these as Architecture Agent "
            "evaluation inputs, not final topology choices."
        ),
        tags=[
            "gcp",
            "composer",
            "airflow",
            "dataform",
            "bq_transfer",
            "datastream",
            "data_fusion",
            "application_integration",
            "integration_connectors",
            "cloud_scheduler",
            "workflows",
            "orchestration",
        ],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_streaming_processing",
        category="service_capability",
        title="GCP streaming and event data processing services",
        body=(
            "Dataflow fits Apache Beam batch and streaming pipelines, Pub/Sub fits "
            "event ingestion and fan-out, and managed Kafka can be considered for Kafka "
            "compatibility requirements. These services are candidates when upstream "
            "analysis shows near-real-time ingestion, event-driven feeds, CDC, or "
            "streaming enrichment; otherwise they should remain advisory."
        ),
        tags=[
            "gcp",
            "dataflow",
            "apache_beam",
            "pubsub",
            "kafka",
            "streaming",
            "cdc",
            "events",
        ],
        priority=4,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_governance_security",
        category="service_capability",
        title="GCP data governance, privacy, and security controls",
        body=(
            "Dataplex, Knowledge Catalog, and Data Catalog support data governance, "
            "metadata, and discovery decisions; Sensitive Data Protection supports PII "
            "discovery, inspection, and de-identification; IAM, Secret Manager, Cloud KMS, "
            "VPC Service Controls, Organization Policy, Cloud Asset Inventory, and Cloud "
            "Audit Logs are common controls for access, secrets, encryption, perimeter, "
            "policy, asset, and audit requirements. BA should surface these controls when "
            "PII, privacy, lineage, audit, or compliance blockers appear."
        ),
        tags=[
            "gcp",
            "dataplex",
            "knowledge_catalog",
            "data_catalog",
            "sensitive_data_protection",
            "dlp",
            "iam",
            "secret_manager",
            "cloud_kms",
            "vpc_service_controls",
            "organization_policy",
            "cloud_asset_inventory",
            "cloud_audit_logs",
            "pii",
            "governance",
            "security",
        ],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_observability_devops",
        category="service_capability",
        title="GCP observability, operations, and delivery controls",
        body=(
            "Cloud Monitoring, Cloud Logging, Cloud Trace, Error Reporting, Cloud Build, "
            "Artifact Registry, and Cloud Deploy are candidates for production operations "
            "and delivery. BA should recommend that Architecture Agent validate monitoring, "
            "logging, alerting, build artifacts, promotion gates, and deployment ownership "
            "for the selected stack."
        ),
        tags=[
            "gcp",
            "cloud_monitoring",
            "cloud_logging",
            "cloud_trace",
            "error_reporting",
            "cloud_build",
            "artifact_registry",
            "cloud_deploy",
            "observability",
            "cicd",
            "operations",
        ],
        priority=4,
    ),
    KnowledgeDocument(
        doc_id="svc_gcp_app_modernization",
        category="service_capability",
        title="GCP application and API modernization adjuncts",
        body=(
            "Cloud Run, Cloud Run functions, API Gateway, Apigee, GKE, Cloud SQL, and "
            "Memorystore are not default data-migration choices, but they become relevant "
            "when the legacy workload includes APIs, UI-backed services, application state, "
            "authentication flows, low-latency serving, or operational sidecars. BA should "
            "flag these as scope signals for Architecture Agent rather than selecting them."
        ),
        tags=[
            "gcp",
            "cloud_run",
            "cloud_run_functions",
            "api_gateway",
            "apigee",
            "gke",
            "cloud_sql",
            "memorystore",
            "api",
            "application_modernization",
        ],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="svc_databricks_delta",
        category="service_capability",
        title="Databricks, Delta Lake, Workflows, and Unity Catalog",
        body=(
            "Databricks is a strong fit for Spark-heavy redesign, Delta MERGE semantics, "
            "and lakehouse governance. Confirm enterprise cloud, workspace topology, and "
            "Unity Catalog policies before final architecture."
        ),
        tags=["databricks", "delta", "spark", "merge", "unity_catalog"],
        priority=4,
    ),
    KnowledgeDocument(
        doc_id="svc_snowflake_snowpark",
        category="service_capability",
        title="Snowflake, Snowpark, Snowpipe, and external orchestration",
        body=(
            "Snowflake is viable for warehouse-centric analytics and governed SQL workloads. "
            "For PySpark-first generation, confirm whether Snowpark or external Spark will "
            "host transformation logic."
        ),
        tags=["snowflake", "snowpark", "warehouse", "orchestration"],
        priority=4,
    ),
    KnowledgeDocument(
        doc_id="size_peak_day",
        category="sizing_heuristic",
        title="Peak-day sizing heuristic",
        body=(
            "Use peak rows per SLA minute, not average daily volume, as the first sizing "
            "pressure signal. Seasonal peaks and backfills should trigger FinOps and "
            "performance benchmark review."
        ),
        tags=["sizing", "sla", "finops", "peak_volume"],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="hist_retail_transaction_migration",
        category="historical_migration",
        title="Retail transaction migration lessons",
        body=(
            "Prior retail transaction migrations succeeded when PII controls, currency "
            "conversion rules, loyalty exclusions, and parallel-run reconciliation thresholds "
            "were resolved before architecture sign-off."
        ),
        tags=["retail", "transactions", "pii", "currency", "parallel_run"],
        priority=4,
    ),
    KnowledgeDocument(
        doc_id="gov_pii_controls",
        category="service_capability",
        title="PII controls for target-state data platforms",
        body=(
            "PII handling should be decided before architecture sign-off. Common controls "
            "include column masking, role-based access, tokenization, retention policies, "
            "and right-to-erasure propagation."
        ),
        tags=["pii", "gdpr", "ccpa", "masking", "access_control", "governance"],
        priority=5,
    ),
    KnowledgeDocument(
        doc_id="size_backfill_parallel_run",
        category="sizing_heuristic",
        title="Backfill and parallel-run sizing heuristic",
        body=(
            "Backfill horizon and parallel-run duration can dominate temporary compute and "
            "storage cost. A future-state brief should call out unknown horizons and route "
            "them to FinOps and architecture validation."
        ),
        tags=["backfill", "parallel_run", "cost", "finops", "storage"],
        priority=4,
    ),
]
