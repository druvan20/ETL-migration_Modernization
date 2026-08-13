import type { PropsWithChildren } from 'react';

import { Navbar } from '@components/compounds';
import type { Pipeline } from '@shared/types/pipeline';

import styles from './AuthenticatedLayout.module.scss';

type AuthenticatedLayoutProps = PropsWithChildren<{
  onOpenNotificationPipeline?: (pipeline: Pipeline) => void;
  onOpenPipelines?: () => void;
  pipelines?: Pipeline[];
}>;

export function AuthenticatedLayout({
  children,
  onOpenNotificationPipeline,
  onOpenPipelines,
  pipelines = [],
}: AuthenticatedLayoutProps) {
  return (
    <div className={styles.layout}>
      <Navbar onOpenPipeline={onOpenNotificationPipeline} onOpenPipelines={onOpenPipelines} pipelines={pipelines} />
      <div className={styles.body}>
        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
}
