#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
RUN_ID="${RUN_ID:-COBOL-repo-005-agent1-agent5-e2e-$(date +%Y%m%d%H%M%S)}"
REVIEWER="${REVIEWER:-drgn}"
LOG_DIR="${LOG_DIR:-workspace/_e2e_logs/${RUN_ID}}"
APPROVE_FINAL_IMPLEMENTATION="${APPROVE_FINAL_IMPLEMENTATION:-1}"

mkdir -p "$LOG_DIR"

need_tool() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required tool: $1" >&2
    exit 1
  fi
}

need_tool curl
need_tool jq

log() {
  printf '\n[%s] %s\n' "$(date +%H:%M:%S)" "$*"
}

fail() {
  echo "FAILED: $*" >&2
  exit 1
}

api() {
  local method="$1"
  local path="$2"
  local body="${3:-}"
  local out="$4"
  local code

  if [[ -n "$body" ]]; then
    code="$(curl -sS --max-time 2400 -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json' \
      -H 'Content-Type: application/json' \
      -d "$body")"
  else
    code="$(curl -sS --max-time 2400 -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json')"
  fi

  if [[ "$code" -lt 200 || "$code" -ge 300 ]]; then
    echo "HTTP ${code} for ${method} ${path}" >&2
    cat "$out" >&2 || true
    exit 1
  fi
}

api_expect_status() {
  local expected="$1"
  local method="$2"
  local path="$3"
  local body="${4:-}"
  local out="$5"
  local code

  if [[ -n "$body" ]]; then
    code="$(curl -sS --max-time 2400 -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json' \
      -H 'Content-Type: application/json' \
      -d "$body")"
  else
    code="$(curl -sS --max-time 2400 -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json')"
  fi

  [[ "$code" == "$expected" ]] || fail "Expected HTTP ${expected} for ${method} ${path}, got ${code}. Body: $(cat "$out" 2>/dev/null)"
}

assert_jq() {
  local file="$1"
  local filter="$2"
  local message="$3"
  jq -e "$filter" "$file" >/dev/null || {
    echo "Assertion failed: ${message}" >&2
    echo "File: ${file}" >&2
    jq . "$file" >&2 || cat "$file" >&2
    exit 1
  }
}

assert_file_exists() {
  local file="$1"
  local message="$2"
  [[ -f "$file" ]] || fail "${message}: ${file}"
}

assert_dir_has_files() {
  local dir="$1"
  local message="$2"
  [[ -d "$dir" ]] || fail "Missing directory for ${message}: ${dir}"
  find "$dir" -type f | grep -q . || fail "Directory has no files for ${message}: ${dir}"
}

status() {
  api GET "/pipeline/${RUN_ID}/status" "" "${LOG_DIR}/status.json"
}

current() {
  api GET "/pipeline/${RUN_ID}/hitl/current" "" "${LOG_DIR}/current.json"
}

snapshot_gate() {
  local label="$1"
  local safe_label
  safe_label="$(echo "$label" | tr -c 'A-Za-z0-9_.-' '_')"
  cp "${LOG_DIR}/current.json" "${LOG_DIR}/gate-${safe_label}.json"
  jq '{
    run_id,
    status,
    pending,
    gate_id,
    gate_status,
    review_phase,
    open_question_count: (.open_questions | length),
    review_artifacts: [.review_artifacts[]? | {label, owner, artifact_type, artifact_ref}],
    questions: [.open_questions[]? | {question_id, source_agent, review_phase, section, question, artifact_ref, evidence_refs, notes}]
  }' "${LOG_DIR}/current.json" > "${LOG_DIR}/gate-${safe_label}-questions.json"
}

