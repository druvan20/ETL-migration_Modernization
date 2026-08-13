from __future__ import annotations

from app.Agents.etl_developer_agent.contract_validator import validate_build_contract
from tests.fixtures.sample_agent5_contracts import sample_build_contract, sample_pipeline


def _failed_check_names(contract):
    return {result.check_name for result in validate_build_contract(contract) if result.status == "FAIL"}


def test_contract_validator_accepts_valid_build_contract() -> None:
    results = validate_build_contract(sample_build_contract())

    assert results
    assert not [result for result in results if result.status == "FAIL"]


def test_contract_validator_fails_missing_required_mappings() -> None:
    bad_pipeline = sample_pipeline(
        migration_ir={
            "sources": [{"source": "claims_src", "columns": [{"name": "CLAIM_ID"}]}],
            "targets": [{"name": "claims_curated", "columns": [{"name": "CLAIM_ID"}]}],
            "operations": [
                {"type": "read", "source": "claims_src"},
                {"type": "filter", "condition": {"column": "MISSING_STATUS", "operator": "=", "value": "PAID"}},
                {"type": "write", "target": "claims_curated"},
            ],
        }
    )

    assert "contract_column_lineage_reachability" in _failed_check_names(sample_build_contract(pipelines=[bad_pipeline]))


def test_contract_validator_fails_invalid_target_columns() -> None:
    bad_pipeline = sample_pipeline(
        migration_ir={
            "sources": [{"source": "claims_src", "columns": [{"name": "CLAIM_ID"}]}],
            "targets": [{"name": "claims_curated", "columns": [{"name": "UNPRODUCED_AMOUNT"}]}],
            "operations": [{"type": "read", "source": "claims_src"}, {"type": "write", "target": "claims_curated"}],
        }
    )

    assert "contract_target_schema_consistency" in _failed_check_names(sample_build_contract(pipelines=[bad_pipeline]))
