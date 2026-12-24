import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { DemoTag } from '../common/DemoTag';
import { CalendarClock, Check, ChevronDown, CircleDot, Clock, MapPin, Search, Video, X } from 'lucide-react';
import { Badge } from '../common/ui';
import {
  STATUS_META,
  SupportBooking,
  SupportPerson,
  SupportSlot,
  SupportStatus,
  TIME_OPTIONS,
  careerSupportApi,
  formatDateTime,
  formatDay,
  formatTime,
  localDayKey,
  todayInputValue,
} from '../../services/careerSupportService';

const cx = (...classes: Array<string | false | null | undefined>) => classes.filter(Boolean).join(' ');

/* ---------- Select (styled native dropdown) ---------- */

export interface SelectOption {
  value: string;
  label: string;
}

interface SelectFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  hint?: string;
  required?: boolean;
  icon?: React.ReactNode;
  className?: string;
}

export const SelectField: React.FC<SelectFieldProps> = ({ className, hint, icon, label, onChange, options, placeholder, required, value }) => {
  const id = useId();
  return (
    <div className={cx('ui-field', className)}>
      <label className="ui-field__label" htmlFor={id}>
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </label>
      <div className="relative">
        {icon && <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400">{icon}</span>}
        <select
          id={id}
          value={value}
          required={required}
          onChange={(event) => onChange(event.target.value)}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className={cx('ui-field__control cursor-pointer appearance-none pr-10', icon ? 'pl-9' : '', !value && 'text-slate-400')}
        >
          {placeholder !== undefined && <option value="" disabled>{placeholder}</option>}
          {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
      </div>
      {hint && <p className="ui-field__hint" id={`${id}-hint`}>{hint}</p>}
    </div>
  );
};

/* ---------- Small pieces ---------- */

export const Avatar: React.FC<{ person: Pick<SupportPerson, 'initials' | 'name'>; size?: 'sm' | 'md' }> = ({ person, size = 'md' }) => (
  <span
    aria-hidden="true"
    className={cx(
      'grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-blue-600 to-indigo-600 font-bold text-white',
      size === 'sm' ? 'h-8 w-8 text-[11px]' : 'h-10 w-10 text-xs',
    )}
  >
    {person.initials || person.name.slice(0, 2).toUpperCase()}
  </span>
);

export const StatusBadge: React.FC<{ status: SupportStatus }> = ({ status }) => (
  <Badge variant={STATUS_META[status].tone}>{STATUS_META[status].label}</Badge>
);

export const Segmented = <T extends string>({ label, onChange, options, value }: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string; count?: number }[];
}) => (
  <div role="tablist" aria-label={label} className="inline-flex rounded-xl bg-slate-100 p-1">
    {options.map((option) => (
      <button
        key={option.value}
        type="button"
        role="tab"
        aria-selected={value === option.value}
        onClick={() => onChange(option.value)}
        className={cx(
          'inline-flex min-h-9 items-center gap-2 rounded-lg px-4 text-sm font-semibold transition',
          value === option.value ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800',
        )}
      >
        {option.label}
        {option.count !== undefined && (
          <span className={cx('rounded-full px-1.5 text-[11px] font-bold', value === option.value ? 'bg-blue-600 text-white' : 'bg-slate-200 text-slate-600')}>
            {option.count}
          </span>
        )}
      </button>
    ))}
  </div>
);

