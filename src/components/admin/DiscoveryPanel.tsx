import React from 'react';
import { ChevronDown, LoaderCircle, Search } from 'lucide-react';

export type DiscoveryTab = 'discover' | 'review' | 'published';
export type DiscoverySource = 'careerjet' | 'web_search' | 'internship_discovery';

export interface DiscoveryOption {
  label: string;
  value: string;
}

interface DiscoverySelectProps {
  label: string;
  value: string;
  options: DiscoveryOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  className?: string;
}

export const DiscoverySelect: React.FC<DiscoverySelectProps> = ({
  className = '',
  disabled = false,
  label,
  onChange,
  options,
  value,
}) => (
  <span className={`relative block ${className}`}>
    <select
      aria-label={label}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
      className="w-full appearance-none rounded-lg border border-slate-300 bg-white px-3 py-2.5 pr-9 text-sm font-medium text-slate-700 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-400"
    >
      {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
    </select>
    <ChevronDown size={16} aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500" />
  </span>
);

interface DiscoveryPanelProps {
  source: DiscoverySource;
  tab: DiscoveryTab;
  onTabChange: (tab: DiscoveryTab) => void;
  stats: { imported: number; pending: number; published: number };
  loadingStats: boolean;
  program: string;
  programs: DiscoveryOption[];
  onProgramChange: (value: string) => void;
  location: string;
  locations: DiscoveryOption[];
  onLocationChange: (value: string) => void;
  skillOptions: string[];
  selectedSkills: string[];
  onSkillToggle: (skill: string) => void;
  onDiscover: () => void;
  discoverLabel: string;
  searching: boolean;
  filtersDisabled?: boolean;
  hideControls?: boolean;
  statusBanner?: React.ReactNode;
  children: React.ReactNode;
}

const tabLabels: Array<{ id: DiscoveryTab; label: string; stat: 'pending' | 'published' | null }> = [
  { id: 'discover', label: 'Discover', stat: null },
  { id: 'review', label: 'Pending Review', stat: 'pending' },
  { id: 'published', label: 'Published', stat: 'published' },
];

export const DiscoveryPanel: React.FC<DiscoveryPanelProps> = ({
  children,
  discoverLabel,
  filtersDisabled = false,
  hideControls = false,
  location,
  locations,
  loadingStats,
  onDiscover,
  onLocationChange,
  onProgramChange,
  onSkillToggle,
  onTabChange,
  program,
  programs,
  searching,
  selectedSkills,
  skillOptions,
  source,
  stats,
  statusBanner,
  tab,
}) => (
  <section className="space-y-4">
    {statusBanner}
    {!hideControls && <section aria-label={`${source} discovery filters`} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto] lg:items-end">
        <label className="space-y-1.5 text-xs font-bold uppercase tracking-wide text-slate-500">
          Program
          <DiscoverySelect label="Program" value={program} options={programs} onChange={onProgramChange} disabled={filtersDisabled} />
        </label>
        <label className="space-y-1.5 text-xs font-bold uppercase tracking-wide text-slate-500">
          Location
          <DiscoverySelect label="Location" value={location} options={locations} onChange={onLocationChange} disabled={filtersDisabled} />
        </label>
        {tab === 'discover' && <button
          type="button"
          onClick={onDiscover}
          disabled={searching || filtersDisabled}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {searching ? <LoaderCircle size={16} className="animate-spin" /> : <Search size={16} />}
          {searching ? 'Searching…' : discoverLabel}
        </button>}
      </div>
      <div className="mt-4 border-t border-slate-100 pt-3">
        <p className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">Suggested skills <span className="font-medium normal-case tracking-normal text-slate-400">· optional</span></p>
        {skillOptions.length ? <div className="flex flex-wrap gap-2">
          {skillOptions.map((skill) => {
            const selected = selectedSkills.includes(skill);
            return <button
              key={skill}
              type="button"
              aria-pressed={selected}
              onClick={() => onSkillToggle(skill)}
              className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${selected ? 'border-blue-600 bg-blue-50 text-blue-800' : 'border-slate-200 bg-white text-slate-600 hover:border-blue-300 hover:bg-slate-50'}`}
            >{skill}</button>;
          })}
        </div> : <p className="text-sm text-slate-400">Suggested skills are not available for this program.</p>}
      </div>
    </section>}

    {!hideControls && <section aria-label="Opportunity counts" className="grid grid-cols-3 gap-2 sm:gap-3">
      {([
        ['Imported', stats.imported],
        ['Pending review', stats.pending],
        ['Published', stats.published],
      ] as const).map(([label, count]) => <article key={label} className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
        <p className="text-[11px] font-semibold text-slate-500 sm:text-sm">{label}</p>
        <p className="mt-1 text-xl font-extrabold text-slate-900 sm:text-2xl">{loadingStats ? '—' : count}</p>
      </article>)}
    </section>}

    {!hideControls && <nav className="flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-1.5" aria-label={`${source} workflow`}>
      {tabLabels.map(({ id, label, stat }) => <button
        key={id}
        type="button"
        role="tab"
        aria-selected={tab === id}
        onClick={() => onTabChange(id)}
        className={`shrink-0 rounded-lg px-3 py-2 text-xs font-bold transition sm:px-4 sm:text-sm ${tab === id ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'}`}
      >
        {label}{stat ? ` (${stats[stat]})` : ''}
      </button>)}
    </nav>}
    {children}
  </section>
);
