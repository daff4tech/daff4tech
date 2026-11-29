import React from 'react';
import { CheckCircle2, Clock, AlertTriangle, Loader2, SkipForward, ShieldAlert, PlayCircle } from 'lucide-react';
import type { StageStatus } from '../types/studio';

const STATUS_STYLES: Record<string, string> = {
  Pending: 'bg-slate-800/80 text-slate-400 border-slate-700',
  Ready: 'bg-sky-950/70 text-sky-300 border-sky-700/60',
  Running: 'bg-amber-950/70 text-amber-300 border-amber-600/70 animate-pulse',
  Waiting: 'bg-indigo-950/70 text-indigo-300 border-indigo-700/60',
  Completed: 'bg-emerald-950/70 text-emerald-300 border-emerald-700/60',
  Failed: 'bg-rose-950/80 text-rose-300 border-rose-700/70',
  Skipped: 'bg-slate-800/60 text-slate-400 border-slate-700/60',
  'Requires Approval': 'bg-violet-950/80 text-violet-300 border-violet-600/70',
};

export const StatusBadge: React.FC<{ status: StageStatus | string }> = ({ status }) => {
  const cls = STATUS_STYLES[status] || STATUS_STYLES.Pending;
  const Icon =
    status === 'Completed'
      ? CheckCircle2
      : status === 'Running'
      ? Loader2
      : status === 'Failed'
      ? AlertTriangle
      : status === 'Skipped'
      ? SkipForward
      : status === 'Requires Approval'
      ? ShieldAlert
      : status === 'Ready'
      ? PlayCircle
      : Clock;

  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border ${cls}`}>
      <Icon className={`w-3 h-3 ${status === 'Running' ? 'animate-spin' : ''}`} />
      {status}
    </span>
  );
};

export const TierBadge: React.FC<{ tier: string | number }> = ({ tier }) => {
  const label = typeof tier === 'number' ? `Tier ${tier}` : String(tier);
  const color = label.includes('1')
    ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700/60'
    : label.includes('2')
    ? 'bg-cyan-950/70 text-cyan-300 border-cyan-700/60'
    : 'bg-amber-950/70 text-amber-300 border-amber-700/60';
  return <span className={`px-2 py-0.5 rounded text-[11px] font-mono border ${color}`}>{label}</span>;
};
