import { useCallback, useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useNavigate, useParams, useSearchParams } from 'react-router-dom';

import { AppProvider } from '@app/providers';
import { AuthenticatedLayout } from '@layouts/AuthenticatedLayout';
// import { LoginPage } from '@pages/LoginPage';
import { NewMigrationPage } from '@pages/NewMigrationPage';
import { PipelineDetailPage } from '@pages/PipelineDetailPage';
import { PipelinesPage } from '@pages/PipelinesPage';
import {
  deletePipelineRun,
  getCurrentHitl,
  getPipelineStatus,
  listPipelineStatuses,
  PipelineApiError,
  resumePipeline,
  startPipeline,
  submitGateDecision,
  type GateDecisionRequest,
  type HitlCurrentResponse,
  type PipelineStatusResponse,
  type RunStatus,
} from '@shared/api/pipeline';
import { loadStoredPipelines, saveStoredPipelines } from '@shared/lib/pipelineStorage';
import { displayRunStatusLabel } from '@shared/lib/pipelineLabels';
import { safeHitlMessage, safePipelineErrorMessage, safePipelineRequestErrorMessage } from '@shared/lib/pipelineMessages';
import type { Pipeline } from '@shared/types/pipeline';

const activeBackendStatuses = new Set<RunStatus>([
  'ANALYSING',
  'DESIGNING',
  'DOCUMENTING',
  'GENERATING',
  'INGESTING',
  'INITIALISED',
  'PLANNING',
]);

type PipelineRouteProps = {
  onRefreshPipeline: (pipelineId: string) => Promise<void>;
  onRunPipeline: (pipelineId: string) => void;
  onResumePipeline: (pipelineId: string) => Promise<void>;
  onSubmitHitlDecision: (
    pipelineId: string,
    gateId: string,
    request: GateDecisionRequest,
    autoResume: boolean,
  ) => Promise<void>;
  phase?: 'analysis' | 'artifacts' | 'documentation' | 'future-state' | 'ingestion' | 'migration-plan' | 'review-gate' | 'workflow';
  pipelines: Pipeline[];
};

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AppProvider>
  );
}

function PipelineRoute({
  onRefreshPipeline,
  onResumePipeline,
  onRunPipeline,
  onSubmitHitlDecision,
  phase = 'workflow',
  pipelines,
}: PipelineRouteProps) {
  const navigate = useNavigate();
  const { pipelineId, reviewGateId } = useParams();
  const [searchParams] = useSearchParams();
  const selectedPipeline = pipelines.find((pipeline) => pipeline.id === pipelineId);
  const reviewGatePhase = normalizeReviewGatePhase(searchParams.get('phase'));

  if (!selectedPipeline) {
    return <Navigate replace to="/pipelines" />;
  }

  return (
    <PipelineDetailPage
      onBack={() => navigate('/pipelines')}
      onOpenAnalysis={() => navigate(`/pipelines/${selectedPipeline.id}/analysis`)}
      onOpenArtifacts={() => navigate(`/pipelines/${selectedPipeline.id}/artifacts`)}
      onOpenDocumentation={() => navigate(`/pipelines/${selectedPipeline.id}/documentation`)}
      onOpenFutureState={() => navigate(`/pipelines/${selectedPipeline.id}/future-state`)}
      onOpenIngestion={() => navigate(`/pipelines/${selectedPipeline.id}/ingestion`)}
      onOpenMigrationPlan={() => navigate(`/pipelines/${selectedPipeline.id}/migration-plan`)}
      onOpenReviewGate={(gateId, reviewPhase) => {
        const phaseQuery = reviewPhase ? `?phase=${encodeURIComponent(reviewPhase)}` : '';

        navigate(`/pipelines/${selectedPipeline.id}/review-gates/${gateId}${phaseQuery}`);
      }}
      onOpenWorkflow={() => navigate(`/pipelines/${selectedPipeline.id}`)}
      onRefreshPipeline={onRefreshPipeline}
      onResumePipeline={onResumePipeline}
      onRunPipeline={onRunPipeline}
      onSubmitHitlDecision={onSubmitHitlDecision}
      phase={phase}
      pipeline={selectedPipeline}
      reviewGateId={reviewGateId}
      reviewGatePhase={reviewGatePhase}
    />
  );
}

