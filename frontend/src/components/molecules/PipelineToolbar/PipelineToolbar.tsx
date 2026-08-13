import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import type { ChangeEvent } from 'react';

import styles from './PipelineToolbar.module.scss';

type PipelineToolbarProps = {
  onQueryChange: (value: string) => void;
  onStatusChange: (value: string) => void;
  query: string;
  status: string;
  statuses: string[];
};

export function PipelineToolbar({
  onQueryChange,
  onStatusChange,
  query,
  status,
  statuses,
}: PipelineToolbarProps) {
  const handleQueryChange = (event: ChangeEvent<HTMLInputElement>) => onQueryChange(event.target.value);

  return (
    <div className={styles.toolbar}>
      <label className={styles.search}>
        <SearchRoundedIcon aria-hidden="true" style={{ fontSize: 24 }} />
        <input onChange={handleQueryChange} placeholder="Search by name or ID..." type="search" value={query} />
      </label>
      <label className={styles.filter}>
        <span>Status</span>
        <select onChange={(event) => onStatusChange(event.target.value)} value={status}>
          {statuses.map((statusOption) => (
            <option key={statusOption}>{statusOption}</option>
          ))}
        </select>
      </label>
    </div>
  );
}
