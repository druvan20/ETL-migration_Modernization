import styles from './AuthFooter.module.scss';

const footerLinks = [
  { href: '#privacy', label: 'Privacy' },
  { href: '#terms', label: 'Terms' },
];

export function AuthFooter() {
  return (
    <footer className={styles.footer}>
      <span>v1.0.0</span>
      <span aria-hidden="true">.</span>
      <span>Build #2026.06.15</span>
      <span aria-hidden="true">.</span>
      {footerLinks.map((link) => (
        <a draggable={false} href={link.href} key={link.href}>
          {link.label}
        </a>
      ))}
    </footer>
  );
}