function AppRoutes() {
  const navigate = useNavigate();
  // const [isSignedIn, setIsSignedIn] = useState(false);
  const [pipelines, setPipelines] = useState<Pipeline[]>(() => loadStoredPipelines());
  const [newPipelineId, setNewPipelineId] = useState<string | null>(null);
  const setPipelineFailure = useCallback((pipelineId: string) => {
    setPipelines((currentPipelines) =>
      currentPipelines.map((pipeline) =>
        pipeline.id === pipelineId
          ? {
              ...pipeline,
              actions: actionsForStatus('failed'),
              environment: 'Failed',
              message: safePipelineRequestErrorMessage(),
              progress: undefined,
              status: 'failed',
              statusLabel: 'Request Failed',
              updatedAt: formatUpdatedAt(),
            }
          : pipeline,
      ),
    );
  }, []);
  const setPipelineRefreshFailure = useCallback((pipelineId: string) => {
    setPipelines((currentPipelines) =>
      currentPipelines.map((pipeline) => {
        if (pipeline.id !== pipelineId) {
          return pipeline;
        }

        const restoredStatus = pipeline.backendStatus ? toPipelineStatus(pipeline.backendStatus, pipeline.hitl) : pipeline.status;

        return {
          ...pipeline,
          actions: actionsForStatus(restoredStatus),
          agent: pipeline.backendStatus ? agentForRunStatus(pipeline.backendStatus) : pipeline.agent,
          environment: environmentForStatus(restoredStatus),
          message: safePipelineRequestErrorMessage(),
          progress: pipeline.backendStatus ? progressForRunStatus(pipeline.backendStatus) : pipeline.progress,
          status: restoredStatus,
          statusLabel: pipeline.backendStatus ? labelForRunStatus(pipeline.backendStatus, pipeline.hitl) : pipeline.statusLabel,
          updatedAt: formatUpdatedAt(),
        };
      }),
    );
  }, []);

  useEffect(() => {
    saveStoredPipelines(pipelines);
  }, [pipelines]);

  useEffect(() => {
    // Login is bypassed for now, so hydrate saved backend pipelines immediately.
    // if (!isSignedIn) {
    //   return;
    // }

    let cancelled = false;

    const hydrateSavedPipelines = async () => {
      try {
        const response = await listPipelineStatuses();
        const hitlEntries = await Promise.all(
          response.pipelines.map(async (status) => {
            if (status.status !== 'PENDING_REVIEW') {
              return [status.run_id, undefined] as const;
            }

            try {
              return [status.run_id, await getCurrentHitl(status.run_id)] as const;
            } catch {
              return [status.run_id, undefined] as const;
            }
          }),
        );

        if (cancelled) {
          return;
        }

        setPipelines((currentPipelines) =>
          mergePersistedPipelineStatuses(currentPipelines, response.pipelines, new Map(hitlEntries)),
        );
      } catch {
        return;
      }
    };

    void hydrateSavedPipelines();

    return () => {
      cancelled = true;
    };
  }, []);

  const createPipeline = (pipeline: Pipeline) => {
    setPipelines((currentPipelines) => [pipeline, ...currentPipelines]);
    setNewPipelineId(pipeline.id);
    navigate('/pipelines');
  };

  const refreshPipeline = useCallback(
    async (pipelineId: string, options?: { ignoreMissing?: boolean }) => {
      try {
        const status = await getPipelineStatus(pipelineId);
        let hitl: HitlCurrentResponse | undefined;

        try {
          hitl = await getCurrentHitl(pipelineId);
        } catch {
          hitl = undefined;
        }

        setPipelines((currentPipelines) =>
          currentPipelines.map((pipeline) =>
            pipeline.id === pipelineId ? mergePipelineStatus(pipeline, status, hitl) : pipeline,
          ),
        );
      } catch (error) {
        if (options?.ignoreMissing && error instanceof PipelineApiError && error.status === 404) {
          setPipelines((currentPipelines) => currentPipelines.filter((pipeline) => pipeline.id !== pipelineId));
          setNewPipelineId((currentId) => (currentId === pipelineId ? null : currentId));
          return;
        }

        setPipelineRefreshFailure(pipelineId);
      }
    },
    [setPipelineRefreshFailure],
  );

  const runPipeline = async (pipelineId: string) => {
    const pipeline = pipelines.find((item) => item.id === pipelineId);

    if (!pipeline) {
      return;
    }

    setPipelines((currentPipelines) =>
      currentPipelines.map((item) =>
        item.id === pipelineId
          ? markPipelineBusy(item, {
              agent: 'Analyse Code Agent',
              environment: 'Running',
              message: 'Starting backend orchestrator.',
              progress: 12,
              statusLabel: 'Starting',
            })
          : item,
      ),
    );

    try {
      await startPipeline({
        entry_agent: 'agent_1',
        invoked_by: pipeline.owner,
        run_id: pipeline.id,
        target_config: pipeline.targetConfig,
        trace_context: { frontend: 'vite' },
      });
      await refreshPipeline(pipeline.id);
    } catch {
      setPipelineFailure(pipelineId);
    }
  };

  const deletePipeline = async (pipeline: Pipeline) => {
    const forceDelete = shouldPollPipeline(pipeline);

    const confirmed = window.confirm(
      forceDelete
        ? [
            `Delete active pipeline "${pipeline.name}"?`,
            '',
            `This pipeline is currently shown as ${pipeline.backendStatus ? displayRunStatusLabel(pipeline.backendStatus) : pipeline.statusLabel}.`,
            'This removes the saved run and generated workspace artifacts. Use this for stale or intentionally cancelled runs.',
          ].join('\n')
        : `Delete pipeline "${pipeline.name}"?\n\nThis removes the saved run and generated workspace artifacts.`,
    );

    if (!confirmed) {
      return;
    }

    try {
      if (pipeline.backendStatus) {
        await deletePipelineRun(pipeline.id, { force: forceDelete });
      }

      setPipelines((currentPipelines) => currentPipelines.filter((item) => item.id !== pipeline.id));
      setNewPipelineId((currentId) => (currentId === pipeline.id ? null : currentId));
    } catch (error) {
      if (error instanceof PipelineApiError && error.status === 404) {
        setPipelines((currentPipelines) => currentPipelines.filter((item) => item.id !== pipeline.id));
        setNewPipelineId((currentId) => (currentId === pipeline.id ? null : currentId));
        return;
      }

      window.alert(safePipelineRequestErrorMessage());
    }
  };

  const resumeRun = async (pipelineId: string) => {
    setPipelines((currentPipelines) =>
      currentPipelines.map((pipeline) =>
        pipeline.id === pipelineId
          ? markPipelineBusy(pipeline, {
              environment: 'Running',
              message: 'Resuming backend orchestrator.',
              progress: 35,
              statusLabel: 'Resuming',
            })
          : pipeline,
      ),
    );

    try {
      await resumePipeline(pipelineId);
      await refreshPipeline(pipelineId);
    } catch {
      setPipelineFailure(pipelineId);
    }
  };

  useEffect(() => {
    const activePipelineIds = pipelines.filter(shouldPollPipeline).map((pipeline) => pipeline.id);

    if (!activePipelineIds.length) {
      return;
    }

    const intervalId = window.setInterval(() => {
      for (const pipelineId of activePipelineIds) {
        void refreshPipeline(pipelineId, { ignoreMissing: true });
      }
    }, 2500);

    return () => window.clearInterval(intervalId);
  }, [pipelines, refreshPipeline]);

  const submitDecision = async (
    pipelineId: string,
    gateId: string,
    request: GateDecisionRequest,
    autoResume: boolean,
  ) => {
    setPipelines((currentPipelines) =>
      currentPipelines.map((pipeline) =>
        pipeline.id === pipelineId
          ? markPipelineBusy(pipeline, {
              environment: 'Review',
              message: 'Submitting reviewer decision.',
              progress: pipeline.progress,
              statusLabel: 'Submitting Review',
            })
          : pipeline,
      ),
    );

    try {
      const decision = await submitGateDecision(pipelineId, gateId, request);

      setPipelines((currentPipelines) =>
        currentPipelines.map((pipeline) => (pipeline.id === pipelineId ? { ...pipeline, lastDecision: decision } : pipeline)),
      );

      if (autoResume && decision.resume_required && decision.next_action === 'call_resume') {
        await resumePipeline(pipelineId);
      }

      await refreshPipeline(pipelineId);
    } catch {
      setPipelineFailure(pipelineId);
    }
  };

  // SSO/login page is temporarily bypassed so the app opens directly to the
  // authenticated pipeline dashboard.
  // if (!isSignedIn) {
  //   return (
  //     <LoginPage
  //       onSignIn={() => {
  //         setIsSignedIn(true);
  //         navigate('/pipelines', { replace: true });
  //       }}
  //     />
  //   );
  // }

  const openNotificationPipeline = (pipeline: Pipeline) => {
    const gateId = pipeline.hitl?.pending ? pipeline.hitl.gate_id : null;

    if (gateId) {
      navigate(`/pipelines/${pipeline.id}/review-gates/${gateId}`);
      return;
    }

    navigate(`/pipelines/${pipeline.id}`);
  };

  return (
    <AuthenticatedLayout onOpenNotificationPipeline={openNotificationPipeline} onOpenPipelines={() => navigate('/pipelines')} pipelines={pipelines}>
      <Routes>
        <Route index element={<Navigate replace to="/pipelines" />} />
        <Route path="/pipelines" element={
            <PipelinesPage
              items={pipelines}
              newPipelineId={newPipelineId}
              onDeletePipeline={(pipeline) => void deletePipeline(pipeline)}
              onNewMigration={() => {
                setNewPipelineId(null);
                navigate('/migrations/new');
              }}
              onOpenArtifacts={(pipelineId) => navigate(`/pipelines/${pipelineId}/artifacts`)}
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onViewPipeline={(pipelineId) => navigate(`/pipelines/${pipelineId}`)}
            />
          }
        />
        <Route path="/migrations/new" element={<NewMigrationPage onClose={() => navigate('/pipelines')} onCreate={createPipeline} />} />
        <Route
          path="/pipelines/:pipelineId"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/ingestion"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="ingestion"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/analysis"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="analysis"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/documentation"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="documentation"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/future-state"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="future-state"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/migration-plan"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="migration-plan"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/artifacts"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="artifacts"
              pipelines={pipelines}
            />
          }
        />
        <Route
          path="/pipelines/:pipelineId/review-gates/:reviewGateId"
          element={
            <PipelineRoute
              onRefreshPipeline={refreshPipeline}
              onResumePipeline={resumeRun}
              onRunPipeline={runPipeline}
              onSubmitHitlDecision={submitDecision}
              phase="review-gate"
              pipelines={pipelines}
            />
          }
        />
        <Route path="*" element={<Navigate replace to="/pipelines" />} />
      </Routes>
    </AuthenticatedLayout>
  );
}