assert_gate() {
  local label="$1"
  local expected_gate="$2"
  local expected_phase="$3"
  snapshot_gate "$label"
  assert_jq "${LOG_DIR}/current.json" ".pending == true and .gate_id == \"${expected_gate}\"" "${label} should be pending at ${expected_gate}"
  if [[ "$expected_phase" == "none" ]]; then
    assert_jq "${LOG_DIR}/current.json" '.review_phase == null' "${label} should not have a macro phase"
  else
    assert_jq "${LOG_DIR}/current.json" ".review_phase == \"${expected_phase}\"" "${label} should have phase ${expected_phase}"
  fi
}

assert_grouped_questions() {
  local label="$1"
  local expected_gate="$2"
  local expected_phase="$3"
  local section_prefix="$4"
  assert_gate "$label" "$expected_gate" "$expected_phase"
  assert_jq "${LOG_DIR}/current.json" '.open_questions | length > 0' "${label} should expose open questions"
  assert_jq "${LOG_DIR}/current.json" '([.open_questions[]?.question_id] | length) == ([.open_questions[]?.question_id] | unique | length)' "${label} should not expose duplicate question ids"
  assert_jq "${LOG_DIR}/current.json" '([.open_questions[]? | select(.section != null) | .section] | length) == ([.open_questions[]? | select(.section != null) | .section] | unique | length)' "${label} should group similar ambiguities into one section each"
  assert_jq "${LOG_DIR}/current.json" "[.open_questions[] | select((.section // \"\") | startswith(\"${section_prefix}\"))] | length > 0" "${label} should expose grouped ambiguity sections with prefix ${section_prefix}"
  assert_jq "${LOG_DIR}/current.json" 'all(.open_questions[]?; ((.question // "") | length > 0) and ((.source_agent // "") | length > 0))' "${label} questions should be reviewer-ready"
}

assert_optional_grouped_questions() {
  local label="$1"
  local expected_gate="$2"
  local expected_phase="$3"
  local section_prefix="$4"
  local question_count

  assert_gate "$label" "$expected_gate" "$expected_phase"
  question_count="$(jq '.open_questions | length' "${LOG_DIR}/current.json")"
  if [[ "$question_count" -gt 0 ]]; then
    assert_jq "${LOG_DIR}/current.json" '([.open_questions[]?.question_id] | length) == ([.open_questions[]?.question_id] | unique | length)' "${label} should not expose duplicate question ids"
    assert_jq "${LOG_DIR}/current.json" '([.open_questions[]? | select(.section != null) | .section] | length) == ([.open_questions[]? | select(.section != null) | .section] | unique | length)' "${label} should group similar ambiguities into one section each"
    assert_jq "${LOG_DIR}/current.json" "[.open_questions[] | select((.section // \"\") | startswith(\"${section_prefix}\"))] | length > 0" "${label} should expose grouped ambiguity sections with prefix ${section_prefix}"
    assert_jq "${LOG_DIR}/current.json" 'all(.open_questions[]?; ((.question // "") | length > 0) and ((.source_agent // "") | length > 0))' "${label} questions should be reviewer-ready"
  else
    log "${label}: no open questions emitted; validating gate, artifacts, and routing only."
  fi
}

answers_for_current_questions() {
  jq '[
    .open_questions[]? |
    {
      question_id: .question_id,
      answer: "COBOL Agent 1-5 E2E reviewer answer: use conservative modernization assumptions, preserve source-backed behavior, keep decisions auditable, and carry unresolved risk into the next review gate.",
      status: "ANSWERED",
      notes: "Answered by scripts/e2e_agent1_to_agent5.sh"
    }
  ]' "${LOG_DIR}/current.json"
}

decision_payload() {
  local decision="$1"
  local impact="$2"
  local notes="$3"
  local answers="$4"
  jq -n \
    --arg decision "$decision" \
    --arg reviewer "$REVIEWER" \
    --arg impact "$impact" \
    --arg notes "$notes" \
    --argjson answers "$answers" \
    '{decision_type: $decision, reviewer: $reviewer, notes: $notes, open_question_answers: $answers}
     + (if $impact == "" then {} else {feedback_impact: $impact} end)'
}

