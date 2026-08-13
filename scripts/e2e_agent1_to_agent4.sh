#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
RUN_ID="${RUN_ID:-etl-repo-005-e2e-$(date +%Y%m%d%H%M%S)}"
REVIEWER="${REVIEWER:-drgn}"
LOG_DIR="${LOG_DIR:-/tmp/mmis-e2e-${RUN_ID}}"
AGENT4_REWORK_ONCE="${AGENT4_REWORK_ONCE:-1}"
APPROVE_ARCHITECTURE_MACRO="${APPROVE_ARCHITECTURE_MACRO:-0}"
RUN_AGENT5="${RUN_AGENT5:-0}"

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
    code="$(curl -sS -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json' \
      -H 'Content-Type: application/json' \
      -d "$body")"
  else
    code="$(curl -sS -o "$out" -w '%{http_code}' -X "$method" "${BASE_URL}${path}" \
      -H 'accept: application/json')"
  fi

  if [[ "$code" -lt 200 || "$code" -ge 300 ]]; then
    echo "HTTP ${code} for ${method} ${path}" >&2
    cat "$out" >&2 || true
    exit 1
  fi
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

status() {
  api GET "/pipeline/${RUN_ID}/status" "" "${LOG_DIR}/status.json"
}

current_hitl() {
  api GET "/pipeline/${RUN_ID}/hitl/current" "" "${LOG_DIR}/hitl-current.json"
}

print_status() {
  jq -r '{run_id, status, artifact_refs, errors}' "${LOG_DIR}/status.json"
}

snapshot_gate() {
  local label="$1"
  local safe_label
  safe_label="$(echo "$label" | tr -c 'A-Za-z0-9_.-' '_')"
  cp "${LOG_DIR}/hitl-current.json" "${LOG_DIR}/gate-${safe_label}.json"
  jq '{
    run_id,
    status,
    pending,
    gate_id,
    gate_status,
    review_phase,
    open_question_count: (.open_questions | length),
    review_artifacts: [.review_artifacts[]? | {label, owner, artifact_type, artifact_ref}],
    questions: [.open_questions[]? | {question_id, source_agent, review_phase, section, question, artifact_ref, evidence_refs}]
  }' "${LOG_DIR}/hitl-current.json" > "${LOG_DIR}/gate-${safe_label}-questions.json"
}

assert_review_questions_visible() {
  local label="$1"
  local expected_gate="$2"
  local expected_phase="$3"
  snapshot_gate "$label"
  assert_jq "${LOG_DIR}/hitl-current.json" ".pending == true and .gate_id == \"${expected_gate}\"" "${label} should be pending at ${expected_gate}"
  if [[ "$expected_phase" == "none" ]]; then
    assert_jq "${LOG_DIR}/hitl-current.json" '.review_phase == null' "${label} should not have a macro phase"
  else
    assert_jq "${LOG_DIR}/hitl-current.json" ".review_phase == \"${expected_phase}\"" "${label} should have phase ${expected_phase}"
  fi
  assert_jq "${LOG_DIR}/hitl-current.json" '.open_questions | length > 0' "${label} should expose open questions"
  assert_jq "${LOG_DIR}/hitl-current.json" '([.open_questions[]?.question_id] | length) == ([.open_questions[]?.question_id] | unique | length)' "${label} should not expose duplicate open-question ids"
  assert_jq "${LOG_DIR}/hitl-current.json" '([.open_questions[]? | select(.section != null) | .section] | length) == ([.open_questions[]? | select(.section != null) | .section] | unique | length)' "${label} should not expose duplicate review sections"
  assert_jq "${LOG_DIR}/hitl-current.json" 'all(.open_questions[]?; ((.question // "") | length > 0) and ((.source_agent // "") | length > 0))' "${label} should expose reviewer-ready question records"
}
assert_gate_pending() {
  local label="$1"
  local expected_gate="$2"
  local expected_phase="$3"
  snapshot_gate "$label"
  assert_jq "${LOG_DIR}/hitl-current.json" ".pending == true and .gate_id == \"${expected_gate}\"" "${label} should be pending at ${expected_gate}"
  if [[ "$expected_phase" == "none" ]]; then
    assert_jq "${LOG_DIR}/hitl-current.json" '.review_phase == null' "${label} should not have a macro phase"
  else
    assert_jq "${LOG_DIR}/hitl-current.json" ".review_phase == \"${expected_phase}\"" "${label} should have phase ${expected_phase}"
  fi
}

