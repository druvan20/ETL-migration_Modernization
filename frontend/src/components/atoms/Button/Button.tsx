import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { cn } from '@shared/lib/cn';

import styles from './Button.module.scss';

type ButtonVariant = 'primary' | 'secondary' | 'ghost';

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  icon?: ReactNode;
  variant?: ButtonVariant;
};

export function Button({
  children,
  className,
  icon,
  type = 'button',
  variant = 'primary',
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(styles.button, styles[variant], className)}
      type={type}
      {...props}
    >
      {icon}
      <span>{children}</span>
    </button>
  );
}
