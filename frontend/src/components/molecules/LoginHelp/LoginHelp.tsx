import styles from './LoginHelp.module.scss';

export function LoginHelp() {
  return (
    <p className={styles.helpText}>
      <span>Need help?</span>
      <a draggable={false} href="mailto:it-support@example.com">
        Contact IT Support
      </a>
    </p>
  );
}
