import type { DecisionType, FeedbackImpact, RunStatus } from '@shared/api/pipeline';

const runStatusLabels: Record<RunStatus, string> = {
  ANALYSING: 'Analyse Code Agent running',
  BLOCKED: 'Blocked',
  COMPLETED: 'Completed',
  DESIGNING: 'Business Analysis & Future-State Agent running',
  DOCUMENTING: 'Document Code Agent running',
  FAILED: 'Failed',
  GENERATING: 'ETL Developer Agent running',
  INGESTING: 'Ingesting source',
  INITIALISED: 'Initialized',
  PENDING_REVIEW: 'Awaiting review',
  PLANNING: 'Architecture Agent running',
};

const eventStatusLabels: Record<string, string> = {
  ANSWERED: 'Answered',
  BLOCKED: 'Blocked',
  COMPLETED: 'Completed',
  DISMISSED: 'Dismissed',
  FAILED: 'Failed',
  INITIALISED: 'Initialized',
  NOT_STARTED: 'Not started',
  OPEN: 'Open',
  PASSED: 'Passed',
  PENDING: 'Pending',
  PENDING_REVIEW: 'Awaiting review',
  REWORK_REQUESTED: 'Rework requested',
  STARTED: 'Started',
};

const decisionLabels: Record<DecisionType, string> = {
  APPROVE: 'Approve',
  ESCALATE: 'Escalate',
  REJECT: 'Reject',
  REWORK: 'Request rework',
};

const feedbackImpactLabels: Record<FeedbackImpact, string> = {
  ARCHITECTURE: 'Architecture',
  DOCUMENTATION: 'Documentation',
  FUTURE_STATE: 'Future-state',
  IMPLEMENTATION: 'Implementation',
  SOURCE_ANALYSIS: 'Source analysis',
};

const reviewPhaseLabels: Record<string, string> = {
  ARCHITECTURE: 'Architecture',
  FUTURE_STATE: 'Future-state',
  IMPLEMENTATION: 'Implementation',
};

const visibleEnumLabels: Record<string, string> = {
  ...runStatusLabels,
  ...eventStatusLabels,
  ...decisionLabels,
  ...feedbackImpactLabels,
  ...reviewPhaseLabels,
};

export function displayRunStatusLabel(status?: RunStatus | string | null) {
  return labelFromMap(status, runStatusLabels);
}

export function displayRunEventStatusLabel(status?: string | null) {
  return labelFromMap(status, eventStatusLabels);
}

export function displayGateStatusLabel(status?: string | null) {
  return labelFromMap(status, eventStatusLabels);
}

export function displayDecisionTypeLabel(decision?: DecisionType | string | null) {
  return labelFromMap(decision, decisionLabels);
}

export function displayFeedbackImpactLabel(impact?: FeedbackImpact | string | null) {
  return labelFromMap(impact, feedbackImpactLabels);
}

export function displayReviewPhaseLabel(reviewPhase?: string | null) {
  return labelFromMap(reviewPhase, reviewPhaseLabels);
}

export function displayEnumLabel(value?: string | null) {
  if (!value) {
    return '';
  }

  return visibleEnumLabels[value] ?? titleCase(value);
}

export function replaceBackendEnumLabels(text: string) {
  return Object.entries(visibleEnumLabels)
    .sort(([left], [right]) => right.length - left.length)
    .reduce(
      (currentText, [enumValue, label]) =>
        currentText.replace(new RegExp(`\\b${escapeRegExp(enumValue)}\\b`, 'g'), label),
      text,
    );
}

function labelFromMap<T extends string>(value: T | string | null | undefined, labels: Partial<Record<T, string>>) {
  if (!value) {
    return '';
  }

  return labels[value as T] ?? titleCase(value);
}

function titleCase(value: string) {
  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