function normalizeReviewGatePhase(value?: string | null) {
  return value === 'ARCHITECTURE' || value === 'FUTURE_STATE' || value === 'IMPLEMENTATION' ? value : undefined;
}

function mergePersistedPipelineStatuses(
  currentPipelines: Pipeline[],
  statuses: PipelineStatusResponse[],
  hitlByRunId: Map<string, HitlCurrentResponse | undefined>,
) {
  const existingById = new Map(currentPipelines.map((pipeline) => [pipeline.id, pipeline]));
  const persistedRunIds = new Set(statuses.map((status) => status.run_id));
  const restoredById = new Map(
    statuses.map((status) => [
      status.run_id,
      mergePipelineStatus(existingById.get(status.run_id) ?? pipelineFromStatusResponse(status), status, hitlByRunId.get(status.run_id)),
    ]),
  );
  const existingPipelines = currentPipelines
    .filter((pipeline) => !pipeline.backendStatus || persistedRunIds.has(pipeline.id))
    .map((pipeline) => restoredById.get(pipeline.id) ?? pipeline);
  const newRestoredPipelines = statuses
    .filter((status) => !existingById.has(status.run_id))
    .map((status) => restoredById.get(status.run_id) ?? pipelineFromStatusResponse(status));

  return [...existingPipelines, ...newRestoredPipelines];
}

