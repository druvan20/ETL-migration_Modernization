import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { PipelineList } from '@components/compounds';
import type { Pipeline } from '@shared/types/pipeline';

import { App } from './App';

describe('App', () => {
  beforeEach(() => {
    try {
      window.localStorage?.clear();
    } catch {
      return;
    }
  });

  it('opens the pipelines dashboard without SSO sign in', () => {
    render(<App />);

    expect(screen.getByRole('heading', { name: /pipelines/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /new migration/i })).toBeInTheDocument();
  });

  it('keeps the SSO login page bypassed', () => {
    render(<App />);

    expect(screen.queryByRole('button', { name: /sign in with sso/i })).not.toBeInTheDocument();
  });

  it('opens and advances through the backend-backed new migration wizard', async () => {
    const user = userEvent.setup();

    render(<App />);
    await user.click(await screen.findByRole('button', { name: /new migration/i }, { timeout: 2500 }));

    expect(screen.getByText(/step 1 of 3/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /git repository/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /local legacy code folder/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /load from storage bucket/i })).toBeInTheDocument();
    expect(screen.queryByLabelText(/run id/i)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /local legacy code folder/i }));
    expect(screen.getByRole('button', { name: /choose folder/i })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /git repository/i }));
    await user.click(screen.getByRole('button', { name: /^pipelines$/i }));
    expect(await screen.findByRole('heading', { name: /pipelines/i }, { timeout: 2500 })).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: /new migration/i }, { timeout: 2500 }));

    await user.type(screen.getByLabelText(/pipeline name/i), 'informatica migration');
    await user.type(screen.getByLabelText(/repository url/i), 'https://github.com/example/repo.git');

    await user.click(screen.getByRole('button', { name: /next/i }));
    expect(screen.getByText(/select target platform/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^gcp$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /store in local directory/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /databricks/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /snowflake/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/output storage path/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\(selected\)/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /next/i }));
    expect(screen.getByRole('heading', { name: /review & launch/i })).toBeInTheDocument();
  });

  it('shows row status without dashboard progress percentage', () => {
    const pipeline: Pipeline = {
      actions: [{ label: 'View', variant: 'outline' }],
      agent: 'Business Analysis & Future-State Agent',
      environment: 'Running',
      id: 'cobol-legacy-migration-20260706-120000',
      name: 'cobol legacy migration',
      owner: 'Migration User',
      platform: 'Store in Local Directory',
      progress: 55,
      status: 'running',
      statusLabel: 'Business Analysis & Future-State Agent Designing',
      targetConfig: {
        pipeline_name: 'cobol legacy migration',
        source: { path: '/sources/cobol', type: 'local' },
        target_platform: 'Store in Local Directory',
      },
      updatedAt: 'in progress',
    };

    render(<PipelineList items={[pipeline]} onAction={vi.fn()} />);

    expect(screen.getByText(/business analysis & future-state agent designing/i)).toBeInTheDocument();
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.queryByText('55%')).not.toBeInTheDocument();
  });

  it('offers an architecture retry action for empty manifest failures', async () => {
    const user = userEvent.setup();
    const onAction = vi.fn();
    const pipeline: Pipeline = {
      actions: [
        { label: 'View', variant: 'outline' },
        { label: 'Refresh', variant: 'outline' },
      ],
      environment: 'Failed',
      errors: [
        {
          error_type: 'AGENT_EXECUTION_FAILED',
          message: 'Architecture Agent failed while preparing the architecture plan. Reason: Manifest must contain at least one job.',
          node_name: 'agent_4',
        },
      ],
      id: 'pipelines_demo-20260707-230213',
      name: 'pipelines_demo',
      owner: 'Migration User',
      platform: 'Store in Local Directory',
      status: 'failed',
      statusLabel: 'Failed',
      targetConfig: {
        pipeline_name: 'pipelines_demo',
        source: { path: '/sources/pipelines_demo', type: 'local' },
        target_platform: 'Store in Local Directory',
      },
      updatedAt: 'Jul 7, 2026, 11:48 PM',
    };

    render(<PipelineList items={[pipeline]} onAction={onAction} />);

    await user.click(screen.getByRole('button', { name: /retry architecture agent/i }));

    expect(onAction).toHaveBeenCalledWith(pipeline, 'Retry Architecture Agent');
  });
});
