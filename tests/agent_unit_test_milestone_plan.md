# Agent Unit Test Milestone Plan

## Goal

Create a ticket-wise unit testing plan for all agents under `app/Agents`, with a clean test folder structure under the root `tests/` directory.

The main testing goal is to cover each agent independently first, then add contract and integration smoke tests across agents.

## Recommended Test Folder Structure

```text
tests/
  conftest.py

  fixtures/
    __init__.py
    global_state_factory.py
    sample_artifacts.py
    sample_agent1_reports.py
    sample_agent2_specs.py
    sample_agent3_briefs.py
    sample_agent4_outputs.py
    sample_agent5_contracts.py

  helpers/
    __init__.py
    assertions.py
    fake_llm.py
    fake_graph.py
    filesystem.py

  agents/
    analyse_code_agent/
      test_agent_adapter.py
      test_graph_builder.py
      test_ingestion.py
      test_routing.py
      test_parsers.py
      test_confidence_gate.py

    document_code_agent/
      test_agent_adapter.py
      test_graph_routing.py
      test_node1_validation.py
      test_node2_technical_spec.py
      test_node3_functional_spec.py
      test_node4_cross_validation.py
      test_node5_versioned_output.py

    business_analysis_agent/
      test_agent_adapter.py
      test_input_loaders.py
      test_workflow.py
      test_artifacts.py
      test_hitl.py

    architecture_agent/
      test_agent_adapter.py
      test_graph_builder.py
      test_load_inputs.py
      test_generation_nodes.py
      test_critique_and_hitl_routes.py
      test_persist_artifacts.py
      test_update_global_state.py

    etl_developer_agent/
      test_agent_adapter.py
      test_runner.py
      test_graph.py
      test_contract_validator.py
      test_migration_ir.py
      test_generators.py
      test_quality_gate.py
      test_status_store.py

    orchestrator/
      test_graph.py
      test_nodes.py
      test_routing.py
      test_gates.py
      test_persistence.py
      test_state_validation.py
      test_open_questions.py

  integration/
    test_agent1_to_agent2_contract.py
    test_agent2_to_agent3_contract.py
    test_agent3_to_agent4_contract.py
    test_agent4_to_agent5_contract.py
    test_orchestrator_smoke.py
```

## Testing Principles

- Keep unit tests focused on one module or one behavior.
- Mock external LLM calls, LangGraph execution where needed, network calls, and heavy filesystem operations.
- Use `tmp_path` for file-based tests.
- Keep reusable sample state and artifact builders in `tests/fixtures`.
- Keep fake LLM clients, fake graphs, and custom assertions in `tests/helpers`.
- Add integration tests only after unit coverage exists for the participating agents.
- Do not mix new tests into agent package folders unless there is a strong reason. Prefer root `tests/agents/...` for new tests.

## Milestone 0: Test Foundation

### Ticket 0.1: Add shared root test config

Create `tests/conftest.py`.

Coverage:
- Common imports and path setup if required.
- Shared `tmp_path` workspace helpers.
- Environment cleanup fixtures for LLM-related environment variables.

### Ticket 0.2: Add global state factory

Create `tests/fixtures/global_state_factory.py`.

Coverage:
- Build valid `MMISGlobalState` objects.
- Support overrides for refs, workspace path, run id, gate status, and target config.

### Ticket 0.3: Add common fake helpers

Create:
- `tests/helpers/fake_llm.py`
- `tests/helpers/fake_graph.py`
- `tests/helpers/filesystem.py`
- `tests/helpers/assertions.py`

Coverage:
- Fake LLM outputs.
- Fake compiled graph objects with `invoke` and `ainvoke`.
- Temporary artifact writers.
- Assertions for state refs and artifact manifests.

### Ticket 0.4: Normalize test ownership

Decision:
- Leave existing package-local tests in place for now.
- Put all new tests under root `tests/agents/...`.
- Move old tests only in a later cleanup ticket if needed.

## Milestone 1: Orchestrator Unit Tests

Focus modules:
- `app/Agents/orchestrator/graph.py`
- `app/Agents/orchestrator/routing.py`
- `app/Agents/orchestrator/nodes.py`
- `app/Agents/orchestrator/gates.py`
- `app/Agents/orchestrator/persistence.py`
- `app/Agents/orchestrator/state_validation.py`

### Ticket 1.1: Graph structure tests

Create `tests/agents/orchestrator/test_graph.py`.

Coverage:
- Expected graph node names.
- Default entry node is Agent 1.
- Custom entry node resolution.
- Static happy-path edges.

### Ticket 1.2: Routing tests

Create `tests/agents/orchestrator/test_routing.py`.