assert_agent4_v2_review_artifacts() {
  assert_jq "${LOG_DIR}/hitl-current.json" '[.review_artifacts[]? | select((.artifact_ref // "") | contains("/architecture_agent/artifacts/")) | select((.artifact_ref // "") | contains("/v2/"))] | length >= 2' "Agent 4 redraft review should point at v2 artifacts"
  assert_jq "${LOG_DIR}/hitl-current.json" '.latest_rework_instruction.notes | contains("Reject this Agent 4 draft version")' "Agent 4 redraft review should retain reviewer rationale"
}

answers_for_current_questions() {
  jq '[
    .open_questions[]? |
    {
      question_id: .question_id,
      answer: "ETL E2E reviewer answer: use conservative migration assumptions, record the decision, and keep unresolved risk visible at the next gate.",
      status: "ANSWERED",
      notes: "Generated by scripts/e2e_agent1_to_agent4.sh"
    }
  ]' "${LOG_DIR}/hitl-current.json"
}

decision_payload() {
  local decision="$1"
  local notes="$2"
  local answers="$3"
  jq -n \
    --arg decision "$decision" \
    --arg reviewer "$REVIEWER" \
    --arg notes "$notes" \
    --argjson answers "$answers" \
    '{decision_type: $decision, reviewer: $reviewer, notes: $notes, open_question_answers: $answers}'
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
  local note="$3"
  local answers payload
  answers="$(answers_for_current_questions)"
  payload="$(decision_payload APPROVE "$note" "$answers")"
  submit_decision "$gate_id" "$label" "$payload"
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

resume_pipeline() {
  local label="$1"
  log "Resume: ${label}"
  api POST "/pipeline/${RUN_ID}/resume" "" "${LOG_DIR}/resume-${label}.json"
  status
  assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "status should not contain errors after ${label}"
  current_hitl
}

reject_agent4_draft_once() {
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
      notes: "ETL E2E version rejection test. Reject this Agent 4 draft version and regenerate env topology and phased topology only.",
      open_question_answers: $answers,
      amendments: [
        {
          artifact_ref: ("workspace/" + $run_id + "/output/docs/architecture_agent/artifacts/" + $run_id + "/v1/env_topology_fragment.md"),
          section: "Env topology",
          field_path: "env_topology_fragment",
          current_value: "Environment topology is incomplete for this test case.",
          requested_value: "Clarify networking, environment topology, and deployment boundary assumptions.",
          comment: "Generated by scripts/e2e_agent1_to_agent4.sh"
        },
        {
          artifact_ref: ("workspace/" + $run_id + "/output/docs/architecture_agent/artifacts/" + $run_id + "/v1/phased_plan_fragment.md"),
          section: "Phased topology",
          field_path: "phased_topology",
          current_value: "Phased migration topology is incomplete for this test case.",
          requested_value: "Clarify phased migration sequencing, rollback order, and cutover dependencies.",
          comment: "Generated by scripts/e2e_agent1_to_agent4.sh"
        }
      ]
    }')"

  submit_decision agent_4_review agent4-impacted-docs-reject "$payload"
  assert_jq "${LOG_DIR}/decision-agent4-impacted-docs-reject.json" '.decision == "REJECT" and .target_agent == "agent_4" and .next_node == "agent_4" and .resume_required == true' "Agent 4 rejected version should route to agent_4 in the same run"
}

capture_runtime_logs() {
  if command -v docker >/dev/null 2>&1; then
    docker compose logs --tail 300 mmis-api > "${LOG_DIR}/mmis-api.log" 2>/dev/null || true
    docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}" > "${LOG_DIR}/docker-stats.txt" 2>/dev/null || true
  fi
}

trap capture_runtime_logs EXIT

log "Starting ETL Agent 1 -> Agent 4 E2E run"
echo "BASE_URL=${BASE_URL}"
echo "RUN_ID=${RUN_ID}"
echo "LOG_DIR=${LOG_DIR}"

