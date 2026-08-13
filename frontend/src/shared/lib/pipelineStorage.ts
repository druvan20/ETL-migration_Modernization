import type { Pipeline } from '@shared/types/pipeline';

import { redactTargetConfigCredentials } from './pipelineSecurity';

const storageKey = 'mmis.pipelineRuns.v1';

export function loadStoredPipelines() {
  const storage = getLocalStorage();

  if (!storage) {
    return [];
  }

  try {
    const raw = storage.getItem(storageKey);
    if (!raw) {
      return [];
    }

    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as Pipeline[]).map(redactPipelineCredentials) : [];
  } catch {
    return [];
  }
}

export function saveStoredPipelines(pipelines: Pipeline[]) {
  const storage = getLocalStorage();

  if (!storage) {
    return;
  }

  storage.setItem(storageKey, JSON.stringify(pipelines.map(redactPipelineCredentials)));
}

function redactPipelineCredentials(pipeline: Pipeline): Pipeline {
  const completed = pipeline.status === 'completed' || pipeline.backendStatus === 'COMPLETED';

  return {
    ...pipeline,
    errors: completed ? [] : pipeline.errors,
    message: completed ? undefined : pipeline.message,
    targetConfig: redactTargetConfigCredentials(pipeline.targetConfig),
  };
}

function getLocalStorage() {
  if (typeof window === 'undefined') {
    return null;
  }

  try {
    return window.localStorage ?? null;
  } catch {
    return null;
  }
}
