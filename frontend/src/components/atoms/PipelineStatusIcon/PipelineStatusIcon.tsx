import AccessTimeRoundedIcon from '@mui/icons-material/AccessTimeRounded';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';
import BlockRoundedIcon from '@mui/icons-material/BlockRounded';
import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';
import ErrorOutlineRoundedIcon from '@mui/icons-material/ErrorOutlineRounded';
import PauseCircleOutlineRoundedIcon from '@mui/icons-material/PauseCircleOutlineRounded';

import { cn } from '@shared/lib/cn';
import type { PipelineStatus } from '@shared/types/pipeline';

import styles from './PipelineStatusIcon.module.scss';

type PipelineStatusIconProps = {
  status: PipelineStatus;
};

const statusIcons = {
  blocked: BlockRoundedIcon,
  completed: CheckCircleRoundedIcon,
  draft: AccessTimeRoundedIcon,
  failed: ErrorOutlineRoundedIcon,
  review: PauseCircleOutlineRoundedIcon,
  running: AutorenewRoundedIcon,
};

export function PipelineStatusIcon({ status }: PipelineStatusIconProps) {
  const Icon = statusIcons[status];

  return (
    <span className={cn(styles.icon, styles[status])}>
      <Icon aria-hidden="true" fontSize="inherit" />
    </span>
  );
}
