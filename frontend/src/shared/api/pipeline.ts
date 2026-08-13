import { env } from '@shared/config/env';

type JsonValue = string | number | boolean | null | JsonObject | JsonValue[];
type JsonObject = { [key: string]: JsonValue };
type ApiRequestOptions = RequestInit & {
  timeoutMs?: number;
};

const artifactRequestTimeoutMs = 120000;

export type SourceConfig = {
  branch?: string;
  bucket?: string;
  credentials?: Record<string, unknown>;
  exclude_globs?: string[];
  include_globs?: string[];
  is_private?: boolean;
  path?: string;
  prefix?: string;
  provider?: string;
  repo_url?: string;
  type: 'cloud' | 'github' | 'git' | 'local';
};

export type TargetConfig = {
  output?: Record<string, unknown>;
  pipeline_name: string;
  scale_validation?: string;
  scheduler?: string;
  source: SourceConfig;
  source_system?: string;
  target_platform?: string;
};

export type RunStatus =
  | 'ANALYSING'
  | 'BLOCKED'
  | 'COMPLETED'
  | 'DESIGNING'
  | 'DOCUMENTING'
  | 'FAILED'
  | 'GENERATING'
  | 'INGESTING'
  | 'INITIALISED'
  | 'PENDING_REVIEW'
  | 'PLANNING';

export type ArtifactRefs = Record<string, string | null>;

export type PipelineErrorRecord = {
  details?: Record<string, unknown>;
  error_type: string;
  message: string;
  node_name?: string | null;
  recoverable?: boolean;
  timestamp?: string | null;
};

export type PipelineRunEvent = {
  details?: Record<string, unknown>;
  node_name: string;
  status: string;
  timestamp: string;
  trigger?: string;
};

export type PipelineState = {
  current_review_phase?: string | null;
  errors?: PipelineErrorRecord[];
  gates?: Record<string, unknown>;
  hitl_log?: unknown[];
  pipeline_run_history?: PipelineRunEvent[];
  rework_instruction?: Record<string, unknown> | null;
  target_config?: TargetConfig;
  [key: string]: unknown;
};

export type PipelineStartRequest = {
  entry_agent?: 'agent_1' | 'agent_2' | 'agent_3' | 'agent_4' | 'agent_5' | 'ingestion';
  invoked_by?: string;
  mode?: 'dev' | 'prod' | 'test';
  run_id?: string;
  stop_after_agent?: 'agent_1' | 'agent_2' | 'agent_3' | 'agent_4' | 'agent_5';
  target_config: TargetConfig;
  thread_id?: string;
  trace_context?: Record<string, unknown>;
};

export type PipelineStartResponse = {
  artifact_refs: ArtifactRefs;
  entry_node: string;
  errors: PipelineErrorRecord[];
  run_id: string;
  state_path: string;
  status: RunStatus;
  thread_id?: string | null;
  workspace_path?: string | null;
};

export type PipelineStatusResponse = {
  artifact_refs: ArtifactRefs;
  entry_agent: string;
  errors: PipelineErrorRecord[];
  gates: Record<string, unknown>;
  mode: string;
  run_id: string;
  state: PipelineState;
  status: RunStatus;
  stop_after_agent?: string | null;
  thread_id?: string | null;
  workspace_path?: string | null;
};

export type PipelineListResponse = {
  pipelines: PipelineStatusResponse[];
};

export type PipelineDeleteResponse = {
  deleted: boolean;
  run_id: string;
  workspace_path: string;
};

export type FilesystemDirectoryEntry = {
  name: string;
  path: string;
};

export type FilesystemDirectoryListing = {
  current_path: string;
  directories: FilesystemDirectoryEntry[];
  parent_path?: string | null;
  roots: FilesystemDirectoryEntry[];
};

export type LocalDirectoryUploadResponse = {
  display_path: string;
  file_count: number;
  source_path: string;
  total_bytes: number;
  upload_id: string;
};