start_payload="$(jq -n --arg run_id "$RUN_ID" '{
  run_id: $run_id,
  target_config: {
    pipeline_name: "informatica_sample",
    source_system: "Informatica",
    source: {
      type: "github",
      repo_url: "https://github.com/HassanHosny2001/ETL-Informatica.git",
      branch: "main",
      include_globs: ["**/*.xml"],
      exclude_globs: ["**/*.csv", "**/data/**"]
    }
  }
}')"

api POST "/pipeline/start" "$start_payload" "${LOG_DIR}/start.json"
assert_jq "${LOG_DIR}/start.json" '.status == "PENDING_REVIEW"' "start should pause at human_gateway after Agent 2"
status
assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "status should not contain errors after start"
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.analysis_report_ref and .artifact_refs.technical_spec_ref and .artifact_refs.functional_spec_ref and .artifact_refs.metadata_sidecar_ref' "Agent 1/2 refs should exist after start"
current_hitl
assert_review_questions_visible "01-human_gateway-none" "human_gateway" "none"
assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select(.review_phase == null)] | length > 0' "human_gateway open questions should be pre-macro questions"
assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("human_gateway.open_questions."))] | length > 0' "human_gateway open questions should be grouped by ambiguity theme"
print_status

agent4_rework_done=0

