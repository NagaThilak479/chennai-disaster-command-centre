import React from 'react';

const TONE_MAP = {
  safe: 'bg-[#15803D]/10 text-[#15803D] border-[#15803D]/25',
  warning: 'bg-[#D97706]/10 text-[#D97706] border-[#D97706]/25',
  danger: 'bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/25',
  info: 'bg-[#0F766E]/10 text-[#0F766E] border-[#0F766E]/25',
  neutral: 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0]',
};

export function StatusBadge({ tone = 'neutral', children, className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-[11px] font-semibold tracking-wide border ${
        TONE_MAP[tone] || TONE_MAP.neutral
      } ${className}`}
    >
      {children}
    </span>
  );
}

export function DataSourceTag({ source }) {
  const norm = String(source || 'UNKNOWN').toUpperCase();
  let tone = 'neutral';
  if (norm === 'CORS_RTK' || norm === 'RTK_FIXED' || norm === 'LIVE' || norm === 'REAL_BROWSER_GPS') {
    tone = 'safe';
  } else if (norm === 'GPS_FALLBACK' || norm === 'BROWSER_GPS_FALLBACK' || norm === 'CACHED' || norm === 'DGPS') {
    tone = 'info';
  } else if (norm.includes('SIMULATED') || norm === 'SIMULATED_DEMO' || norm === 'ESTIMATED') {
    tone = 'warning';
  } else if (norm === 'UNAVAILABLE' || norm === 'OFFLINE') {
    tone = 'danger';
  }

  return <StatusBadge tone={tone}>{norm}</StatusBadge>;
}

export function Panel({
  title,
  subtitle,
  icon: Icon,
  actions,
  children,
  className = '',
  bodyClassName = 'p-5',
}) {
  return (
    <section className={`bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl overflow-hidden shadow-2xs ${className}`}>
      {(title || actions) && (
        <header className="px-5 py-3.5 bg-[#F8FAFC] border-b border-[#E2E8F0] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {Icon && (
              <div className="p-1.5 rounded-lg bg-[#0F766E]/10 border border-[#0F766E]/20 text-[#0F766E] shrink-0">
                <Icon className="w-4 h-4" />
              </div>
            )}
            <div className="min-w-0">
              {title && (
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1E293B] truncate">
                  {title}
                </h3>
              )}
              {subtitle && <p className="text-[11px] text-[#64748B] truncate mt-0.5">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

const METRIC_ACCENT = {
  safe: 'border-l-[#15803D] text-[#15803D]',
  warning: 'border-l-[#D97706] text-[#D97706]',
  danger: 'border-l-[#DC2626] text-[#DC2626]',
  info: 'border-l-[#0F766E] text-[#0F766E]',
  neutral: 'border-l-[#CBD5E1] text-[#64748B]',
};

export function MetricTile({ label, value, unit, subtext, tone = 'info', icon: Icon }) {
  const accent = METRIC_ACCENT[tone] || METRIC_ACCENT.info;
  return (
    <div
      className={`bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl border-l-4 ${
        accent.split(' ')[0]
      } px-4 py-3.5 flex items-center justify-between gap-3 shadow-2xs`}
    >
      <div className="min-w-0">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] truncate">
          {label}
        </div>
        <div className="mt-1 flex items-baseline gap-1.5 tabular-nums">
          <span className="text-xl font-bold text-[#1E293B]">{value}</span>
          {unit && <span className="text-xs text-[#64748B]">{unit}</span>}
        </div>
        {subtext && <div className="text-[11px] text-[#64748B] truncate mt-0.5">{subtext}</div>}
      </div>
      {Icon && (
        <div className={`p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] ${accent.split(' ')[1]} shrink-0`}>
          <Icon className="w-4 h-4" />
        </div>
      )}
    </div>
  );
}

export function ActionButton({
  variant = 'secondary',
  size = 'sm',
  children,
  className = '',
  ...props
}) {
  const variants = {
    primary: 'bg-[#0F766E] hover:bg-[#0D655E] text-white border border-[#0F766E]',
    danger: 'bg-[#DC2626] hover:bg-[#B91C1C] text-white border border-[#DC2626]',
    safe: 'bg-[#15803D] hover:bg-[#166534] text-white border border-[#15803D]',
    warning: 'bg-[#D97706]/10 hover:bg-[#D97706]/20 text-[#B45309] border border-[#D97706]/35',
    secondary: 'bg-[#FFFFFF] hover:bg-[#F8FAFC] text-[#1E293B] border border-[#E2E8F0]',
  };
  const sizes = {
    xs: 'px-2.5 py-1 text-[11px]',
    sm: 'px-3.5 py-1.5 text-xs',
    md: 'px-4 py-2 text-xs',
  };
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-semibold transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
        variants[variant] || variants.secondary
      } ${sizes[size] || sizes.sm} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
