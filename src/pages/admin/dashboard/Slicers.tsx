import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { CalendarDays, Check, ChevronDown, Search, X } from 'lucide-react';
import { DATE_PRESETS, DashboardFilters, DatePreset } from './model';

function useOutsideClose(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => { if (ref.current && !ref.current.contains(event.target as Node)) close(); };
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') close(); };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open, close]);
  return ref;
}

const triggerClass = (active: boolean) => `inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm transition ${active ? 'border-blue-600 bg-blue-50 text-blue-800' : 'border-slate-300 bg-white text-slate-700 hover:border-slate-400'}`;

export interface MultiSelectProps<T extends string> {
  label: string;
  options: Array<{ value: T; label: string; count?: number }>;
  value: T[];
  onChange: (next: T[]) => void;
  searchable?: boolean;
}

export function MultiSelect<T extends string>({ label, options, value, onChange, searchable }: MultiSelectProps<T>) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const ref = useOutsideClose(open, () => setOpen(false));
  const listId = useId();
  const shown = useMemo(() => options.filter((item) => item.label.toLowerCase().includes(query.trim().toLowerCase())), [options, query]);
  const summary = value.length === 0 ? 'All' : value.length === 1 ? options.find((item) => item.value === value[0])?.label || value[0] : `${value.length} selected`;
  const toggle = (item: T) => onChange(value.includes(item) ? value.filter((entry) => entry !== item) : [...value, item]);

  return <div ref={ref} className="relative">
    <button type="button" aria-haspopup="listbox" aria-expanded={open} aria-controls={listId} onClick={() => setOpen((current) => !current)} className={triggerClass(value.length > 0)}>
      <span className="text-slate-500">{label}</span>
      <span className="max-w-[11rem] truncate font-semibold">{summary}</span>
      <ChevronDown size={15} className={`text-slate-400 transition ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
    </button>
    {open && <div className="absolute left-0 z-40 mt-1.5 w-72 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
      {searchable && <label className="relative mb-1 block"><Search size={14} className="absolute left-2.5 top-2.5 text-slate-400" aria-hidden="true" /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`Find ${label.toLowerCase()}`} className="h-9 w-full rounded-lg border border-slate-200 pl-8 pr-2 text-sm outline-none focus:border-blue-500" /></label>}
      <ul id={listId} role="listbox" aria-multiselectable="true" aria-label={label} className="max-h-64 overflow-y-auto">
        {shown.map((item) => {
          const selected = value.includes(item.value);
          return <li key={item.value} role="option" aria-selected={selected}>
            <button type="button" onClick={() => toggle(item.value)} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm text-slate-700 hover:bg-slate-50">
              <span className={`grid h-4 w-4 shrink-0 place-items-center rounded border ${selected ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300'}`}>{selected && <Check size={12} strokeWidth={3} />}</span>
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.count !== undefined && <span className="tabular-nums text-xs text-slate-400">{item.count}</span>}
            </button>
          </li>;
        })}
        {shown.length === 0 && <li className="px-2.5 py-3 text-sm text-slate-500">Nothing matches.</li>}
      </ul>
      {value.length > 0 && <div className="mt-1 border-t border-slate-100 px-1 pt-1.5"><button type="button" onClick={() => onChange([])} className="rounded-md px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100">Clear selection</button></div>}
    </div>}
  </div>;
}

export const DateRangeSlicer: React.FC<{ filters: DashboardFilters; onChange: (patch: Partial<DashboardFilters>) => void }> = ({ filters, onChange }) => {
  const [open, setOpen] = useState(false);
  const ref = useOutsideClose(open, () => setOpen(false));
  const active = filters.datePreset !== 'all';
  const fmt = (value: string) => value ? new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';
  const summary = filters.datePreset === 'custom'
    ? `${fmt(filters.from) || 'Start'} to ${fmt(filters.to) || 'today'}`
    : DATE_PRESETS.find((item) => item.value === filters.datePreset)?.label;
  const pick = (preset: DatePreset) => { onChange({ datePreset: preset }); if (preset !== 'custom') setOpen(false); };

  return <div ref={ref} className="relative">
    <button type="button" aria-expanded={open} onClick={() => setOpen((current) => !current)} className={triggerClass(active)}>
      <CalendarDays size={15} className={active ? 'text-blue-700' : 'text-slate-500'} aria-hidden="true" />
      <span className="font-semibold">{summary}</span>
      <ChevronDown size={15} className={`text-slate-400 transition ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
    </button>
    {open && <div className="absolute left-0 z-40 mt-1.5 w-72 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
      {DATE_PRESETS.map((item) => <button key={item.value} type="button" onClick={() => pick(item.value)} className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-sm hover:bg-slate-50 ${filters.datePreset === item.value ? 'font-semibold text-blue-800' : 'text-slate-700'}`}>{item.label}{filters.datePreset === item.value && <Check size={14} />}</button>)}
      {filters.datePreset === 'custom' && <div className="mt-1 grid grid-cols-2 gap-2 border-t border-slate-100 p-1.5 pt-2.5">
        <label className="text-xs font-medium text-slate-600">From<input type="date" value={filters.from} max={filters.to || undefined} onChange={(event) => onChange({ from: event.target.value })} className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-2 text-sm" /></label>
        <label className="text-xs font-medium text-slate-600">To<input type="date" value={filters.to} min={filters.from || undefined} onChange={(event) => onChange({ to: event.target.value })} className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-2 text-sm" /></label>
      </div>}
    </div>}
  </div>;
};

export const FilterChip: React.FC<{ label: string; onRemove: () => void }> = ({ label, onRemove }) => (
  <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 py-1 pl-3 pr-1.5 text-xs font-medium text-slate-700">
    {label}
    <button type="button" onClick={onRemove} aria-label={`Remove filter ${label}`} className="grid h-5 w-5 place-items-center rounded-full text-slate-500 hover:bg-slate-200 hover:text-slate-900"><X size={12} /></button>
  </span>
);
