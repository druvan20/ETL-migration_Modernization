import FolderOpenOutlinedIcon from '@mui/icons-material/FolderOpenOutlined';
import ReportProblemOutlinedIcon from '@mui/icons-material/ReportProblemOutlined';
import type { KeyboardEvent, MouseEvent } from 'react';

import { PipelineStatusIcon } from '@components/atoms';
import { cn } from '@shared/lib/cn';
import { safeHitlMessage, safePipelineErrorMessage, safePipelineErrorTitle } from '@shared/lib/pipelineMessages';
import type { Pipeline, PipelineAction, PipelineStatus } from '@shared/types/pipeline';

import styles from './PipelineList.module.scss';

type PipelineListProps = {
  items: Pipeline[];
  onAction: (pipeline: Pipeline, actionLabel: string) => void;
};

const statusClass: Record<PipelineStatus, string> = {
  blocked: styles.blocked,
  completed: styles.completed,
  draft: styles.draft,
  failed: styles.failed,
  review: styles.review,
  running: styles.running,
};

const messageToneClass = {
  danger: styles.dangerMessage,
  info: styles.infoMessage,
  warning: styles.warningMessage,
};

const emptyManifestMessage = 'Manifest must contain at least one job';
const retryArchitectureAgentLabel = 'Retry Architecture Agent';