export type ReviewArtifact = {
  artifact_ref?: string | null;
  artifact_type: string;
  description?: string | null;
  label: string;
  owner: string;
  required: boolean;
};

export type OpenQuestionStatus = 'ANSWERED' | 'DISMISSED' | 'OPEN';

export type OpenQuestionRecord = {
  answer?: string | null;
  answered_at?: string | null;
  answered_by?: string | null;
  artifact_ref?: string | null;
  blocking: boolean;
  created_at?: string | null;
  evidence_refs: string[];
  notes?: string | null;
  question: string;
  question_id: string;
  review_phase?: string | null;
  reviewer_roles: string[];
  section?: string | null;
  source_agent: string;
  status: OpenQuestionStatus;
  updated_at?: string | null;
};

export type HitlCurrentResponse = {
  allowed_decisions: DecisionType[];
  created_at?: string | null;
  feedback_impacts: FeedbackImpact[];
  gate_id?: string | null;
  gate_status?: string | null;
  latest_rework_instruction?: Record<string, unknown> | null;
  message: string;
  open_questions: OpenQuestionRecord[];
  pending: boolean;
  review_artifacts: ReviewArtifact[];
  review_phase?: string | null;
  review_scope: string[];
  run_id: string;
  status: RunStatus;
};

export type DecisionType = 'APPROVE' | 'ESCALATE' | 'REJECT' | 'REWORK';
export type FeedbackImpact =
  | 'ARCHITECTURE'
  | 'DOCUMENTATION'
  | 'FUTURE_STATE'
  | 'IMPLEMENTATION'
  | 'SOURCE_ANALYSIS';

export type FeedbackClassificationResponse = {
  confidence: number;
  gate_id: string;
  matched_keywords: string[];
  rationale: string;
  review_phase?: string | null;
  run_id: string;
  suggested_decision_type: DecisionType;
  suggested_feedback_impact: FeedbackImpact;
  suggested_target_agent: string;
};

export type ReviewAmendment = {
  artifact_ref?: string | null;
  comment?: string | null;
  current_value?: unknown;
  field_path?: string | null;
  requested_value?: unknown;
  section?: string | null;
};

export type HitlOpenQuestionAnswer = {
  answer: string;
  notes?: string;
  question_id: string;
  status?: OpenQuestionStatus;
};

export type GateDecisionRequest = {
  amendments?: ReviewAmendment[];
  decision_type: DecisionType;
  feedback_impact?: FeedbackImpact;
  notes?: string;
  open_question_answers?: HitlOpenQuestionAnswer[];
  reviewer: string;
  target_agent?: string;
};

export type GateDecisionResponse = {
  decision: DecisionType;
  gate_id: string;
  gate_status: string;
  message: string;
  next_action: string;
  next_node: string;
  pipeline_status: RunStatus;
  resume_required: boolean;
  review_phase?: string | null;
  run_id: string;
  state_path: string;
  status: string;
  target_agent?: string | null;
};

export type ResumeResponse = {
  artifact_refs: ArtifactRefs;
  errors: PipelineErrorRecord[];
  next_node: string;
  run_id: string;
  state_path: string;
  status: RunStatus;
};

export type PipelineArtifactContent = {
  artifact_key: string;
  artifact_ref: string;
  content: unknown;
  content_type: 'json' | 'text' | string;
};

export type PipelineSourceSnippet = {
  content: string;
  end_line: number;
  file_id: string;
  file_path: string;
  start_line: number;
};

export type PipelineStreamEvent = {
  category: 'artifact' | 'orchestrator' | 'status' | 'stream' | 'trace' | string;
  id: string;
  level: 'danger' | 'info' | 'success' | 'warning' | string;
  message: string;
  payload?: Record<string, unknown>;
  source: string;
  timestamp?: string | null;
  title: string;
};

export class PipelineApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'PipelineApiError';
    this.status = status;
  }
}

