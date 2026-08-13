from __future__ import annotations

from pathlib import Path

from app.Agents.etl_developer_agent.generators import build_template_bundle, generate_all_artifacts
from tests.fixtures.sample_agent5_contracts import sample_build_contract, sample_run_paths


def test_generators_build_template_bundle_without_openai() -> None:
    bundle = build_template_bundle(sample_build_contract())

    assert "def build_spark" in bundle.pyspark_job
    assert "DAG" in bundle.airflow_dag
    assert "google_dataproc_cluster" in bundle.terraform_main
    assert "spark_session" in bundle.pytest_tests


def test_generators_write_pyspark_dag_terraform_pytest_and_readme(tmp_path: Path) -> None:
    paths = sample_run_paths(tmp_path)
    contract = sample_build_contract(output_root=paths.output_dir)

    artifacts = generate_all_artifacts(contract, paths)

    artifact_types = {artifact.artifact_type for artifact in artifacts}
    assert {"pyspark_job", "airflow_dag", "terraform_main", "terraform_variables", "pytest_scaffold", "developer_notes"}.issubset(artifact_types)
    assert (paths.pyspark_dir / "claims_pipeline_job.py").is_file()
    assert (paths.dags_dir / "claims_pipeline_dag.py").is_file()
    assert (paths.terraform_dir / "main.tf").is_file()
    assert (paths.terraform_dir / "variables.tf").is_file()
    assert (paths.tests_dir / "test_claims_pipeline_transformations.py").is_file()
    assert (paths.docs_readme_dir / "agent5_developer_notes.md").is_file()


def test_generators_expand_multi_pipeline_artifacts(tmp_path: Path) -> None:
    paths = sample_run_paths(tmp_path)
    contract = sample_build_contract(
        output_root=paths.output_dir,
        pipelines=[
            {"pipeline_id": "claims_a", "target_outputs": ["claims_a"], "migration_ir": {}},
            {"pipeline_id": "claims_b", "target_outputs": ["claims_b"], "migration_ir": {}},
        ],
    )

    generate_all_artifacts(contract, paths)

    assert (paths.pyspark_dir / "claims_a_job.py").is_file()
    assert (paths.pyspark_dir / "claims_b_job.py").is_file()
    assert (paths.dags_dir / "claims_a_dag.py").is_file()
    assert (paths.tests_dir / "test_claims_b_transformations.py").is_file()