submit_decision() {
  local gate_id="$1"
  local label="$2"
  local payload="$3"
  api POST "/pipeline/${RUN_ID}/hitl/${gate_id}/decision" "$payload" "${LOG_DIR}/decision-${label}.json"
}

approve_gate() {
  local gate_id="$1"
  local label="$2"
  local notes="$3"
  local answers payload
  answers="$(answers_for_current_questions)"
  payload="$(decision_payload APPROVE "" "$notes" "$answers")"
  submit_decision "$gate_id" "$label" "$payload"
}

rework_gate() {
  local gate_id="$1"
  local label="$2"
  local impact="$3"
  local notes="$4"
  local artifact_ref="$5"
  local section="$6"
  local field_path="$7"
  local requested="$8"
  local answers payload
  answers="$(answers_for_current_questions)"
  payload="$(jq -n \
    --arg reviewer "$REVIEWER" \
    --arg impact "$impact" \
    --arg notes "$notes" \
    --arg artifact_ref "$artifact_ref" \
    --arg section "$section" \
    --arg field_path "$field_path" \
    --arg requested "$requested" \
    --argjson answers "$answers" \
    '{
      decision_type: "REWORK",
      reviewer: $reviewer,
      feedback_impact: $impact,
      notes: $notes,
      open_question_answers: $answers,
      amendments: [
        {
          artifact_ref: $artifact_ref,
          section: $section,
          field_path: $field_path,
          current_value: "Current artifact version is not acceptable for this test case.",
          requested_value: $requested,
          comment: "Generated by scripts/e2e_agent1_to_agent5.sh"
        }
      ]
    }')"
  submit_decision "$gate_id" "$label" "$payload"
}

reject_agent4_draft() {
  local answers payload
  answers="$(answers_for_current_questions)"
  payload="$(jq -n \
    --arg reviewer "$REVIEWER" \
    --arg run_id "$RUN_ID" \
    --argjson answers "$answers" \
    '{
      decision_type: "REJECT",
      reviewer: $reviewer,
      feedback_impact: "ARCHITECTURE",
      notes: "COBOL Agent 1-5 E2E Agent 4 reject test. Reject this draft version and regenerate env topology and phased topology only.",
      open_question_answers: $answers,
      amendments: [
        {
          artifact_ref: ("workspace/" + $run_id + "/output/docs/architecture_agent/artifacts/" + $run_id + "/v1/env_topology_fragment.md"),
          section: "Env topology",
          field_path: "env_topology_fragment",
          current_value: "Environment topology is incomplete for this test case.",
          requested_value: "Clarify networking, runtime environment topology, deployment boundaries, and COBOL modernization operational assumptions.",
          comment: "Generated by scripts/e2e_agent1_to_agent5.sh to verify impacted-doc routing."
        },
        {
          artifact_ref: ("workspace/" + $run_id + "/output/docs/architecture_agent/artifacts/" + $run_id + "/v1/phased_plan_fragment.md"),
          section: "Phased topology",
          field_path: "phased_topology",
          current_value: "Phased migration topology is incomplete for this test case.",
          requested_value: "Clarify phased migration sequencing, cutover dependencies, validation checkpoints, and rollback order.",
          comment: "Generated by scripts/e2e_agent1_to_agent5.sh to verify impacted-doc routing."
        }
      ]
    }')"
  submit_decision agent_4_review agent4-reject-v1 "$payload"
}

classify_feedback() {
  local label="$1"
  local feedback="$2"
  local expected_impact="$3"
  local payload
  payload="$(jq -n --arg feedback "$feedback" '{feedback: $feedback}')"
  api POST "/pipeline/${RUN_ID}/hitl/classify-feedback" "$payload" "${LOG_DIR}/classify-${label}.json"
  assert_jq "${LOG_DIR}/classify-${label}.json" ".suggested_feedback_impact == \"${expected_impact}\"" "classifier should suggest ${expected_impact}"
}

