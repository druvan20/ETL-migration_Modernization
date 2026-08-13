import ChevronRightRoundedIcon from '@mui/icons-material/ChevronRightRounded';

import { NewMigrationWizard } from '@components/compounds';
import { useDocumentTitle } from '@shared/hooks/useDocumentTitle';
import type { Pipeline } from '@shared/types/pipeline';

import styles from './NewMigrationPage.module.scss';

type NewMigrationPageProps = {
  onClose: () => void;
  onCreate: (pipeline: Pipeline) => void;
};

export function NewMigrationPage({ onClose, onCreate }: NewMigrationPageProps) {
  useDocumentTitle('New Migration | Trace2Transform');

  return (
    <div className={styles.page}>
      <nav className={styles.breadcrumb} aria-label="Breadcrumb">
        <button onClick={onClose} type="button">
          Pipelines
        </button>
        <ChevronRightRoundedIcon aria-hidden="true" style={{ fontSize: 18 }} />
        <strong>New Migration</strong>
      </nav>
      <NewMigrationWizard onClose={onClose} onCreate={onCreate} />
    </div>
  );
}