for step in $(seq 1 16); do
  current_hitl
  pending="$(jq -r '.pending // false' "${LOG_DIR}/hitl-current.json")"
  gate_id="$(jq -r '.gate_id // empty' "${LOG_DIR}/hitl-current.json")"
  review_phase="$(jq -r '.review_phase // empty' "${LOG_DIR}/hitl-current.json")"
  log "Step ${step}: pending=${pending} gate=${gate_id:-none} phase=${review_phase:-none}"

  if [[ "$pending" != "true" ]]; then
    status
    print_status
    run_status="$(jq -r '.status // empty' "${LOG_DIR}/status.json")"
    if [[ "$run_status" == "FAILED" || "$run_status" == "COMPLETED" || "$run_status" == "REJECTED" ]]; then
      break
    fi
    continue
  fi

  case "$gate_id" in
    human_gateway)
      assert_review_questions_visible "02-human_gateway-before-approve" "human_gateway" "none"
      assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("human_gateway.open_questions."))] | length > 0' "human_gateway open questions should remain grouped before approval"
      classify_feedback documentation "technical and functional documentation is approved after answering open questions" DOCUMENTATION
      approve_gate "$gate_id" human-approve "Agent 1 and Agent 2 outputs approved by ETL E2E automation."
      assert_jq "${LOG_DIR}/decision-human-approve.json" '.next_node == "agent_3" and .resume_required == true' "human approval should route to Agent 3"
      resume_pipeline agent3
      assert_jq "${LOG_DIR}/status.json" '.artifact_refs.future_state_brief_ref' "Agent 3 should populate future_state_brief_ref"
      ;;
    macro_review_gateway)
      if [[ "$review_phase" == "FUTURE_STATE" ]]; then
        assert_review_questions_visible "03-macro_review_gateway-FUTURE_STATE" "macro_review_gateway" "FUTURE_STATE"
        assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("agent_3.future_state_questions."))] | length > 0' "future-state questions should be grouped by ambiguity theme"
        classify_feedback future-state "future state assumptions are approved for architecture generation" FUTURE_STATE
        approve_gate "$gate_id" future-approve "Future-state brief approved by ETL E2E automation."
        assert_jq "${LOG_DIR}/decision-future-approve.json" '.next_node == "agent_4" and .resume_required == true' "future-state approval should route to Agent 4"
        resume_pipeline agent4-draft
      elif [[ "$review_phase" == "ARCHITECTURE" ]]; then
        assert_review_questions_visible "06-macro_review_gateway-ARCHITECTURE" "macro_review_gateway" "ARCHITECTURE"
        assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("agent_4.architecture_questions."))] | length > 0' "architecture macro questions should be grouped by ambiguity theme"
        if [[ "$APPROVE_ARCHITECTURE_MACRO" == "1" ]]; then
          approve_gate "$gate_id" architecture-approve "Architecture package approved by ETL E2E automation."
          assert_jq "${LOG_DIR}/decision-architecture-approve.json" '.next_node == "agent_5" and .resume_required == true' "architecture approval should route to Agent 5"
          if [[ "$RUN_AGENT5" == "1" ]]; then
            resume_pipeline agent5
            assert_jq "${LOG_DIR}/status.json" '.artifact_refs.final_artifacts_ref and (.artifact_refs.final_artifacts_ref | contains("etl_developer_agent"))' "Agent 5 final manifest ref should exist"
            assert_gate_pending "07-macro_review_gateway-IMPLEMENTATION" "macro_review_gateway" "IMPLEMENTATION"
            echo "Reached implementation macro review after Agent 5. Stop here for final human approval."
          else
            echo "Architecture macro gate approved. Set RUN_AGENT5=1 to resume into Agent 5."
          fi
        else
          echo "Reached architecture macro review. Stop here before Agent 5."
        fi
        break
      else
        fail "Unhandled macro review phase: ${review_phase}"
      fi
      ;;
    agent_4_review)
      if [[ "$AGENT4_REWORK_ONCE" == "1" && "$agent4_rework_done" == "0" ]]; then
        assert_review_questions_visible "04-agent_4_review-before-rework" "agent_4_review" "ARCHITECTURE"
        assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("agent_4.architecture_questions."))] | length > 0' "Agent 4 draft questions should be grouped by ambiguity theme"
        classify_feedback architecture "architecture draft needs env topology and phased topology improvement" ARCHITECTURE
        reject_agent4_draft_once
        agent4_rework_done=1
        resume_pipeline agent4-redraft
        assert_gate_pending "05-agent_4_review-after-redraft" "agent_4_review" "ARCHITECTURE"
        assert_agent4_v2_review_artifacts
      else
        if [[ "$agent4_rework_done" == "1" ]]; then
          assert_gate_pending "05-agent_4_review-before-approve" "agent_4_review" "ARCHITECTURE"
          assert_agent4_v2_review_artifacts
        else
          assert_review_questions_visible "05-agent_4_review-before-approve" "agent_4_review" "ARCHITECTURE"
          assert_jq "${LOG_DIR}/hitl-current.json" '[.open_questions[] | select((.section // "") | startswith("agent_4.architecture_questions."))] | length > 0' "Agent 4 draft approval questions should be grouped by ambiguity theme"
        fi
        approve_gate "$gate_id" agent4-draft-approve "Agent 4 draft approved by ETL E2E automation."
        assert_jq "${LOG_DIR}/decision-agent4-draft-approve.json" '.next_node == "agent_4" and .resume_required == true' "Agent 4 draft approval should resume Agent 4"
        resume_pipeline agent4-final
        assert_jq "${LOG_DIR}/status.json" '.artifact_refs.build_spec_ref and .artifact_refs.final_artifacts_ref and .artifact_refs.migration_plan_ref' "Agent 4 final refs should exist"
      fi
      ;;
    *)
      fail "Unhandled pending gate: ${gate_id}"
      ;;
  esac
done

log "Final status"
status
print_status
assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "final status should not contain errors"
assert_jq "${LOG_DIR}/status.json" '.status != "FAILED"' "final status should not be FAILED"
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.future_state_brief_ref and .artifact_refs.build_spec_ref and .artifact_refs.final_artifacts_ref' "Agent 3/4 final refs should exist"

if [[ "$agent4_rework_done" == "1" ]]; then
  test -f "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v2/migration_plan_draft_iter_01.md" \
    || fail "Missing Agent 4 regenerated v2 draft iteration"
  test -f "workspace/${RUN_ID}/output/docs/architecture_agent/artifacts/${RUN_ID}/v2/review_manifest_iter_01.json" \
    || fail "Missing Agent 4 regenerated v2 review manifest"
fi

echo "E2E logs written to ${LOG_DIR}"
echo "Gate snapshots are saved as ${LOG_DIR}/gate-*.json and ${LOG_DIR}/gate-*-questions.json"
echo "Use Phoenix for traces when enabled: http://localhost:6006"