function pipelineFromStatusResponse(response: PipelineStatusResponse): Pipeline {
  const targetConfig = targetConfigFromStatusResponse(response);
  const status = toPipelineStatus(response.status);

  return {
    actions: actionsForStatus(status),
    agent: agentForRunStatus(response.status),
    artifactRefs: response.artifact_refs,
    backendStatus: response.status,
    createdAt: createdAtForStatusResponse(response),
    environment: environmentForStatus(status),
    errors: response.errors,
    gates: response.gates,
    id: response.run_id,
    name: targetConfig.pipeline_name || response.run_id,
    owner: ownerForStatusResponse(response),
    platform: targetConfig.target_platform || 'Target platform',
    progress: progressForRunStatus(response.status),
    state: response.state,
    status,
    statusLabel: labelForRunStatus(response.status),
    targetConfig,
    updatedAt: updatedAtForStatusResponse(response) ?? createdAtForStatusResponse(response) ?? 'Unknown',
  };
}

function targetConfigFromStatusResponse(response: PipelineStatusResponse): Pipeline['targetConfig'] {
  const targetConfig = response.state.target_config;

  if (targetConfig?.source?.type) {
    return {
      ...targetConfig,
      pipeline_name: targetConfig.pipeline_name || response.run_id,
      source_system: targetConfig.source_system || 'Unknown source',
      target_platform: targetConfig.target_platform || 'Target platform',
    };
  }

  return {
    pipeline_name: response.run_id,
    source: {
      path: '',
      type: 'local',
    },
    source_system: 'Unknown source',
    target_platform: 'Target platform',
  };
}

