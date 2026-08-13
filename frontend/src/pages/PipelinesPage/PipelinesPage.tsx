import AddRoundedIcon from '@mui/icons-material/AddRounded';
import { useEffect, useMemo, useState } from 'react';

import { PipelineList } from '@components/compounds';
import { Pagination, PipelineToolbar } from '@components/molecules';
import { useDocumentTitle } from '@shared/hooks/useDocumentTitle';
import type { Pipeline } from '@shared/types/pipeline';

import styles from './PipelinesPage.module.scss';

type PipelinesPageProps = {
  items: Pipeline[];
  newPipelineId?: string | null;
  onDeletePipeline: (pipeline: Pipeline) => void;
  onNewMigration: () => void;
  onRefreshPipeline: (pipelineId: string) => void;
  onResumePipeline: (pipelineId: string) => void | Promise<void>;
  onRunPipeline: (pipelineId: string) => void;
  onOpenArtifacts: (pipelineId: string) => void;
  onViewPipeline: (pipelineId: string) => void;
};

const pageSize = 6;

export function PipelinesPage({
  items,
  newPipelineId,
  onDeletePipeline,
  onNewMigration,
  onOpenArtifacts,
  onRefreshPipeline,
  onResumePipeline,
  onRunPipeline,
  onViewPipeline,
}: PipelinesPageProps) {
  useDocumentTitle('MMIS');
  const [currentPage, setCurrentPage] = useState(1);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('All');
  const statusOptions = useMemo(() => ['All', ...Array.from(new Set(items.map((pipeline) => pipeline.statusLabel)))], [items]);
  const filteredPipelines = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();

    return items.filter((pipeline) => {
      const matchesQuery =
        normalizedQuery.length === 0 ||
        pipeline.name.toLowerCase().includes(normalizedQuery) ||
        pipeline.id.toLowerCase().includes(normalizedQuery);
      const matchesStatus = status === 'All' || pipeline.statusLabel === status;

      return matchesQuery && matchesStatus;
    });
  }, [items, query, status]);
  const totalPages = Math.max(1, Math.ceil(filteredPipelines.length / pageSize));
  const visiblePipelines = filteredPipelines.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  useEffect(() => {
    setCurrentPage(1);
  }, [newPipelineId, query, status]);

  useEffect(() => {
    setCurrentPage((page) => Math.min(page, totalPages));
  }, [totalPages]);

  const handlePipelineAction = (pipeline: Pipeline, actionLabel: string) => {
    if (actionLabel === 'Delete') {
      onDeletePipeline(pipeline);
      return;
    }

    if (actionLabel === 'Refresh') {
      onRefreshPipeline(pipeline.id);
      return;
    }

    if (['View', 'Review Now', 'Logs'].includes(actionLabel)) {
      onViewPipeline(pipeline.id);
      return;
    }

    if (actionLabel === 'Open Artifacts') {
      onOpenArtifacts(pipeline.id);
      return;
    }

    if (actionLabel === 'Retry Architecture Agent') {
      void onResumePipeline(pipeline.id);
      onViewPipeline(pipeline.id);
      return;
    }

    if (actionLabel === 'Run Pipeline') {
      onRunPipeline(pipeline.id);
      onViewPipeline(pipeline.id);
    }
  };

  return (
    <div className={styles.page}>
      <div className={styles.header}>
        <h1>Pipelines</h1>
        <button onClick={onNewMigration} type="button">
          <AddRoundedIcon aria-hidden="true" style={{ fontSize: 26 }} />
          New Migration
        </button>
      </div>
      <PipelineToolbar
        onQueryChange={setQuery}
        onStatusChange={setStatus}
        query={query}
        status={status}
        statuses={statusOptions}
      />
      <PipelineList items={visiblePipelines} onAction={handlePipelineAction} />
      <Pagination
        currentPage={currentPage}
        onPageChange={setCurrentPage}
        pageSize={pageSize}
        totalItems={filteredPipelines.length}
      />
    </div>
  );
}