Coverage:
- Route after Agent 1.
- Route after Agent 2.
- Route after human gateway.
- Route after Agent 3.
- Route after macro review gateway.
- Route after Agent 4.
- Route after Agent 5.
- Failure and completed routes.

### Ticket 1.3: Gate tests

Create `tests/agents/orchestrator/test_gates.py`.

Coverage:
- Gate creation.
- Gate approval.
- Gate rejection.
- Pending review state.
- Macro review behavior.

### Ticket 1.4: Persistence tests

Create `tests/agents/orchestrator/test_persistence.py`.

Coverage:
- Save state.
- Load state.
- Missing state handling.
- Corrupt or invalid state handling.

### Ticket 1.5: Node wrapper tests

Create `tests/agents/orchestrator/test_nodes.py`.

Coverage:
- Agent node success path.
- Agent node failure path.
- Completed node.
- Failed node.
- Human gateway behavior.
- Macro review gateway behavior.

## Milestone 2: Agent 1 Unit Tests

Focus modules:
- `app/Agents/analyse_code_agent/agent.py`
- ingestion stages
- routing stages
- extraction parsers
- semantic and confidence modules

### Ticket 2.1: Agent adapter state parsing

Create `tests/agents/analyse_code_agent/test_agent_adapter.py`.

Coverage:
- `_source_config_from_global_state`.
- Rework instruction injection.
- `_agent_workspace_root`.
- Missing `workspace_path` error.

### Ticket 2.2: Analysis gate tests

Create `tests/agents/analyse_code_agent/test_confidence_gate.py`.

Coverage:
- Accepted high-confidence report.
- Pending review for low coverage.
- Pending review for low confidence tier.
- Semantic review backlog item messages.

### Ticket 2.3: Ingestion tests

Create `tests/agents/analyse_code_agent/test_ingestion.py`.

Coverage:
- Local source connector.
- Manifest building.
- File discovery.
- File classification.
- Integrity validation.

### Ticket 2.4: Parser tests

Create `tests/agents/analyse_code_agent/test_parsers.py`.

Coverage:
- SQL parser.
- Informatica parser.
- Shell parser.
- JSON parser.
- XML parser.
- COBOL and copybook parser.
- Properties parser.

### Ticket 2.5: Graph builder tests

Create `tests/agents/analyse_code_agent/test_graph_builder.py`.

Coverage:
- Graph builds successfully.
- Expected stages are wired.
- Error state propagation.

### Ticket 2.6: Adapter execution test

Add to `test_agent_adapter.py`.

Coverage:
- Mock `_get_graph().ainvoke()`.
- Verify `manifest_ref` and `analysis_report_ref` are updated.
- Verify missing report raises runtime error.

## Milestone 3: Agent 2 Unit Tests

Focus modules:
- `app/Agents/document_code_agent/agent.py`
- node modules
- renderers
- schemas

### Ticket 3.1: Graph route tests

Create `tests/agents/document_code_agent/test_graph_routing.py`.

Coverage:
- `_route_after_node4` returns `node5` when no patch targets.
- Routes to `node2a` for technical spec patches.
- Routes to `node3a` for functional spec patches.
- Unknown patch targets fall through to `node5`.

### Ticket 3.2: Node 1 validation tests

Create `tests/agents/document_code_agent/test_node1_validation.py`.

Coverage:
- Valid analysis package.
- Missing required fields.
- Malformed report.
- Legacy report normalization.

### Ticket 3.3: Technical spec tests

Create `tests/agents/document_code_agent/test_node2_technical_spec.py`.

Coverage:
- Deterministic technical spec fields.
- LLM enhancement mocked.
- Null safety.
- Traceability fields.

### Ticket 3.4: Functional spec tests

Create `tests/agents/document_code_agent/test_node3_functional_spec.py`.

Coverage:
- Sequential functional spec generation.
- Parallel enrichment mocked.
- Business rules.
- Acceptance criteria.

### Ticket 3.5: Cross-validation tests

Create `tests/agents/document_code_agent/test_node4_cross_validation.py`.

Coverage:
- No issues path.
- Patch target generation.
- Patch retry exhaustion.
- Recovery after patch.

### Ticket 3.6: Versioned output tests

Create `tests/agents/document_code_agent/test_node5_versioned_output.py`.

Coverage:
- Writes technical spec.
- Writes functional spec.
- Writes metadata sidecar.
- Writes checkpoint and trace data.

### Ticket 3.7: Agent adapter tests

Create `tests/agents/document_code_agent/test_agent_adapter.py`.

Coverage:
- Missing `analysis_report_ref`.
- Missing `workspace_path`.
- Missing analysis report file.
- Mock `run_document_code_agent`.
- Verify `technical_spec_ref`, `functional_spec_ref`, and `metadata_sidecar_ref`.

## Milestone 4: Agent 3 Unit Tests