export async function startPipeline(request: PipelineStartRequest) {
  return apiRequest<PipelineStartResponse>('/pipeline/start', {
    body: JSON.stringify(request),
    method: 'POST',
  });
}

export async function getPipelineStatus(runId: string) {
  return apiRequest<PipelineStatusResponse>(`/pipeline/${encodeURIComponent(runId)}/status`);
}

export async function deletePipelineRun(runId: string, options: { force?: boolean } = {}) {
  const params = new URLSearchParams();

  if (options.force) {
    params.set('force', 'true');
  }

  return apiRequest<PipelineDeleteResponse>(`/pipeline/${encodeURIComponent(runId)}${params.size ? `?${params.toString()}` : ''}`, {
    method: 'DELETE',
  });
}

export async function listPipelineStatuses() {
  return apiRequest<PipelineListResponse>('/pipeline');
}

export async function listFilesystemDirectories(path?: string) {
  const params = new URLSearchParams();

  if (path) {
    params.set('path', path);
  }

  return apiRequest<FilesystemDirectoryListing>(`/filesystem/directories${params.size ? `?${params.toString()}` : ''}`);
}

export async function uploadLocalDirectory(files: FileList | File[]) {
  const body = new FormData();

  Array.from(files).forEach((file) => {
    const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
    body.append('files', file, relativePath);
  });

  return apiRequest<LocalDirectoryUploadResponse>('/filesystem/uploads/directory', {
    body,
    method: 'POST',
    timeoutMs: 300000,
  });
}

export async function getPipelineArtifact(runId: string, artifactKey: string) {
  return apiRequest<PipelineArtifactContent>(
    `/pipeline/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactKey)}`,
    { timeoutMs: artifactRequestTimeoutMs },
  );
}

export async function getPipelineArtifactByRef(runId: string, artifactRef: string, artifactKey = 'review_artifact') {
  const params = new URLSearchParams({
    artifact_key: artifactKey,
    artifact_ref: artifactRef,
  });

  return apiRequest<PipelineArtifactContent>(
    `/pipeline/${encodeURIComponent(runId)}/artifacts/by-ref?${params.toString()}`,
    { timeoutMs: artifactRequestTimeoutMs },
  );
}

export async function updatePipelineArtifact(runId: string, artifactKey: string, content: string) {
  return updatePipelineArtifactContent(
    `/pipeline/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactKey)}`,
    content,
  );
}

export async function updatePipelineArtifactByRef(runId: string, artifactRef: string, artifactKey: string, content: string) {
  const params = new URLSearchParams({
    artifact_key: artifactKey,
    artifact_ref: artifactRef,
  });

  return updatePipelineArtifactContent(`/pipeline/${encodeURIComponent(runId)}/artifacts/by-ref?${params.toString()}`, content);
}

async function updatePipelineArtifactContent(path: string, content: string) {
  const requestOptions: ApiRequestOptions = {
    body: JSON.stringify({ content }),
    method: 'PATCH',
    timeoutMs: artifactRequestTimeoutMs,
  };

  try {
    return await apiRequest<PipelineArtifactContent>(path, requestOptions);
  } catch (error) {
    if (!(error instanceof PipelineApiError) || error.status !== 405) {
      throw error;
    }
  }

  return apiRequest<PipelineArtifactContent>(path, {
    ...requestOptions,
    method: 'POST',
  });
}

export async function getPipelineSourceSnippet(runId: string, fileId: string, startLine = 1, endLine = 120) {
  const params = new URLSearchParams({
    end_line: String(endLine),
    file_id: fileId,
    start_line: String(startLine),
  });

  return apiRequest<PipelineSourceSnippet>(`/pipeline/${encodeURIComponent(runId)}/source-snippet?${params.toString()}`);
}

export async function getCurrentHitl(runId: string) {
  return apiRequest<HitlCurrentResponse>(`/pipeline/${encodeURIComponent(runId)}/hitl/current`);
}

