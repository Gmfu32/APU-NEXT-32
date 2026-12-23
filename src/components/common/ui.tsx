import React, { useId } from 'react';
import { AlertCircle, LoaderCircle } from 'lucide-react';

type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'soft' | 'danger';
type ButtonSize = 'sm' | 'md' | 'lg' | 'icon';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    children,
    className = '',
    disabled,
    loading = false,
    size = 'md',
    type = 'button',
    variant = 'primary',
    ...props
  },
  ref,
) {
  const classes = ['ui-button', `ui-button--${variant}`, `ui-button--${size}`, className]
    .filter(Boolean)
    .join(' ');

  return (
    <button
      {...props}
      ref={ref}
      type={type}
      className={classes}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading && <span className="ui-button__spinner" aria-hidden="true" />}
      {children}
    </button>
  );
});

Button.displayName = 'Button';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  interactive?: boolean;
}

export const Card: React.FC<CardProps> = ({ children, className = '', interactive = false, ...props }) => (
  <div
    {...props}
    className={['ui-card', interactive ? 'ui-card--interactive' : '', className].filter(Boolean).join(' ')}
  >
    {children}
  </div>
);

export type BadgeVariant = 'neutral' | 'brand' | 'success' | 'warning' | 'danger';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export const Badge: React.FC<BadgeProps> = ({ children, className = '', variant = 'neutral', ...props }) => (
  <span {...props} className={['ui-badge', `ui-badge--${variant}`, className].filter(Boolean).join(' ')}>
    {children}
  </span>
);

export interface TextFieldProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'size'> {
  label?: string;
  hint?: string;
  error?: string;
}

export const TextField = React.forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { className = '', error, hint, id, label, ...props },
  ref,
) {
  const generatedId = useId();
  const inputId = id || generatedId;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const describedBy = [props['aria-describedby'], hintId, errorId].filter(Boolean).join(' ') || undefined;

  return (
    <div className="ui-field">
      {label && (
        <label className="ui-field__label" htmlFor={inputId}>
          {label}
          {props.required && <span aria-hidden="true"> *</span>}
        </label>
      )}
      <input
        {...props}
        ref={ref}
        id={inputId}
        className={['ui-field__control', className].filter(Boolean).join(' ')}
        aria-invalid={error ? true : props['aria-invalid']}
        aria-describedby={describedBy}
      />
      {hint && <p className="ui-field__hint" id={hintId}>{hint}</p>}
      {error && <p className="ui-field__error" id={errorId} role="alert">{error}</p>}
    </div>
  );
});

TextField.displayName = 'TextField';

export interface PageHeaderProps {
  title: string;
  description?: string;
  eyebrow?: string;
  actions?: React.ReactNode;
  className?: string;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  actions,
  className = '',
  description,
  eyebrow,
  title,
}) => (
  <header className={['ui-page-header', className].filter(Boolean).join(' ')}>
    <div>
      {eyebrow && <p className="ui-page-header__eyebrow">{eyebrow}</p>}
      <h1 className="ui-page-header__title">{title}</h1>
      {description && <p className="ui-page-header__description">{description}</p>}
    </div>
    {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
  </header>
);

export interface StatePanelProps {
  kind: 'loading' | 'error';
  title: string;
  description: string;
  action?: React.ReactNode;
}

export const StatePanel: React.FC<StatePanelProps> = ({ action, description, kind, title }) => (
  <Card
    className="flex min-h-48 flex-col items-center justify-center px-6 py-10 text-center"
    role={kind === 'error' ? 'alert' : 'status'}
    aria-live={kind === 'error' ? 'assertive' : 'polite'}
  >
    <span className={`grid h-11 w-11 place-items-center rounded-full ${kind === 'error' ? 'bg-rose-50 text-rose-700' : 'bg-blue-50 text-blue-700'}`}>
      {kind === 'error'
        ? <AlertCircle className="h-5 w-5" aria-hidden="true" />
        : <LoaderCircle className="ui-state-panel__spinner h-5 w-5" aria-hidden="true" />}
    </span>
    <h2 className="mt-4 text-base font-bold text-slate-900">{title}</h2>
    <p className="mt-1 max-w-lg text-sm leading-relaxed text-slate-500">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </Card>
);