export function PipelineList({ items, onAction }: PipelineListProps) {
  const handleCardKeyDown = (event: KeyboardEvent<HTMLElement>, pipeline: Pipeline) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onAction(pipeline, 'View');
    }
  };

  const handleActionClick = (event: MouseEvent<HTMLButtonElement>, pipeline: Pipeline, actionLabel: string) => {
    event.stopPropagation();
    onAction(pipeline, actionLabel);
  };

  return (
    <section className={styles.grid} aria-label="Pipelines">
      {items.length ? (
        items.map((pipeline) => {
          const actions = actionsForPipelineCard(pipeline);
          const cardMessage = messageForPipelineCard(pipeline);
          const createdAt = pipeline.createdAt ?? pipeline.updatedAt;
          const outputLocation = outputLocationForPipeline(pipeline);

          return (
            <article
              aria-label={`View pipeline ${pipeline.name}`}
              className={cn(styles.card, styles[`${pipeline.status}Card`])}
              key={pipeline.id}
              onClick={() => onAction(pipeline, 'View')}
              onKeyDown={(event) => handleCardKeyDown(event, pipeline)}
              role="button"
              tabIndex={0}
            >
              <div className={styles.cardHeader}>
                <PipelineStatusIcon status={pipeline.status} />
                <div className={styles.titleBlock}>
                  <h2>{pipeline.name}</h2>
                  <span className={cn(styles.statusPill, statusClass[pipeline.status])}>{pipeline.statusLabel}</span>
                </div>
              </div>

              <dl className={styles.metaGrid}>
                <div>
                  <dt>Target</dt>
                  <dd>{pipeline.platform}</dd>
                </div>
                <div>
                  <dt>Created</dt>
                  <dd>{createdAt}</dd>
                </div>
              </dl>

              {outputLocation ? (
                <button
                  aria-label={`Open generated artifacts for ${pipeline.name}`}
                  className={styles.artifactsLinkBox}
                  onClick={(event) => handleActionClick(event, pipeline, 'Open Artifacts')}
                  onKeyDown={(event) => event.stopPropagation()}
                  title={outputLocation}
                  type="button"
                >
                  <FolderOpenOutlinedIcon aria-hidden="true" fontSize="small" />
                  <span>
                    <strong>Generated Artifacts</strong>
                    <small>Open output package</small>
                  </span>
                </button>
              ) : null}

              {cardMessage ? (
                <div className={cn(styles.message, messageToneClass[cardMessage.tone])}>
                  <ReportProblemOutlinedIcon aria-hidden="true" fontSize="inherit" />
                  <div>
                    <strong>{cardMessage.title}</strong>
                    <span>{cardMessage.body}</span>
                  </div>
                </div>
              ) : null}

              <div className={styles.cardFooter}>
                {actions.length ? (
                  <div className={styles.actions}>
                    {actions.map((action) => (
                      <button
                        className={
                          action.variant === 'primary'
                            ? styles.primaryAction
                            : action.variant === 'danger'
                              ? styles.dangerAction
                              : styles.action
                        }
                        key={action.label}
                        onClick={(event) => handleActionClick(event, pipeline, action.label)}
                        type="button"
                      >
                        {action.label}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            </article>
          );
        })
      ) : (
        <p className={styles.empty}>No pipelines match the current filters.</p>
      )}
    </section>
  );
}

function actionsForPipelineCard(pipeline: Pipeline): PipelineAction[] {
  const actions = pipeline.actions.some((action) => action.label === 'Delete')
    ? pipeline.actions
    : [...pipeline.actions, { label: 'Delete', variant: 'danger' as const }];
  const retryAction = retryActionForPipeline(pipeline);

  if (!retryAction || actions.some((action) => action.label === retryAction.label)) {
    return actions;
  }

  const deleteAction = actions.find((action) => action.label === 'Delete');
  const otherActions = actions.filter((action) => action.label !== 'Delete');

  return deleteAction ? [retryAction, ...otherActions, deleteAction] : [retryAction, ...otherActions];
}

function retryActionForPipeline(pipeline: Pipeline): PipelineAction | null {
  if (isRetryableAgent4ManifestFailure(pipeline)) {
    return { label: retryArchitectureAgentLabel, variant: 'primary' };
  }

  return null;
}

function isRetryableAgent4ManifestFailure(pipeline: Pipeline) {
  if (pipeline.status !== 'failed' && pipeline.backendStatus !== 'FAILED') {
    return false;
  }

  return Boolean(
    pipeline.errors?.some(
      (error) =>
        error.node_name === 'agent_4' &&
        error.error_type === 'AGENT_EXECUTION_FAILED' &&
        error.message.includes(emptyManifestMessage),
    ),
  );
}

function messageForPipelineCard(pipeline: Pipeline) {
  if (pipeline.status === 'failed' || pipeline.status === 'blocked') {
    const error = pipeline.errors?.[0];

    return {
      body: error
        ? safePipelineErrorMessage(error)
        : 'Pipeline execution stopped. Open the run details or backend logs for diagnostics.',
      title: error ? safePipelineErrorTitle(error) : 'Pipeline execution stopped',
      tone: 'danger' as const,
    };
  }

  if (pipeline.status === 'review') {
    return {
      body: safeHitlMessage(pipeline.hitl) ?? 'Human review is waiting. Submit a review decision to continue.',
      title: 'Human review required',
      tone: 'warning' as const,
    };
  }

  if (pipeline.message) {
    return {
      body: pipeline.message,
      title: pipeline.agent ?? 'Pipeline update',
      tone: 'info' as const,
    };
  }

  return null;
}

function outputLocationForPipeline(pipeline: Pipeline) {
  if (pipeline.status !== 'completed' && pipeline.backendStatus !== 'COMPLETED') {
    return null;
  }

  const artifactRefs = pipeline.artifactRefs ?? {};
  const refs = [
    artifactRefs.final_artifacts_ref,
    artifactRefs.build_spec_ref,
    artifactRefs.migration_plan_ref,
    artifactRefs.technical_spec_ref,
    artifactRefs.analysis_report_ref,
  ];

  for (const ref of refs) {
    if (!ref) {
      continue;
    }

    const outputRoot = outputRootFromArtifactRef(ref);

    if (outputRoot) {
      return outputRoot;
    }
  }

  const workspacePath = pipeline.state?.workspace_path;

  return typeof workspacePath === 'string' && workspacePath ? `${workspacePath.replace(/\\/g, '/')}/output` : null;
}

function outputRootFromArtifactRef(ref: string) {
  const normalizedRef = ref.replace(/\\/g, '/');
  const outputMarker = '/output/';
  const markerIndex = normalizedRef.indexOf(outputMarker);

  if (markerIndex >= 0) {
    return normalizedRef.slice(0, markerIndex + '/output'.length);
  }

  return normalizedRef.endsWith('/output') ? normalizedRef : null;
}
