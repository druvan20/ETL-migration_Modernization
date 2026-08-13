import type {
  ArtifactRefs,
  GateDecisionResponse,
  HitlCurrentResponse,
  PipelineErrorRecord,
  PipelineState,
  RunStatus,
  TargetConfig,
} from '@shared/api/pipeline';

export type PipelineStatus = 'blocked' | 'completed' | 'draft' | 'failed' | 'review' | 'running';

export type PipelineAction = {
  label: string;
  variant: 'danger' | 'primary' | 'outline';
};

export type Pipeline = {
  actions: PipelineAction[];
  agent?: string;
  artifactRefs?: ArtifactRefs;
  backendStatus?: RunStatus;
  createdAt?: string;
  environment: string;
  errors?: PipelineErrorRecord[];
  files?: number;
  gates?: Record<string, unknown>;
  hitl?: HitlCurrentResponse;
  id: string;
  lastDecision?: GateDecisionResponse;
  message?: string;
  name: string;
  owner: string;
  platform: string;
  progress?: number;
  state?: PipelineState;
  status: PipelineStatus;
  statusLabel: string;
  targetConfig: TargetConfig;
  updatedAt: string;
};
