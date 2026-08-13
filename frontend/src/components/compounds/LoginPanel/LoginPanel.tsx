import { LoaderCircle, LockKeyhole } from 'lucide-react';

import { Button } from '@components/atoms';
import { LoginHelp } from '@components/molecules';

import styles from './LoginPanel.module.scss';

type LoginPanelProps = {
  isSigningIn: boolean;
  onSignIn: () => void;
};

export function LoginPanel({ isSigningIn, onSignIn }: LoginPanelProps) {
  return (
    <section aria-labelledby="login-title" className={styles.panel}>
      <img alt="" aria-hidden="true" className={styles.brandMark} src="/favicon.svg" />
      <div className={styles.brandBlock}>
        <h1 id="login-title">
          <img alt="Trace2Transform" className={styles.brandLogo} src="/trace2transform-logo.svg" />
        </h1>
      </div>
      <div className={styles.prompt}>
        <strong>Sign in to continue</strong>
        <span>Enterprise SSO</span>
      </div>
      <Button
        className={styles.ssoButton}
        disabled={isSigningIn}
        icon={
          isSigningIn ? (
            <LoaderCircle aria-hidden="true" className={styles.spinner} size={24} />
          ) : (
            <LockKeyhole aria-hidden="true" size={24} />
          )
        }
        onClick={onSignIn}
      >
        {isSigningIn ? 'Signing in...' : 'Sign in with SSO'}
      </Button>
      {isSigningIn ? <p className={styles.loadingText}>Authenticating with enterprise SSO</p> : null}
      <LoginHelp />
    </section>
  );
}
