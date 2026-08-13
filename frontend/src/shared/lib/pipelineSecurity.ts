import type { SourceConfig, TargetConfig } from '@shared/api/pipeline';

const sensitiveSourceKeys = ['pat', 'token', 'github_token', 'access_token', 'password'];

export function maskTargetConfigCredentials(targetConfig: TargetConfig): TargetConfig {
  return {
    ...targetConfig,
    source: maskSourceCredentials(targetConfig.source),
  };
}

export function redactTargetConfigCredentials(targetConfig: TargetConfig): TargetConfig {
  return {
    ...targetConfig,
    source: redactSourceCredentials(targetConfig.source),
  };
}

export function redactSourceCredentials(source: SourceConfig): SourceConfig {
  return transformSourceCredentials(source, 'redact');
}

function maskSourceCredentials(source: SourceConfig): SourceConfig {
  return transformSourceCredentials(source, 'mask');
}

function transformSourceCredentials(source: SourceConfig, mode: 'mask' | 'redact'): SourceConfig {
  const nextSource = { ...source } as SourceConfig & Record<string, unknown>;

  for (const key of sensitiveSourceKeys) {
    if (!(key in nextSource)) {
      continue;
    }

    if (mode === 'mask') {
      nextSource[key] = '********';
    } else {
      delete nextSource[key];
    }
  }

  if (source.credentials) {
    const credentials = { ...source.credentials };

    for (const key of sensitiveSourceKeys) {
      if (!(key in credentials)) {
        continue;
      }

      if (mode === 'mask') {
        credentials[key] = '********';
      } else {
        delete credentials[key];
      }
    }

    if (Object.keys(credentials).length > 0) {
      nextSource.credentials = credentials;
    } else {
      delete nextSource.credentials;
    }
  }

  return nextSource;
}
