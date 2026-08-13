import { useState } from 'react';

import { LoginPanel } from '@components/compounds';
import { AuthFooter } from '@components/molecules';
import { useDocumentTitle } from '@shared/hooks/useDocumentTitle';

import styles from './LoginPage.module.scss';

type LoginPageProps = {
  onSignIn: () => void;
};

export function LoginPage({ onSignIn }: LoginPageProps) {
  useDocumentTitle('Trace2Transform');
  const [isSigningIn, setIsSigningIn] = useState(false);

  const handleSignIn = () => {
    setIsSigningIn(true);
    window.setTimeout(onSignIn, 1100);
  };

  return (
    <div className={styles.page} draggable={false} onDragStart={(event) => event.preventDefault()}>
      <main className={styles.main} aria-label="Trace2Transform login">
        <LoginPanel isSigningIn={isSigningIn} onSignIn={handleSignIn} />
      </main>
      <AuthFooter />
    </div>
  );
}
