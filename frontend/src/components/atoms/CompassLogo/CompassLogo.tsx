import { cn } from '@shared/lib/cn';

import styles from './CompassLogo.module.scss';

type CompassLogoProps = {
  label?: string;
  size?: 'default' | 'compact';
};

export function CompassLogo({
  label = 'Trace2Transform compass logo',
  size = 'default',
}: CompassLogoProps) {
  return (
    <div aria-label={label} className={cn(styles.logo, styles[size])} role="img">
      <span className={styles.outerRing} />
      <span className={styles.axisVertical} />
      <span className={styles.axisHorizontal} />
      <span className={styles.needleBack} />
      <span className={styles.needleFront} />
      <span className={styles.centerDot} />
    </div>
  );
}