function ownerForStatusResponse(response: PipelineStatusResponse) {
  const bootstrapEvent = response.state.pipeline_run_history?.find((event) => event.node_name === 'bootstrap');

  if (bootstrapEvent?.trigger && bootstrapEvent.trigger !== 'bootstrap') {
    return bootstrapEvent.trigger;
  }

  return 'Restored run';
}

function createdAtForStatusResponse(response: PipelineStatusResponse, fallback?: string) {
  const timestamp = earliestTimestamp(response.state.pipeline_run_history?.map((event) => event.timestamp));

  return timestamp ? formatTimestamp(timestamp) : fallback;
}

function updatedAtForStatusResponse(response: PipelineStatusResponse, fallback?: string) {
  const timestamp = latestTimestamp([
    ...(response.state.pipeline_run_history?.map((event) => event.timestamp) ?? []),
    ...response.errors.map((error) => error.timestamp),
  ]);

  return timestamp ? formatTimestamp(timestamp) : fallback;
}

function markPipelineBusy(pipeline: Pipeline, overrides: Partial<Pipeline>): Pipeline {
  return {
    ...pipeline,
    actions: actionsForStatus('running'),
    environment: overrides.environment ?? pipeline.environment,
    message: overrides.message,
    progress: overrides.progress,
    status: 'running',
    statusLabel: overrides.statusLabel ?? 'Running',
    updatedAt: 'in progress',
    ...(overrides.agent ? { agent: overrides.agent } : {}),
  };
}

function mergePipelineStatus(pipeline: Pipeline, response: PipelineStatusResponse, hitl?: HitlCurrentResponse): Pipeline {
  const status = toPipelineStatus(response.status, hitl);
  const firstError = response.errors[0];

  return {
    ...pipeline,
    actions: actionsForStatus(status),
    agent: agentForRunStatus(response.status),
    artifactRefs: response.artifact_refs,
    backendStatus: response.status,
    environment: environmentForStatus(status),
    errors: response.errors,
    gates: response.gates,
    hitl,
    lastDecision: hitl?.pending || response.status !== 'PENDING_REVIEW' ? undefined : pipeline.lastDecision,
    message: firstError ? safePipelineErrorMessage(firstError) : safeHitlMessage(hitl),
    progress: progressForRunStatus(response.status),
    state: response.state,
    status,
    statusLabel: labelForRunStatus(response.status, hitl),
    createdAt: createdAtForStatusResponse(response, pipeline.createdAt) ?? pipeline.createdAt,
    updatedAt: updatedAtForStatusResponse(response, pipeline.updatedAt) ?? pipeline.updatedAt,
  };
}