resume_run() {
  local label="$1"
  log "Resume: ${label}"
  api POST "/pipeline/${RUN_ID}/resume" "" "${LOG_DIR}/resume-${label}.json"
  status
  assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "status should not contain errors after ${label}"
  current
}

check_agent2_latest_version() {
  local expected="$1"
  status
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.technical_spec_ref | test(\"/${expected}/technical_spec_${expected}[.]md$\")" "technical_spec_ref should point to latest ${expected}"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.functional_spec_ref | test(\"/${expected}/functional_spec_${expected}[.]md$\")" "functional_spec_ref should point to latest ${expected}"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.metadata_sidecar_ref | test(\"/${expected}/metadata_sidecar[.]json$\")" "metadata_sidecar_ref should point to latest ${expected}"
}

check_agent3_latest_version() {
  local expected="$1"
  status
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.future_state_brief_ref | test(\"/${expected}/${RUN_ID}_future_state_brief[.]json$\")" "future_state_brief_ref should point to latest ${expected}"
}

check_agent4_final_latest_version() {
  local expected="$1"
  status
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.adrs_ref | contains(\"/${expected}/final/\")" "adrs_ref should point to ${expected}/final"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.architecture_diagram_ref | contains(\"/${expected}/final/\")" "architecture_diagram_ref should point to ${expected}/final"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.diagram_ref | contains(\"/${expected}/final/\")" "diagram_ref should point to ${expected}/final"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.migration_plan_ref | contains(\"/${expected}/final/\")" "migration_plan_ref should point to ${expected}/final"
  assert_jq "${LOG_DIR}/status.json" ".artifact_refs.build_spec_ref | contains(\"/${expected}/final/\")" "build_spec_ref should point to ${expected}/final"
  assert_file_exists "$(jq -r '.artifact_refs.build_spec_ref' "${LOG_DIR}/status.json")" "Missing Agent 4 latest build spec"
}

check_agent5_canonical_outputs() {
  status
  assert_jq "${LOG_DIR}/status.json" '.artifact_refs.final_artifacts_ref == ("workspace/" + .run_id + "/output/manifest/agent5_manifest.json")' "Agent 5 final_artifacts_ref should point to canonical output/manifest/agent5_manifest.json"
  assert_file_exists "workspace/${RUN_ID}/output/manifest/agent5_manifest.json" "Missing Agent 5 canonical manifest"
  assert_dir_has_files "workspace/${RUN_ID}/output/dags" "Agent 5 DAG output"
  assert_dir_has_files "workspace/${RUN_ID}/output/pyspark" "Agent 5 PySpark output"
  assert_dir_has_files "workspace/${RUN_ID}/output/terraform" "Agent 5 Terraform output"
  assert_dir_has_files "workspace/${RUN_ID}/output/tests" "Agent 5 tests output"
  assert_dir_has_files "workspace/${RUN_ID}/output/context/agent5_context" "Agent 5 context output"
  [[ ! -e "workspace/${RUN_ID}/output/docs/etl_developer_agent" ]] || fail "Agent 5 should not publish nested docs/etl_developer_agent artifacts"
  jq -e '
    .status == "PUBLISHED"
    and .quality_gate == "PASS"
    and .llm_enabled == true
    and (.published_output_root | test("/output$"))
    and (has("source_agent5_output_root") | not)
  ' "workspace/${RUN_ID}/output/manifest/agent5_manifest.json" >/dev/null \
    || fail "Agent 5 manifest should be published, PASS, LLM-enabled, and canonicalized"
}

check_agent5_rerun_history() {
  local minimum="$1"
  status
  assert_jq "${LOG_DIR}/status.json" "[.state.pipeline_run_history[]? | select(.node_name == \"agent_5\" and .status == \"COMPLETED\")] | length >= ${minimum}" "Agent 5 should have at least ${minimum} completed run history entries"
}

capture_logs() {
  status >/dev/null 2>&1 || true
  current >/dev/null 2>&1 || true
  if command -v docker >/dev/null 2>&1; then
    docker compose logs --tail 800 mmis-api > "${LOG_DIR}/mmis-api.log" 2>/dev/null || true
    docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}" > "${LOG_DIR}/docker-stats.txt" 2>/dev/null || true
  fi
  if [[ -f "workspace/${RUN_ID}/state.json" ]]; then
    cp "workspace/${RUN_ID}/state.json" "${LOG_DIR}/state-final.json" || true
  fi
  if [[ -f "workspace/${RUN_ID}/hitl_log.jsonl" ]]; then
    cp "workspace/${RUN_ID}/hitl_log.jsonl" "${LOG_DIR}/hitl_log-final.jsonl" || true
  fi
}
trap capture_logs EXIT

log "Starting COBOL Agent 1 -> Agent 5 E2E HITL/versioning matrix"
echo "BASE_URL=${BASE_URL}"
echo "RUN_ID=${RUN_ID}"
echo "LOG_DIR=${LOG_DIR}"
echo "APPROVE_FINAL_IMPLEMENTATION=${APPROVE_FINAL_IMPLEMENTATION}"

start_payload="$(jq -n --arg run_id "$RUN_ID" '{
  run_id: $run_id,
  target_config: {
    pipeline_name: "COBOL-Modernization_sample",
    source_system: "COBOL-Modernization",
    source: {
      type: "github",
      repo_url: "https://github.com/openmainframeproject-internship/COBOL-Modernization.git",
      branch: "master"
    }
  }
}')"

log "Start pipeline and verify Agent 1/2 human gateway with grouped open questions."
api POST /pipeline/start "$start_payload" "${LOG_DIR}/start.json"
assert_jq "${LOG_DIR}/start.json" '.status == "PENDING_REVIEW"' "start should pause after Agent 2 at human_gateway"
status
assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "status should not contain errors after start"
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.analysis_report_ref and .artifact_refs.technical_spec_ref and .artifact_refs.functional_spec_ref and .artifact_refs.metadata_sidecar_ref' "Agent 1/2 refs should exist after start"
current
assert_grouped_questions "01-human-gateway-v1" human_gateway none "human_gateway.open_questions."
check_agent2_latest_version v1

log "Rework Agent 2 documentation from human gateway and verify v2 latest refs."
classify_feedback documentation "functional specification is not correct and documentation needs changes" DOCUMENTATION
rework_gate human_gateway agent2-rework DOCUMENTATION \
  "Agent 2 specs are not correct. Use answered open questions and regenerate technical and functional documentation as v2." \
  "workspace/${RUN_ID}/output/docs/document_code_agent/artifacts/${RUN_ID}/v1/functional_spec_v1.md" \
  "Functional specification" \
  "functional_specification" \
  "Create corrected v2 documentation artifacts and update global state refs to v2."
assert_jq "${LOG_DIR}/decision-agent2-rework.json" '.target_agent == "agent_2" and .next_node == "agent_2" and .resume_required == true' "Agent 2 rework should route to agent_2"
resume_run agent2-v2
assert_optional_grouped_questions "02-human-gateway-v2" human_gateway none "human_gateway.open_questions."
check_agent2_latest_version v2

log "Approve Agent 2 v2 and run Agent 3."
approve_gate human_gateway human-approve-v2 "Agent 1 and Agent 2 v2 outputs are approved after grouped open-question answers."
assert_jq "${LOG_DIR}/decision-human-approve-v2.json" '.next_node == "agent_3" and .resume_required == true' "human approval should route to Agent 3"
resume_run agent3-v1
assert_grouped_questions "03-future-state-v1" macro_review_gateway FUTURE_STATE "agent_3.future_state_questions."
check_agent2_latest_version v2
check_agent3_latest_version v1

log "Rework Agent 3 future-state design and verify v2 latest future-state ref."
classify_feedback future-state "future state sizing, platform, and target assumptions are not correct" FUTURE_STATE
bad_payload="$(decision_payload APPROVE "" "Bad open-question id should return 404." '[{"question_id":"does-not-exist","answer":"bad","status":"ANSWERED"}]')"
api_expect_status 404 POST "/pipeline/${RUN_ID}/hitl/macro_review_gateway/decision" "$bad_payload" "${LOG_DIR}/decision-bad-open-question.json"
rework_gate macro_review_gateway agent3-rework FUTURE_STATE \
  "Future-state brief is not correct. Use open-question answers and regenerate as v2." \
  "workspace/${RUN_ID}/output/docs/business_analysis_agent/artifacts/${RUN_ID}/v1/${RUN_ID}_future_state_brief.json" \
  "Future-state assumptions" \
  "future_state_assumptions" \
  "Create corrected v2 future-state artifacts and update future_state_brief_ref to v2."
assert_jq "${LOG_DIR}/decision-agent3-rework.json" '.target_agent == "agent_3" and .next_node == "agent_3" and .resume_required == true' "Agent 3 rework should route to agent_3"
resume_run agent3-v2
assert_optional_grouped_questions "04-future-state-v2" macro_review_gateway FUTURE_STATE "agent_3.future_state_questions."
check_agent2_latest_version v2
check_agent3_latest_version v2

log "Approve Agent 3 v2 and run Agent 4 draft generation."
approve_gate macro_review_gateway future-approve-v2 "Agent 3 v2 future-state brief is approved for architecture generation."
assert_jq "${LOG_DIR}/decision-future-approve-v2.json" '.next_node == "agent_4" and .resume_required == true' "future-state approval should route to Agent 4"
resume_run agent4-draft-v1
assert_grouped_questions "05-agent4-review-v1" agent_4_review ARCHITECTURE "agent_4.architecture_questions."
assert_file_exists "workspace/${RUN_ID}/state/agent_4_checkpoint.sqlite" "Missing Agent 4 SQLite checkpoint"
assert_file_exists "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v1/migration_plan_draft.md" "Missing Agent 4 v1 draft"
check_agent2_latest_version v2
check_agent3_latest_version v2

log "Reject Agent 4 internal draft and verify user rationale creates v2 review artifacts in the same run."
classify_feedback architecture "architecture draft needs env topology and phased topology improvement" ARCHITECTURE
reject_agent4_draft
assert_jq "${LOG_DIR}/decision-agent4-reject-v1.json" '.decision == "REJECT" and .target_agent == "agent_4" and .next_node == "agent_4" and .resume_required == true' "Agent 4 reject should route back to agent_4 in the same run"
resume_run agent4-redraft-v2
assert_gate "06-agent4-review-v2" agent_4_review ARCHITECTURE
assert_jq "${LOG_DIR}/current.json" '[.review_artifacts[]? | select((.artifact_ref // "") | contains("/architecture_agent/artifacts/")) | select((.artifact_ref // "") | contains("/v2/"))] | length >= 2' "Agent 4 redraft review artifacts should point at v2"
assert_jq "${LOG_DIR}/current.json" '.latest_rework_instruction.notes | contains("Reject this draft version")' "Agent 4 v2 review should retain user rejection rationale"
assert_file_exists "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v2/migration_plan_draft_iter_01.md" "Missing Agent 4 v2 regenerated draft iteration"
assert_file_exists "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v2/review_manifest_iter_01.json" "Missing Agent 4 v2 regenerated review manifest"
jq -e '.review_history[-1].affected_sections | index("env_topology") and index("phased_plan")' \
  "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v2/review_manifest_iter_01.json" >/dev/null \
  || fail "Agent 4 v2 review manifest did not target env_topology and phased_plan from user rationale"

log "Approve Agent 4 v2 internal draft and verify final artifacts are created under v2/final."
approve_gate agent_4_review agent4-approve-v2 "Agent 4 v2 draft is approved for final architecture artifacts."
assert_jq "${LOG_DIR}/decision-agent4-approve-v2.json" '.next_node == "agent_4" and .resume_required == true' "Agent 4 draft approval should resume Agent 4"
resume_run agent4-final-v2
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.adrs_ref and .artifact_refs.architecture_diagram_ref and .artifact_refs.diagram_ref and .artifact_refs.migration_plan_ref and .artifact_refs.build_spec_ref and .artifact_refs.final_artifacts_ref' "Agent 4 final refs should be populated"
check_agent4_final_latest_version v2
assert_grouped_questions "07-architecture-macro-v2" macro_review_gateway ARCHITECTURE "agent_4.architecture_questions."

log "Approve architecture macro review and run Agent 5 implementation generation."
approve_gate macro_review_gateway architecture-approve-v2 "Agent 4 v2 architecture package is approved for Agent 5 implementation generation."
assert_jq "${LOG_DIR}/decision-architecture-approve-v2.json" '.next_node == "agent_5" and .resume_required == true' "architecture approval should route to Agent 5"
resume_run agent5-v1
check_agent5_canonical_outputs
check_agent5_rerun_history 1
assert_optional_grouped_questions "08-implementation-macro-v1" macro_review_gateway IMPLEMENTATION "agent_5.implementation_questions."

log "Rework Agent 5 implementation package and verify it regenerates canonical latest delivery outputs."
classify_feedback implementation "generated implementation needs stronger tests, production edge cases, and deployment hardening" IMPLEMENTATION
rework_gate macro_review_gateway agent5-rework IMPLEMENTATION \
  "Agent 5 implementation package needs rework. Use implementation open-question answers and regenerate the latest delivery package." \
  "workspace/${RUN_ID}/output/manifest/agent5_manifest.json" \
  "Implementation package" \
  "implementation_package" \
  "Regenerate the latest canonical Agent 5 package with stronger tests and production edge-case handling."
assert_jq "${LOG_DIR}/decision-agent5-rework.json" '.target_agent == "agent_5" and .next_node == "agent_5" and .resume_required == true' "Agent 5 implementation rework should route to agent_5"
resume_run agent5-v2-latest
check_agent5_canonical_outputs
check_agent5_rerun_history 2
assert_optional_grouped_questions "09-implementation-macro-after-rework" macro_review_gateway IMPLEMENTATION "agent_5.implementation_questions."

if [[ "$APPROVE_FINAL_IMPLEMENTATION" == "1" ]]; then
  log "Approve final implementation macro review and complete the pipeline."
  approve_gate macro_review_gateway implementation-approve-final "Agent 5 regenerated implementation package is approved for final delivery."
  assert_jq "${LOG_DIR}/decision-implementation-approve-final.json" '.next_node == "completed" and .resume_required == true' "implementation approval should route to completed"
  resume_run completed
  status
  assert_jq "${LOG_DIR}/status.json" '.status == "COMPLETED"' "pipeline should complete after implementation approval and resume"
else
  log "Leaving run at implementation macro review because APPROVE_FINAL_IMPLEMENTATION=${APPROVE_FINAL_IMPLEMENTATION}."
fi

status
assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "final status should not contain errors"
assert_jq "${LOG_DIR}/status.json" '.status != "FAILED"' "final status should not be FAILED"
check_agent2_latest_version v2
check_agent3_latest_version v2
check_agent4_final_latest_version v2
check_agent5_canonical_outputs

log "COBOL Agent 1 -> Agent 5 E2E HITL/versioning matrix passed for RUN_ID=${RUN_ID}. Logs: ${LOG_DIR}"
echo "Gate snapshots: ${LOG_DIR}/gate-*.json and ${LOG_DIR}/gate-*-questions.json"
echo "Final state: ${LOG_DIR}/state-final.json"
echo "HITL log: ${LOG_DIR}/hitl_log-final.jsonl"
echo "Phoenix traces, when enabled: http://localhost:6006"