export const EmptyState: React.FC<{ icon: React.ReactNode; title: string; description: string; action?: React.ReactNode }> = ({ action, description, icon, title }) => (
  <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
    <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-blue-50 text-blue-700">{icon}</span>
    <h3 className="mt-4 text-base font-bold text-slate-900">{title}</h3>
    <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-slate-500">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);

export const SessionMeta: React.FC<{ booking: Pick<SupportBooking, 'scheduledAt' | 'durationMinutes' | 'mode' | 'location' | 'availability'> }> = ({ booking }) => (
  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
    {booking.scheduledAt ? (
      <span className="inline-flex items-center gap-1.5"><CalendarClock className="h-3.5 w-3.5 text-blue-600" aria-hidden="true" />{formatDateTime(booking.scheduledAt)} · {booking.durationMinutes} min</span>
    ) : (
      <span className="inline-flex items-center gap-1.5"><Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />Free: {booking.availability || 'no time yet'}</span>
    )}
    {booking.mode && (
      <span className="inline-flex items-center gap-1.5">
        {booking.mode === 'Online' ? <Video className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" /> : <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />}
        {booking.location || booking.mode}
      </span>
    )}
  </div>
);

/* ---------- Timeline ---------- */

export const RequestTimeline: React.FC<{ booking: SupportBooking }> = ({ booking }) => {
  const find = (status: SupportStatus) => [...booking.history].reverse().find((entry) => entry.status === status);
  const sent = booking.history[0];
  const ended = booking.status === 'rejected' || booking.status === 'cancelled';
  const steps: { label: string; at?: string; state: 'done' | 'current' | 'todo' | 'stopped' }[] = [
    { label: booking.history[0]?.status === 'queued' ? 'Joined queue' : 'Sent', at: sent?.at, state: 'done' },
  ];
  const proposed = find('rescheduled');
  if (proposed) steps.push({ label: 'New time proposed', at: proposed.at, state: booking.status === 'rescheduled' ? 'current' : 'done' });
  if (ended) {
    const end = find(booking.status);
    steps.push({ label: booking.status === 'rejected' ? 'Declined' : 'Cancelled', at: end?.at, state: 'stopped' });
  } else {
    const accepted = find('accepted');
    const done = find('completed');
    steps.push({ label: 'Confirmed', at: accepted?.at, state: accepted ? 'done' : booking.status === 'rescheduled' ? 'todo' : 'current' });
    steps.push({ label: booking.feedback ? 'Done · feedback' : 'Done', at: done?.at, state: done ? 'done' : booking.status === 'accepted' ? 'current' : 'todo' });
  }
  return (
    <ol className="flex items-start" aria-label="Request progress">
      {steps.map((step, index) => (
        <li key={step.label} className="relative flex flex-1 flex-col items-center text-center">
          {index > 0 && (
            <span aria-hidden="true" className={cx('absolute right-1/2 top-3 h-0.5 w-full -translate-y-1/2', step.state === 'todo' ? 'bg-slate-200' : step.state === 'stopped' ? 'bg-rose-200' : 'bg-blue-500')} />
          )}
          <span
            className={cx(
              'relative z-10 grid h-6 w-6 place-items-center rounded-full border-2',
              step.state === 'done' && 'border-blue-600 bg-blue-600 text-white',
              step.state === 'current' && 'border-blue-600 bg-white text-blue-600',
              step.state === 'todo' && 'border-slate-200 bg-white text-slate-300',
              step.state === 'stopped' && 'border-rose-500 bg-rose-500 text-white',
            )}
          >
            {step.state === 'done' ? <Check className="h-3.5 w-3.5" aria-hidden="true" />
              : step.state === 'stopped' ? <X className="h-3.5 w-3.5" aria-hidden="true" />
                : <CircleDot className="h-3 w-3" aria-hidden="true" />}
          </span>
          <span className={cx('mt-1.5 text-[11px] font-semibold', step.state === 'todo' ? 'text-slate-400' : 'text-slate-700')}>{step.label}</span>
          {step.at && <span className="text-[10px] text-slate-400">{formatDay(step.at)}</span>}
        </li>
      ))}
    </ol>
  );
};

/* ---------- Slot picker (day strip + time chips) ---------- */

export const SlotPicker: React.FC<{ slots: SupportSlot[]; selectedId: string; onSelect: (slot: SupportSlot) => void }> = ({ onSelect, selectedId, slots }) => {
  const days = useMemo(() => {
    const groups = new Map<string, SupportSlot[]>();
    slots.forEach((slot) => {
      const key = localDayKey(slot.startsAt);
      groups.set(key, [...(groups.get(key) || []), slot]);
    });
    return [...groups.entries()];
  }, [slots]);
  const selectedDay = slots.find((slot) => slot.id === selectedId);
  const [activeDay, setActiveDay] = useState(selectedDay ? localDayKey(selectedDay.startsAt) : days[0]?.[0] || '');
  useEffect(() => {
    if (!days.some(([key]) => key === activeDay)) setActiveDay(days[0]?.[0] || '');
  }, [days, activeDay]);
  const daySlots = days.find(([key]) => key === activeDay)?.[1] || [];

  return (
    <div className="space-y-4">
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="listbox" aria-label="Available days">
        {days.map(([key, items]) => {
          const date = new Date(items[0].startsAt);
          const active = key === activeDay;
          return (
            <button
              key={key}
              type="button"
              role="option"
              aria-selected={active}
              onClick={() => setActiveDay(key)}
              className={cx(
                'flex min-w-[4.5rem] shrink-0 flex-col items-center rounded-xl border px-3 py-2.5 transition',
                active ? 'border-blue-600 bg-blue-600 text-white shadow-md shadow-blue-600/20' : 'border-slate-200 bg-white text-slate-700 hover:border-blue-300',
              )}
            >
              <span className={cx('text-[11px] font-semibold uppercase', active ? 'text-blue-100' : 'text-slate-400')}>{date.toLocaleDateString(undefined, { weekday: 'short' })}</span>
              <span className="text-lg font-bold leading-tight">{date.getDate()}</span>
              <span className={cx('text-[11px]', active ? 'text-blue-100' : 'text-slate-500')}>{date.toLocaleDateString(undefined, { month: 'short' })}</span>
              <span className={cx('mt-1 text-[10px] font-semibold', active ? 'text-white' : 'text-emerald-600')}>{items.length} open</span>
            </button>
          );
        })}
      </div>
      <div className="grid gap-2 sm:grid-cols-2" role="listbox" aria-label="Available times">
        {daySlots.map((slot) => {
          const active = slot.id === selectedId;
          return (
            <button
              key={slot.id}
              type="button"
              role="option"
              aria-selected={active}
              onClick={() => onSelect(slot)}
              className={cx(
                'flex items-start gap-3 rounded-xl border p-3 text-left transition',
                active ? 'border-blue-600 bg-blue-50 ring-2 ring-blue-600/20' : 'border-slate-200 bg-white hover:border-blue-300 hover:bg-slate-50',
              )}
            >
              <span className={cx('mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border-2', active ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300')}>
                {active && <Check className="h-3 w-3" aria-hidden="true" />}
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-bold text-slate-900">{formatTime(slot.startsAt)} <span className="font-medium text-slate-500">· {slot.durationMinutes} min</span></span>
                <span className="mt-0.5 flex items-center gap-1 text-xs text-slate-500">
                  {slot.mode === 'Online' ? <Video className="h-3 w-3" aria-hidden="true" /> : <MapPin className="h-3 w-3" aria-hidden="true" />}
                  <span className="truncate">{slot.location}</span>
                </span>
                <span className="mt-0.5 block text-[11px] text-slate-400">with {slot.staffName}{slot.remaining > 1 ? ` · ${slot.remaining} places left` : ''}</span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
};

/* ---------- Date + time proposal ---------- */

export const DateTimeProposal: React.FC<{
  day: string;
  time: string;
  onDayChange: (value: string) => void;
  onTimeChange: (value: string) => void;
  label?: string;
}> = ({ day, label = 'Proposed time', onDayChange, onTimeChange, time }) => {
  const dayId = useId();
  return (
    <fieldset className="grid gap-3 sm:grid-cols-2">
      <legend className="sr-only">{label}</legend>
      <div className="ui-field">
        <label className="ui-field__label" htmlFor={dayId}>Date <span aria-hidden="true">*</span></label>
        <input id={dayId} type="date" min={todayInputValue(0)} value={day} onChange={(event) => onDayChange(event.target.value)} className="ui-field__control" required />
      </div>
      <SelectField label="Time" required value={time} onChange={onTimeChange} options={TIME_OPTIONS} placeholder="Pick a time" icon={<Clock className="h-4 w-4" />} />
    </fieldset>
  );
};

/* ---------- Peer picker (search as you type) ---------- */

export const PeerPicker: React.FC<{ selected: SupportPerson | null; onSelect: (person: SupportPerson | null) => void }> = ({ onSelect, selected }) => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SupportPerson[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const listId = useId();
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (selected) return;
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      careerSupportApi.searchPeers(query)
        .then((items) => { if (!cancelled) { setResults(items); setError(''); setHighlight(0); } })
        .catch((err: Error) => { if (!cancelled) setError(err.message); })
        .finally(() => { if (!cancelled) setLoading(false); });
    }, 220);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [query, selected]);

  useEffect(() => {
    const close = (event: MouseEvent) => { if (!boxRef.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  if (selected) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50/60 p-3">
        <Avatar person={selected} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-bold text-slate-900">{selected.name}</p>
          <p className="truncate text-xs text-slate-500">{[selected.programme, selected.location].filter(Boolean).join(' · ') || 'APU student'}</p>
        </div>
        <button type="button" onClick={() => { onSelect(null); setQuery(''); }} className="rounded-lg px-3 py-1.5 text-xs font-bold text-blue-700 hover:bg-blue-100">Change</button>
      </div>
    );
  }

  const choose = (person: SupportPerson) => { onSelect(person); setOpen(false); };

  return (
    <div ref={boxRef} className="relative">
      <label className="ui-field__label mb-1.5 block" htmlFor={`${listId}-input`}>Find a student <span aria-hidden="true">*</span></label>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
        <input
          id={`${listId}-input`}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          autoComplete="off"
          value={query}
          placeholder="Type a name, for example Ahmed"
          onFocus={() => setOpen(true)}
          onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
          onKeyDown={(event) => {
            if (event.key === 'ArrowDown') { event.preventDefault(); setOpen(true); setHighlight((value) => Math.min(value + 1, results.length - 1)); }
            if (event.key === 'ArrowUp') { event.preventDefault(); setHighlight((value) => Math.max(value - 1, 0)); }
            if (event.key === 'Enter' && open && results[highlight]) { event.preventDefault(); choose(results[highlight]); }
            if (event.key === 'Escape') setOpen(false);
          }}
          className="ui-field__control pl-9"
        />
      </div>
      {open && (
        <ul id={listId} role="listbox" className="absolute z-30 mt-2 max-h-72 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl">
          {loading && results.length === 0 && <li className="px-3 py-3 text-sm text-slate-500">Searching…</li>}
          {error && <li className="px-3 py-3 text-sm text-rose-600">{error}</li>}
          {!loading && !error && results.length === 0 && <li className="px-3 py-3 text-sm text-slate-500">No registered student matches “{query}”.</li>}
          {results.map((person, index) => (
            <li key={person.id} role="option" aria-selected={index === highlight}>
              <button
                type="button"
                onMouseEnter={() => setHighlight(index)}
                onClick={() => choose(person)}
                className={cx('flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left', index === highlight ? 'bg-blue-50' : 'hover:bg-slate-50')}
              >
                <Avatar person={person} size="sm" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold text-slate-900">{person.name}<DemoTag show={person.isDemo} /></span>
                  <span className="block truncate text-xs text-slate-500">{[person.programme, person.location].filter(Boolean).join(' · ') || 'APU student'}</span>
                </span>
                {person.skills && person.skills.length > 0 && (
                  <span className="hidden gap-1 sm:flex">
                    {person.skills.slice(0, 2).map((skill) => <span key={skill} className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">{skill}</span>)}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
