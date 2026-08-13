#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
RUN_ID="${RUN_ID:-etl-repo-005-agent4-final-e2e-20260706g}"
REVIEWER="${REVIEWER:-drgn}"
LOG_DIR="${LOG_DIR:-workspace/_e2e_logs/${RUN_ID}-agent5-checkpoint}"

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

summarize_status() {
  jq '{
    run_id,
    status,
    gate: .state.gates.macro_review_gateway,
    artifact_refs,
    errors
  }' "${LOG_DIR}/status.json"
}

log "Checking Agent 4 checkpoint run: ${RUN_ID}"
status
current_hitl

jq '{
  run_id,
  status,
  pending,
  gate_id,
  review_phase,
  open_question_count: (.open_questions | length),
  review_artifacts: [.review_artifacts[]? | {label, owner, artifact_type, artifact_ref}]
}' "${LOG_DIR}/hitl-current.json" > "${LOG_DIR}/architecture-gate-summary.json"

assert_jq "${LOG_DIR}/hitl-current.json" '.pending == true' "run must be waiting at a HITL gate"
assert_jq "${LOG_DIR}/hitl-current.json" '.gate_id == "macro_review_gateway"' "run must be waiting at macro_review_gateway"

review_phase="$(jq -r '.review_phase // ""' "${LOG_DIR}/hitl-current.json")"
if [[ "$review_phase" == "IMPLEMENTATION" ]]; then
  log "Agent 5 already ran; implementation macro review is pending."
  summarize_status
  exit 0
fi

assert_jq "${LOG_DIR}/hitl-current.json" '.review_phase == "ARCHITECTURE"' "run must be at ARCHITECTURE macro review before Agent 5"
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.build_spec_ref and .artifact_refs.migration_plan_ref and .artifact_refs.final_artifacts_ref' "Agent 4 handoff refs must exist"

log "Approving architecture macro gate so routing moves to Agent 5"
approve_payload="$(jq -n \
  --arg reviewer "$REVIEWER" \
  '{
    decision_type: "APPROVE",
    reviewer: $reviewer,
    feedback_impact: "ARCHITECTURE",
    notes: "Architecture package approved from Agent 4 checkpoint; continue into Agent 5 ETL artifact generation.",
    amendments: []
  }')"
api POST "/pipeline/${RUN_ID}/hitl/macro_review_gateway/decision" "$approve_payload" "${LOG_DIR}/decision-architecture-approve.json"
assert_jq "${LOG_DIR}/decision-architecture-approve.json" '.next_node == "agent_5" and .resume_required == true' "architecture approval must route to Agent 5"

log "Resuming pipeline into Agent 5. The running API container must have AGENT5_LLM_ENABLED=true."
api POST "/pipeline/${RUN_ID}/resume" "" "${LOG_DIR}/resume-agent5.json"

status
summarize_status > "${LOG_DIR}/status-summary-after-agent5.json"
cat "${LOG_DIR}/status-summary-after-agent5.json"

assert_jq "${LOG_DIR}/status.json" '.status != "FAILED"' "pipeline should not fail during Agent 5"
assert_jq "${LOG_DIR}/status.json" '.errors | length == 0' "pipeline should not record Agent 5 errors"
assert_jq "${LOG_DIR}/status.json" '.artifact_refs.final_artifacts_ref and (.artifact_refs.final_artifacts_ref | test("/output/manifest/agent5_manifest[.]json$"))' "Agent 5 final manifest ref should point to the canonical output/manifest folder"

current_hitl
assert_jq "${LOG_DIR}/hitl-current.json" '.pending == true and .gate_id == "macro_review_gateway" and .review_phase == "IMPLEMENTATION"' "Agent 5 should stop at implementation macro review"

log "Agent 5 checkpoint flow reached IMPLEMENTATION macro review successfully."
echo "Logs: ${LOG_DIR}"
