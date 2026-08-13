import type { HitlCurrentResponse, PipelineErrorRecord } from '@shared/api/pipeline';
import { displayEnumLabel, replaceBackendEnumLabels } from '@shared/lib/pipelineLabels';

const agentLabels: Record<string, string> = {
  agent_1: 'Analyse Code Agent',
  agent_2: 'Document Code Agent',
  agent_3: 'Business Analysis & Future-State Agent',
  agent_4: 'Architecture Agent',
  agent_4_review: 'Architecture Agent',
  agent_5: 'ETL Developer Agent',
  analyse_code_agent: 'Analyse Code Agent',
  business_analysis_agent: 'Business Analysis & Future-State Agent',
  document_code_agent: 'Document Code Agent',
  etl_developer_agent: 'ETL Developer Agent',
  architecture_agent: 'Architecture Agent',
};

const agentTasks: Record<string, string> = {
  agent_1: 'analysing the source code',
  agent_2: 'creating the documentation package',
  agent_3: 'building the future-state brief',
  agent_4: 'preparing the architecture plan',
  agent_4_review: 'preparing the architecture review',
  agent_5: 'generating the ETL artifacts',
  analyse_code_agent: 'analysing the source code',
  architecture_agent: 'preparing the architecture plan',
  business_analysis_agent: 'building the future-state brief',
  document_code_agent: 'creating the documentation package',
  etl_developer_agent: 'generating the ETL artifacts',
};

export function safePipelineErrorMessage(error: PipelineErrorRecord) {
  const ownerKey = agentKeyForError(error);
  const owner = ownerKey ? agentLabels[ownerKey] : undefined;
  const task = ownerKey ? agentTasks[ownerKey] : undefined;
  const reason = safePipelineErrorReason(error);
  const failure = owner
    ? `${owner} failed${task ? ` while ${task}` : ' during execution'}.`
    : 'Pipeline execution failed.';
  const reasonText = reason
    ? ` Reason: ${withEndingPeriod(reason)}`
    : ` Error type: ${withEndingPeriod(displayEnumLabel(error.error_type) || 'Backend error')}`;
  const nextAction = nextActionForError(error);

  return `${failure}${reasonText} ${nextAction}`;
}

export function safePipelineErrorTitle(error: PipelineErrorRecord) {
  const owner = agentLabelForError(error);
  return owner ? `${owner} failed` : 'Pipeline execution failed';
}

export function safePipelineRequestErrorMessage() {
  return 'Backend request failed. Please retry or open the run details for diagnostics.';
}

export function safeHitlMessage(hitl?: HitlCurrentResponse) {
  if (!hitl?.pending) {
    return undefined;
  }

  if (hitl.gate_id === 'agent_4_review') {
    return 'Architecture Agent draft review is waiting. Review the draft to continue.';
  }

  if (hitl.gate_id === 'macro_review_gateway') {
    return 'Human review is waiting. Review the current macro gate to continue.';
  }

  return 'Human review is waiting. Submit a review decision to continue.';
}

function agentLabelForError(error: PipelineErrorRecord) {
  const ownerKey = agentKeyForError(error);
  return ownerKey ? agentLabels[ownerKey] : undefined;
}

function agentKeyForError(error: PipelineErrorRecord) {
  const candidates = [
    error.node_name,
    stringFromDetails(error.details, 'agent_name'),
    agentNameFromText(error.message),
  ].filter(Boolean);

  for (const candidate of candidates) {
    const normalized = normalizeAgentKey(String(candidate));
    if (agentLabels[normalized]) {
      return normalized;
    }
  }

  return undefined;
}

function safePipelineErrorReason(error: PipelineErrorRecord) {
  if (isAgent5SnapshotInterruption(error)) {
    return 'Agent 5 validation worker interrupted after publishing generated artifact snapshot.';
  }

  const candidates = [
    stringFromDetails(error.details, 'reason'),
    stringFromDetails(error.details, 'failure_reason'),
    stringFromDetails(error.details, 'message'),
    stringFromDetails(error.details, 'error'),
    stringFromDetails(error.details, 'exception'),
    stringFromDetails(error.details, 'detail'),
    stringFromDetails(error.details, 'cause'),
    error.message,
  ];

  for (const candidate of candidates) {
    const reason = cleanErrorReason(candidate, error);

    if (reason) {
      return reason;
    }
  }

  return undefined;
}

function nextActionForError(error: PipelineErrorRecord) {
  if (isAgent5SnapshotInterruption(error)) {
    return 'Generated artifacts are available. Resume Agent 5 once to regenerate the final validated package.';
  }

  return error.recoverable === false
    ? 'The run cannot continue until this backend issue is fixed.'
    : 'Fix the issue, refresh the run, then retry or resume the pipeline.';
}

export function isAgent5SnapshotInterruption(error: PipelineErrorRecord) {
  const message = [
    error.message,
    stringFromDetails(error.details, 'message'),
    stringFromDetails(error.details, 'reason'),
    stringFromDetails(error.details, 'original_error'),
  ]
    .filter(Boolean)
    .join(' ');

  return normalizeAgentKey(error.node_name ?? '') === 'agent_5'
    && message.includes('Agent 5 validation worker interrupted');
}

function stringFromDetails(details: PipelineErrorRecord['details'], key: string) {
  const value = details?.[key];
  return typeof value === 'string' ? value : undefined;
}

function agentNameFromText(message: string) {
  const match = message.match(/Agent '([^']+)' failed/i);
  return match?.[1];
}

function cleanErrorReason(value: string | undefined, error: PipelineErrorRecord) {
  if (!value) {
    return undefined;
  }

  const reason = replaceBackendEnumLabels(value)
    .replace(/Agent\s+'[^']+'\s+failed(?:\s*(?:with|because of|due to))?\s*[:.-]?\s*/i, '')
    .replace(/\bTraceback\b[\s\S]*/i, '')
    .replace(/File\s+"[^"]+",\s+line\s+\d+[\s\S]*/i, '')
    .replace(/\s+/g, ' ')
    .trim();

  if (!reason || reason.toLowerCase() === normalizeAgentKey(agentNameFromText(value) ?? '')) {
    return undefined;
  }

  if (looksLikeTechnicalPayload(reason)) {
    return displayEnumLabel(error.error_type) || 'Backend exception';
  }

  return truncateReason(reason);
}

function looksLikeTechnicalPayload(value: string) {
  return (
    /\b(traceback|completionusage|pydantic|stack trace|exceptiongroup)\b/i.test(value) ||
    /^[{[]/.test(value) ||
    /\b(?:File|at)\s+["\w./\\-]+:\d+/.test(value)
  );
}

function truncateReason(value: string) {
  return value.length > 220 ? `${value.slice(0, 217).trimEnd()}...` : value;
}

function withEndingPeriod(value: string) {
  return /[.!?]$/.test(value) ? value : `${value}.`;
}

function normalizeAgentKey(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
}