export async function classifyFeedback(runId: string, feedback: string, gateId?: string | null, reviewPhase?: string | null) {
  const body: Record<string, unknown> = { feedback };

  if (gateId === 'human_gateway' || gateId === 'macro_review_gateway' || gateId === 'agent_4_review') {
    body.gate_id = gateId;
  }

  if (reviewPhase) {
    body.review_phase = reviewPhase;
  }

  return apiRequest<FeedbackClassificationResponse>(`/pipeline/${encodeURIComponent(runId)}/hitl/classify-feedback`, {
    body: JSON.stringify(body),
    method: 'POST',
  });
}

export async function submitGateDecision(runId: string, gateId: string, request: GateDecisionRequest) {
  return apiRequest<GateDecisionResponse>(
    `/pipeline/${encodeURIComponent(runId)}/hitl/${encodeURIComponent(gateId)}/decision`,
    {
      body: JSON.stringify(request),
      method: 'POST',
    },
  );
}

export async function resumePipeline(runId: string) {
  return apiRequest<ResumeResponse>(`/pipeline/${encodeURIComponent(runId)}/resume`, {
    method: 'POST',
  });
}

export async function downloadPipelineFinalPackage(runId: string) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), artifactRequestTimeoutMs);

  let response: Response;

  try {
    response = await fetch(`${env.apiBaseUrl}/pipeline/${encodeURIComponent(runId)}/artifacts/final-package.zip`, {
      headers: { Accept: 'application/zip' },
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new PipelineApiError('Backend request timed out while preparing the generated artifacts ZIP.', 408);
    }

    throw error;
  } finally {
    window.clearTimeout(timeout);
  }

  if (!response.ok) {
    throw new PipelineApiError(await responseErrorMessage(response), response.status);
  }

  return {
    blob: await response.blob(),
    filename: filenameFromContentDisposition(response.headers.get('Content-Disposition')) ?? `${runId}-agent5-generated-artifacts.zip`,
  };
}

export function createPipelineEventsSource(runId: string) {
  return new EventSource(`${env.apiBaseUrl}/pipeline/${encodeURIComponent(runId)}/events`);
}

function filenameFromContentDisposition(contentDisposition: string | null) {
  if (!contentDisposition) {
    return null;
  }

  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
  if (utf8Match) {
    return decodeURIComponent(utf8Match[1].trim());
  }

  const match = /filename="?([^";]+)"?/i.exec(contentDisposition);
  return match ? match[1].trim() : null;
}

async function apiRequest<T>(path: string, options: ApiRequestOptions = {}) {
  const { timeoutMs = 30000, ...requestOptions } = options;
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  const hasJsonBody = requestOptions.body && !(requestOptions.body instanceof FormData);

  requestOptions.signal?.addEventListener('abort', () => controller.abort(), { once: true });

  let response: Response;

  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      ...requestOptions,
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        ...(hasJsonBody ? { 'Content-Type': 'application/json' } : {}),
        ...requestOptions.headers,
      },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new PipelineApiError('Backend request timed out. Check that the API container is responding.', 408);
    }

    throw error;
  } finally {
    window.clearTimeout(timeout);
  }

  if (!response.ok) {
    throw new PipelineApiError(await responseErrorMessage(response), response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

async function responseErrorMessage(response: Response) {
  try {
    const payload = (await response.json()) as { detail?: unknown; message?: unknown };
    const detail = payload.detail ?? payload.message;

    if (typeof detail === 'string') {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (typeof item === 'string') {
            return item;
          }

          if (item && typeof item === 'object' && 'msg' in item) {
            return String(item.msg);
          }

          return JSON.stringify(item);
        })
        .join('; ');
    }

    if (detail) {
      return JSON.stringify(detail);
    }
  } catch {
    return response.statusText || 'Backend request failed.';
  }

  return response.statusText || 'Backend request failed.';
}