Focus modules:
- `app/Agents/business_analysis_agent/agent.py`
- loaders
- workflow
- artifact persistence
- HITL

### Ticket 4.1: Adapter validation tests

Create `tests/agents/business_analysis_agent/test_agent_adapter.py`.

Coverage:
- Missing `analysis_report_ref`.
- Missing `technical_spec_ref`.
- Missing `functional_spec_ref`.
- Missing `workspace_path`.
- Missing input files.

### Ticket 4.2: Target config tests

Add to `test_agent_adapter.py`.

Coverage:
- `_agent_target_config`.
- Rework instruction injection.
- Existing target config preserved.

### Ticket 4.3: Versioned output directory tests

Add to `test_agent_adapter.py`.

Coverage:
- Creates `v1`.
- Creates `v2` when `v1` exists.
- Uses run-specific output path.

### Ticket 4.4: Input loader tests

Create `tests/agents/business_analysis_agent/test_input_loaders.py`.

Coverage:
- Valid bundle loading.
- Missing documents.
- Invalid JSON.
- Schema normalization.

### Ticket 4.5: Workflow tests

Create `tests/agents/business_analysis_agent/test_workflow.py`.

Coverage:
- Successful workflow state.
- Workflow errors raise `BusinessAnalysisExecutionError`.
- LangGraph-enabled execution path.
- Non-persistent or mocked persistence behavior.

### Ticket 4.6: Artifact tests

Create `tests/agents/business_analysis_agent/test_artifacts.py`.

Coverage:
- Future-state brief JSON artifact.
- Markdown/report artifacts if present.
- Artifact refs returned in workflow state.

## Milestone 5: Agent 4 Unit Tests

Focus modules:
- `app/Agents/architecture_agent/agent.py`
- `app/Agents/architecture_agent/graph.py`
- node modules
- artifact persistence

### Ticket 5.1: Adapter validation tests

Create `tests/agents/architecture_agent/test_agent_adapter.py`.

Coverage:
- Required input refs.
- Required workspace path.
- JSON ref conversion.
- Owned ref fields only are updated.

### Ticket 5.2: LLM environment tests

Add to `test_agent_adapter.py`.

Coverage:
- LLM enabled by default.
- `AGENT4_ENABLE_LLM_GENERATION=false` disables LLM.
- Truthy values enable LLM.

### Ticket 5.3: Graph builder tests

Create `tests/agents/architecture_agent/test_graph_builder.py`.

Coverage:
- Expected graph nodes.
- Expected route points.
- Selected section regeneration.
- Graph compiles with mocked dependencies if needed.

### Ticket 5.4: Load input tests

Create `tests/agents/architecture_agent/test_load_inputs.py`.

Coverage:
- Required refs read correctly.
- Missing refs fail clearly.
- Manifest loading.
- Agent 2 specs and Agent 3 brief normalization.

### Ticket 5.5: Generation node tests

Create `tests/agents/architecture_agent/test_generation_nodes.py`.

Coverage:
- Blueprint generation.
- Phased plan generation.
- Environment topology generation.
- Implementation readiness generation.
- Diagram generation.
- Safety generation.
- Build spec generation.
- LLM calls mocked.

### Ticket 5.6: Critique and HITL route tests

Create `tests/agents/architecture_agent/test_critique_and_hitl_routes.py`.

Coverage:
- Critique approved route.
- Critique rejected route.
- HITL approved route.
- HITL rejected route.
- HITL paused route.
- Review payload validation.

### Ticket 5.7: Artifact persistence tests

Create `tests/agents/architecture_agent/test_persist_artifacts.py`.

Coverage:
- Review package manifest.
- Final artifacts manifest.
- ADRs.
- Architecture diagram refs.
- Build spec refs.

### Ticket 5.8: Global state update tests

Create `tests/agents/architecture_agent/test_update_global_state.py`.

Coverage:
- Final refs copied to global state.
- Failure appended correctly.
- Review history preserved.

## Milestone 6: Agent 5 Unit Tests

Focus modules:
- `app/Agents/etl_developer_agent/orchestrator_adapter.py`
- `app/Agents/etl_developer_agent/runner.py`
- graph
- validators
- generators
- migration IR

### Ticket 6.1: Agent 5 adapter required refs

Create `tests/agents/etl_developer_agent/test_agent_adapter.py`.

Coverage:
- Missing `build_spec_ref`.
- Missing `migration_plan_ref`.
- Optional refs included when present.
- Workspace fallback behavior.

### Ticket 6.2: Handoff file tests

Add to `test_agent_adapter.py`.

Coverage:
- Handoff file includes required refs.
- Handoff file includes optional upstream refs.
- Refs are serialized in expected shape.