function toPipelineStatus(status: RunStatus, hitl?: HitlCurrentResponse): Pipeline['status'] {
  if (status === 'COMPLETED') {
    return 'completed';
  }

  if (status === 'FAILED') {
    return 'failed';
  }

  if (status === 'BLOCKED') {
    return 'blocked';
  }

  if (status === 'PENDING_REVIEW' || hitl?.pending) {
    return 'review';
  }

  return 'running';
}

function actionsForStatus(status: Pipeline['status']) {
  if (status === 'draft') {
    return [
      { label: 'Run Pipeline', variant: 'primary' as const },
      { label: 'View', variant: 'outline' as const },
      { label: 'Delete', variant: 'danger' as const },
    ];
  }

  if (status === 'review') {
    return [
      { label: 'Review Now', variant: 'primary' as const },
      { label: 'Refresh', variant: 'outline' as const },
      { label: 'Delete', variant: 'danger' as const },
    ];
  }

  return [
    { label: 'View', variant: 'outline' as const },
    { label: 'Refresh', variant: 'outline' as const },
    { label: 'Delete', variant: 'danger' as const },
  ];
}

function labelForRunStatus(status: RunStatus, hitl?: HitlCurrentResponse) {
  if (hitl?.pending) {
    return 'Awaiting Human Review';
  }

  return displayRunStatusLabel(status);
}

function environmentForStatus(status: Pipeline['status']) {
  const labels: Record<Pipeline['status'], string> = {
    blocked: 'Blocked',
    completed: 'Complete',
    draft: 'Draft',
    failed: 'Failed',
    review: 'Review',
    running: 'Running',
  };

  return labels[status];
}

function progressForRunStatus(status: RunStatus) {
  const progress: Record<RunStatus, number | undefined> = {
    ANALYSING: 22,
    BLOCKED: undefined,
    COMPLETED: 100,
    DESIGNING: 55,
    DOCUMENTING: 42,
    FAILED: undefined,
    GENERATING: 84,
    INGESTING: 14,
    INITIALISED: 8,
    PENDING_REVIEW: undefined,
    PLANNING: 70,
  };

  return progress[status];
}

function agentForRunStatus(status: RunStatus) {
  const agents: Partial<Record<RunStatus, string>> = {
    ANALYSING: 'Analyse Code Agent',
    DESIGNING: 'Business Analysis & Future-State Agent',
    DOCUMENTING: 'Document Code Agent',
    GENERATING: 'ETL Developer Agent',
    INGESTING: 'Analyse Code Agent',
    PLANNING: 'Architecture Agent',
  };

  return agents[status];
}

function shouldPollPipeline(pipeline: Pipeline) {
  return pipeline.status === 'running' || Boolean(pipeline.backendStatus && activeBackendStatuses.has(pipeline.backendStatus));
}

function formatUpdatedAt() {
  return formatTimestamp();
}

function earliestTimestamp(values: Array<string | null | undefined> = []) {
  return selectedTimestamp(values, 'earliest');
}

function latestTimestamp(values: Array<string | null | undefined> = []) {
  return selectedTimestamp(values, 'latest');
}

function selectedTimestamp(values: Array<string | null | undefined>, direction: 'earliest' | 'latest') {
  const timestamps = values
    .map((value) => {
      if (!value) {
        return null;
      }

      const time = new Date(value).getTime();

      return Number.isNaN(time) ? null : { time, value };
    })
    .filter((entry): entry is { time: number; value: string } => entry !== null);

  if (!timestamps.length) {
    return undefined;
  }

  return timestamps.reduce((selected, current) =>
    direction === 'earliest'
      ? current.time < selected.time
        ? current
        : selected
      : current.time > selected.time
        ? current
        : selected,
  ).value;
}

function formatTimestamp(value?: string | null) {
  const date = value ? new Date(value) : new Date();
  const safeDate = Number.isNaN(date.getTime()) ? new Date() : date;

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(safeDate);
}
