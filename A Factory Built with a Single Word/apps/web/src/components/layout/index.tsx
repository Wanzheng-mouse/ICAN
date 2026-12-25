import type { CSSProperties, ReactNode } from 'react';

/**
 * PageContainer — 所有 Standard 页面的唯一外层容器。
 * 控制左右边距（--page-padding-x）、最大宽度、底部留白、最小高度。
 * 页面组件内部禁止自行设置左右 margin/padding。
 */
export function PageContainer({
  children,
  className = '',
  style,
}: {
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div className={`page-container ${className}`} style={style}>
      {children}
    </div>
  );
}

/**
 * PageHeader — 统一页面标题区。
 * 左：title + description；右：actions（少于 4 个 filter 时可放这里）。
 */
export function PageHeader({
  title,
  description,
  breadcrumbs,
  actions,
  children,
}: {
  title?: ReactNode;
  description?: ReactNode;
  /** 面包屑（工作区页面显示，一级页面隐藏） */
  breadcrumbs?: Array<{ label: string; onClick?: () => void }>;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-header-left">
        {breadcrumbs && breadcrumbs.length > 0 && (
          <div className="breadcrumb-bar">
            {breadcrumbs.map((crumb, i) => (
              <span key={crumb.label} style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                {i > 0 && <span className="crumb-sep">/</span>}
                <span
                  className={i === breadcrumbs.length - 1 ? 'crumb-current' : 'crumb-link'}
                  onClick={crumb.onClick}
                >
                  {crumb.label}
                </span>
              </span>
            ))}
          </div>
        )}
        {title && <h1 className="page-header-title">{title}</h1>}
        {description && <p className="page-header-description">{description}</p>}
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
      {children}
    </div>
  );
}

/**
 * AppCard — 统一卡片。
 * variants: large / compact / interactive
 */
export function AppCard({
  children,
  variant,
  className = '',
  style,
  onClick,
}: {
  children: ReactNode;
  variant?: 'large' | 'compact' | 'interactive';
  className?: string;
  style?: CSSProperties;
  onClick?: () => void;
}) {
  const cls = [
    'app-card',
    variant === 'large' ? 'app-card--large' : '',
    variant === 'compact' ? 'app-card--compact' : '',
    variant === 'interactive' ? 'app-card--interactive' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <div className={cls} style={style} onClick={onClick}>
      {children}
    </div>
  );
}

/**
 * SectionHeader — 统一区块标题。
 */
export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="section-header">
      <div>
        <h3 className="section-header-title">{title}</h3>
        {subtitle && <p className="section-header-subtitle">{subtitle}</p>}
      </div>
      {action && <div className="section-header-action">{action}</div>}
    </div>
  );
}

/**
 * ChartCard — 统一图表卡片（48px header + flex body，min-height 300px）。
 */
export function ChartCard({
  title,
  extra,
  children,
  className = '',
  style,
}: {
  title: ReactNode;
  extra?: ReactNode;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div className={`chart-card ${className}`} style={style}>
      <div className="chart-card-header">
        <h4 className="chart-card-title">{title}</h4>
        {extra}
      </div>
      <div className="chart-card-body">{children}</div>
    </div>
  );
}

/**
 * LayoutSection — 统一区块间距（24px 顶部）。
 */
export function LayoutSection({ children }: { children: ReactNode }) {
  return <div className="layout-section">{children}</div>;
}