### Ticket 6.3: Publish delivery output tests

Add to `test_agent_adapter.py`.

Coverage:
- Copies `dags`.
- Copies `pyspark`.
- Copies `terraform`.
- Copies generated `tests`.
- Copies `manifest`.
- Copies docs and Agent 5 context.
- Rewrites manifest refs from staging output to workspace output.

### Ticket 6.4: Quality gate behavior tests

Add to `test_agent_adapter.py`.

Coverage:
- Published result returns updated `final_artifacts_ref`.
- Failed quality gate returns updated state when manifest exists.
- Failed quality gate raises when manifest is missing.

### Ticket 6.5: Runner tests

Create `tests/agents/etl_developer_agent/test_runner.py`.

Coverage:
- `run()` delegates to Agent 5 graph.
- `repair()` delegates to repair graph.
- Legacy run paths if still used.
- Status callback receives expected stages.

### Ticket 6.6: Graph tests

Create `tests/agents/etl_developer_agent/test_graph.py`.

Coverage:
- Expected graph nodes.
- Input validation path.
- Generation path.
- Repair path.
- Validation path.

### Ticket 6.7: Contract validator tests

Create `tests/agents/etl_developer_agent/test_contract_validator.py`.

Coverage:
- Valid build contract.
- Missing required mappings.
- Invalid target columns.
- Invalid schedule.
- Invalid deployment config.

### Ticket 6.8: Migration IR tests

Create `tests/agents/etl_developer_agent/test_migration_ir.py`.

Coverage:
- Source tables.
- Target tables.
- Transformations.
- Joins.
- Column lineage.
- Multi-pipeline input.

### Ticket 6.9: Generator tests

Create `tests/agents/etl_developer_agent/test_generators.py`.

Coverage:
- PySpark artifact generation.
- DAG generation.
- Terraform generation.
- Pytest generation.
- README and manifest generation.
- No real OpenAI calls.

### Ticket 6.10: Quality gate tests

Create `tests/agents/etl_developer_agent/test_quality_gate.py`.

Coverage:
- Passing validation results.
- Blocking failures.
- Placeholder values.
- Invalid imports.
- Missing generated tests.
- Manifest ref validation.

### Ticket 6.11: Status store tests

Create `tests/agents/etl_developer_agent/test_status_store.py`.

Coverage:
- Status creation.
- Status update.
- Status read.
- Missing status handling.

## Milestone 7: Contract and Integration Smoke Tests

These are not full end-to-end tests. They should be lightweight contract tests using small fixture files and mocked heavy calls.

### Ticket 7.1: Agent 1 to Agent 2 contract

Create `tests/integration/test_agent1_to_agent2_contract.py`.

Coverage:
- Agent 1 legacy analysis report fixture can be loaded by Agent 2.
- Required fields match Agent 2 expectations.

### Ticket 7.2: Agent 2 to Agent 3 contract

Create `tests/integration/test_agent2_to_agent3_contract.py`.

Coverage:
- Agent 2 technical and functional spec fixtures can be loaded by Agent 3.
- Required refs are present.

### Ticket 7.3: Agent 3 to Agent 4 contract

Create `tests/integration/test_agent3_to_agent4_contract.py`.

Coverage:
- Agent 3 future-state brief fixture can be loaded by Agent 4.
- Agent 4 input normalization accepts the shape.

### Ticket 7.4: Agent 4 to Agent 5 contract

Create `tests/integration/test_agent4_to_agent5_contract.py`.

Coverage:
- Agent 4 build spec and migration plan fixtures can be loaded by Agent 5.
- Agent 5 handoff file contains required refs.

### Ticket 7.5: Orchestrator smoke test

Create `tests/integration/test_orchestrator_smoke.py`.

Coverage:
- Orchestrator happy path with all agent functions mocked.
- Gates route correctly.
- Final state reaches completed status.

## Suggested Execution Order

1. Milestone 0: Test foundation.
2. Milestone 6: Agent 5 tests, because current work is on `integration/agent5-orchestrator`.
3. Milestone 1: Orchestrator tests.
4. Milestone 5: Agent 4 tests.
5. Milestone 4: Agent 3 tests.
6. Milestone 3: Agent 2 tests.
7. Milestone 2: Agent 1 tests.
8. Milestone 7: Contract and integration smoke tests.

## Immediate Starting Point

Start with these folders:

```text
tests/agents/etl_developer_agent/
tests/fixtures/
tests/helpers/
```

Then create the first test file:

```text
tests/agents/etl_developer_agent/test_agent_adapter.py
```

Recommended first ticket:

```text
Ticket 6.1: Agent 5 adapter required refs
```

This gives immediate useful coverage for the `integration/agent5-orchestrator` branch without blocking on the rest of the agent test plan.
