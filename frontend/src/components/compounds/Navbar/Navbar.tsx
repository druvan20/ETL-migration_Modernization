import AssignmentTurnedInOutlinedIcon from '@mui/icons-material/AssignmentTurnedInOutlined';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';
import ErrorOutlineRoundedIcon from '@mui/icons-material/ErrorOutlineRounded';
import NotificationsNoneRoundedIcon from '@mui/icons-material/NotificationsNoneRounded';
import type { MouseEvent as ReactMouseEvent } from 'react';
import { useEffect, useRef, useState } from 'react';

import { cn } from '@shared/lib/cn';
import { safeHitlMessage, safePipelineErrorMessage } from '@shared/lib/pipelineMessages';
import type { Pipeline, PipelineStatus } from '@shared/types/pipeline';

import styles from './Navbar.module.scss';

type NavbarProps = {
  onOpenPipeline?: (pipeline: Pipeline) => void;
  onOpenPipelines?: () => void;
  pipelines?: Pipeline[];
};

type NotificationType = Extract<PipelineStatus, 'failed' | 'review' | 'running'>;

type PipelineNotification = {
  actionLabel: string;
  description: string;
  pipeline: Pipeline;
  title: string;
  type: NotificationType;
};

const notificationMeta: Record<
  NotificationType,
  {
    actionLabel: string;
    description: (pipeline: Pipeline) => string;
    title: string;
  }
> = {
  failed: {
    actionLabel: 'View logs',
    description: (pipeline) =>
      pipeline.errors?.[0]
        ? safePipelineErrorMessage(pipeline.errors[0])
        : `${pipeline.name} stopped. Open the run details or backend logs for diagnostics.`,
    title: 'Pipeline failed',
  },
  review: {
    actionLabel: 'Review now',
    description: (pipeline) => safeHitlMessage(pipeline.hitl) ?? `${pipeline.name} is waiting for human review.`,
    title: 'HITL review needed',
  },
  running: {
    actionLabel: 'View progress',
    description: (pipeline) =>
      `${pipeline.statusLabel}${typeof pipeline.progress === 'number' ? ` (${pipeline.progress}%)` : ''}`,
    title: 'Pipeline running',
  },
};

const notificationPriority: Record<NotificationType, number> = {
  review: 0,
  failed: 1,
  running: 2,
};

function buildNotifications(pipelines: Pipeline[]): PipelineNotification[] {
  return pipelines
    .filter((pipeline): pipeline is Pipeline & { status: NotificationType } =>
      ['failed', 'review', 'running'].includes(pipeline.status),
    )
    .map((pipeline) => {
      const meta = notificationMeta[pipeline.status];

      return {
        actionLabel: meta.actionLabel,
        description: meta.description(pipeline),
        pipeline,
        title: meta.title,
        type: pipeline.status,
      };
    })
    .sort((left, right) => {
      const timeDifference = latestPipelineActivityTime(right.pipeline) - latestPipelineActivityTime(left.pipeline);

      if (timeDifference !== 0) {
        return timeDifference;
      }

      return notificationPriority[left.type] - notificationPriority[right.type];
    });
}

function latestPipelineActivityTime(pipeline: Pipeline) {
  if (pipeline.updatedAt === 'in progress') {
    return Date.now();
  }

  const runHistoryTimes =
    pipeline.state?.pipeline_run_history
      ?.map((event) => parseTime(event.timestamp))
      .filter((timestamp) => timestamp > 0) ?? [];
  const errorTimes = pipeline.errors?.map((error) => parseTime(error.timestamp)).filter((timestamp) => timestamp > 0) ?? [];

  return Math.max(
    0,
    ...runHistoryTimes,
    ...errorTimes,
    parseTime(pipeline.updatedAt),
    parseTime(pipeline.createdAt),
    parseTime(pipeline.hitl?.created_at),
  );
}

function parseTime(value?: string | null) {
  if (!value) {
    return 0;
  }

  const timestamp = new Date(value).getTime();

  return Number.isNaN(timestamp) ? 0 : timestamp;
}

const notificationIconMap: Record<NotificationType, typeof AssignmentTurnedInOutlinedIcon> = {
  failed: ErrorOutlineRoundedIcon,
  review: AssignmentTurnedInOutlinedIcon,
  running: AutorenewRoundedIcon,
};

export function Navbar({ onOpenPipeline, onOpenPipelines, pipelines = [] }: NavbarProps) {
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const notificationAreaRef = useRef<HTMLDivElement>(null);
  const notifications = buildNotifications(pipelines);
  const unreadCount = notifications.length;

  useEffect(() => {
    if (!notificationsOpen) {
      return;
    }

    const closeOnOutsideClick = (event: PointerEvent) => {
      const target = event.target;

      if (target instanceof Node && !notificationAreaRef.current?.contains(target)) {
        setNotificationsOpen(false);
      }
    };

    document.addEventListener('pointerdown', closeOnOutsideClick);

    return () => document.removeEventListener('pointerdown', closeOnOutsideClick);
  }, [notificationsOpen]);

  const toggleNotifications = (event: ReactMouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    setNotificationsOpen((currentValue) => !currentValue);
  };

  const handleNotificationAction = (pipeline: Pipeline) => {
    setNotificationsOpen(false);
    onOpenPipeline?.(pipeline);
  };

  return (
    <header className={styles.navbar}>
      <div aria-label="Trace2Transform Migration Intelligence" className={styles.brand}>
        <button aria-label="Go to pipelines" className={styles.brandButton} onClick={onOpenPipelines} type="button">
          <img alt="" aria-hidden="true" className={styles.brandMark} src="/trace2transform-mark.svg" />
          <span className={styles.brandText}>
            <strong>Trace2Transform</strong>
            <span>Migration Intelligence</span>
          </span>
        </button>
      </div>
      <div className={styles.userActions}>
        <div className={styles.notificationArea} ref={notificationAreaRef}>
          <button
            aria-expanded={notificationsOpen}
            aria-label={`Open notifications, ${unreadCount} active`}
            className={styles.iconButton}
            onClick={toggleNotifications}
            title="Notifications"
            type="button"
          >
            <NotificationsNoneRoundedIcon aria-hidden="true" fontSize="inherit" />
            {unreadCount > 0 ? <span>{unreadCount}</span> : null}
          </button>
          {notificationsOpen ? (
            <div className={styles.notificationPanel}>
              <div className={styles.notificationHeader}>
                <strong>Notifications</strong>
                <span>{unreadCount} active</span>
              </div>
              <div className={styles.notificationList}>
                {notifications.length > 0 ? (
                  notifications.map((notification) => {
                    const Icon = notificationIconMap[notification.type];

                    return (
                      <article
                        className={cn(styles.notificationItem, styles[`${notification.type}Notification`])}
                        key={notification.pipeline.id}
                      >
                        <Icon aria-hidden="true" fontSize="inherit" />
                        <div>
                          <strong>{notification.title}</strong>
                          <p>{notification.pipeline.name}</p>
                          <span>{notification.description}</span>
                        </div>
                        <button onClick={() => handleNotificationAction(notification.pipeline)} type="button">
                          {notification.actionLabel}
                        </button>
                      </article>
                    );
                  })
                ) : (
                  <p className={styles.emptyNotifications}>No active pipeline notifications.</p>
                )}
              </div>
            </div>
          ) : null}
        </div>
        <div className={styles.divider} />
        <button className={styles.profileButton} type="button">
          <span>S</span>
          Sanjay
        </button>
      </div>
    </header>
  );
}
