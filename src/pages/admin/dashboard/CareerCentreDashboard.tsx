import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, Download, RefreshCw, Search } from 'lucide-react';
import { useApp } from '../../../context/AppContext';
import { apiRequest } from '../../../services/apiClient';
import { Button, StatePanel } from '../../../components/common/ui';
import {
  DashboardFilters, DashboardOverview, EMPTY_FILTERS, NO_COUNTRY, RESOURCE_GROUPS, SOURCES,
  countBy, filterSummary, locationOptions, shortProgramme, sliceOverview,
} from './model';
import { DateRangeSlicer, FilterChip, MultiSelect } from './Slicers';
import { WorldMap } from './WorldMap';
import { StudentPanel } from './StudentPanel';
import { downloadDashboardReport } from './exportReport';

const REFRESH_MS = 60_000;
const COLOURS = { live: '#257de0', waitingReview: '#9dc8f7', waiting: '#f2a600', confirmed: '#257de0', done: '#00b894', published: '#257de0', draft: '#b6d5f8' };
const pct = (part: number, whole: number) => whole ? Math.round((part / whole) * 100) : 0;
const plural = (count: number, word: string, many = `${word}s`) => `${count} ${count === 1 ? word : many}`;

const Panel: React.FC<{ title: string; subtitle?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string }> = ({ title, subtitle, action, children, className = '' }) => (
  <section className={`rounded-2xl border border-slate-200 bg-white p-5 ${className}`}>
    <header className="mb-4 flex items-start justify-between gap-3">
      <div><h3 className="font-semibold text-slate-900">{title}</h3>{subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}</div>
      {action}
    </header>
    {children}
  </section>
);

const LinkButton: React.FC<{ onClick: () => void; children: React.ReactNode }> = ({ onClick, children }) => (
  <button type="button" onClick={onClick} data-export="skip" className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-blue-700 hover:text-blue-900">{children}<ArrowUpRight size={14} /></button>
);

/** One horizontal bar split into labelled parts; the parts sit 2px apart. */
const SplitBar: React.FC<{ parts: Array<{ label: string; value: number; colour: string }>; max: number; label: string }> = ({ parts, max, label }) => {
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  return <div className="flex h-2.5 w-full gap-[2px] overflow-hidden rounded-full bg-slate-100" role="img" aria-label={`${label}: ${parts.map((part) => `${part.value} ${part.label.toLowerCase()}`).join(', ')}`}>
    {parts.filter((part) => part.value > 0).map((part) => <span key={part.label} title={`${part.label}: ${part.value}`} className="h-full first:rounded-l-full last:rounded-r-full" style={{ width: `${(part.value / Math.max(max, 1)) * 100}%`, background: part.colour }} />)}
    {total === 0 && <span className="sr-only">None</span>}
  </div>;
};

const Legend: React.FC<{ items: Array<{ label: string; colour: string }> }> = ({ items }) => (
  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">{items.map((item) => <span key={item.label} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: item.colour }} />{item.label}</span>)}</div>
);

export const CareerCentreDashboard: React.FC<{ onOpenStudent: (id: string) => void }> = ({ onOpenStudent }) => {
  const { navigate, showToast } = useApp();
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [, setClock] = useState(0);
  const [filters, setFilters] = useState<DashboardFilters>(EMPTY_FILTERS);
  const [query, setQuery] = useState('');
  const [visibleRows, setVisibleRows] = useState(10);
  const [openStudentId, setOpenStudentId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const reportRef = useRef<HTMLDivElement>(null);
  const directoryRef = useRef<HTMLElement>(null);

  const load = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true); else setLoading(true);
    try {
      const { data: overview } = await apiRequest<DashboardOverview>('/admin/dashboard/overview');
      setData(overview);
      setError('');
      setUpdatedAt(new Date());
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : 'The dashboard could not load';
      if (quiet) showToast(`Could not refresh the dashboard: ${message}`); else setError(message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [showToast]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') void load(true); }, REFRESH_MS);
    const tick = window.setInterval(() => setClock((value) => value + 1), 20_000);
    return () => { window.clearInterval(timer); window.clearInterval(tick); };
  }, [load]);

  const patch = (next: Partial<DashboardFilters>) => setFilters((current) => ({ ...current, ...next }));
  const sliced = useMemo(() => data ? sliceOverview(data, filters) : null, [data, filters]);

  const view = useMemo(() => {
    if (!data || !sliced) return null;
    const { students, employers, opportunities, resources, bookings, studentsForMap } = sliced;
    const opportunityIds = new Set(opportunities.map((item) => item.id));
    const matchedStudents = students.filter((student) => student.matches.some((match) => opportunityIds.has(match.opportunityId)));
    const matchPairs = students.reduce((sum, student) => sum + student.matches.filter((match) => opportunityIds.has(match.opportunityId)).length, 0);
    const bySource = SOURCES.map((source) => {
      const rows = opportunities.filter((item) => item.source === source);
      return { source, live: rows.filter((item) => item.status === 'Approved').length, waiting: rows.filter((item) => item.status === 'Pending Review').length, total: rows.length };
    });
    const topLocations = [...countBy(opportunities, (item) => item.location).entries()].filter(([place]) => place !== 'Not stated').sort((a, b) => b[1] - a[1]).slice(0, 5);
    const service = (kind: 'cv_review' | 'mock_interview') => {
      const rows = bookings.filter((item) => item.kind === kind);
      return { total: rows.filter((item) => item.stage !== 'Closed').length, waiting: rows.filter((item) => item.stage === 'Waiting').length, confirmed: rows.filter((item) => item.stage === 'Confirmed').length, done: rows.filter((item) => item.stage === 'Done').length, peer: rows.filter((item) => item.provider === 'peer').length };
    };
    const countries = countBy(studentsForMap.filter((item) => item.homeCountry), (item) => item.homeCountry);
    const resourceRows = RESOURCE_GROUPS.map((group) => {
      const rows = resources.filter((item) => item.group === group);
      return { group, published: rows.filter((item) => item.status === 'Published').length, other: rows.filter((item) => item.status !== 'Published').length, total: rows.length };
    });
    const programmeRows = data.programmes.map((programme) => {
      const rows = students.filter((student) => student.programmeId === programme.id);
      const matched = rows.filter((student) => student.matches.some((match) => opportunityIds.has(match.opportunityId))).length;
      return { id: programme.id, name: shortProgramme(programme.name), count: rows.length, matched };
    }).filter((row) => row.count > 0).sort((a, b) => b.count - a.count);
    return {
      students, employers, opportunities, resources, bookings, studentsForMap,
      withCv: students.filter((item) => item.hasCv).length,
      pendingEmployers: employers.filter((item) => item.status === 'Pending').length,
      approvedEmployers: employers.filter((item) => item.status === 'Approved').length,
      liveListings: opportunities.filter((item) => item.status === 'Approved').length,
      waitingListings: opportunities.filter((item) => item.status === 'Pending Review').length,
      matchedStudents: matchedStudents.length, matchPairs,
      bySource, topLocations, cv: service('cv_review'), mock: service('mock_interview'),
      countries, noCountry: studentsForMap.filter((item) => !item.homeCountry).length,
      resourceRows, publishedResources: resources.filter((item) => item.status === 'Published').length,
      programmeRows,
    };
  }, [data, sliced]);

  const bookingCounts = useMemo(() => {
    const counts = new Map<string, { cv: number; mock: number }>();
    (data?.bookings || []).forEach((item) => {
      [item.studentId, item.recipientId].filter(Boolean).forEach((id) => {
        const entry = counts.get(id!) || { cv: 0, mock: 0 };
        if (item.kind === 'cv_review') entry.cv += 1; else entry.mock += 1;
        counts.set(id!, entry);
      });
    });
    return counts;
  }, [data]);

  const directory = useMemo(() => {
    if (!view) return [];
    const needle = query.trim().toLowerCase();
    return view.students
      .filter((student) => !needle || [student.name, student.email, student.id, student.programme, student.homeCountry].some((value) => value.toLowerCase().includes(needle)))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [view, query]);

  if (loading && !data) return <StatePanel kind="loading" title="Loading the Career Centre dashboard" description="Counting students, companies, listings, learning resources and Career Support requests." />;
  if (error && !data) return <StatePanel kind="error" title="The dashboard could not load" description={error} action={<Button onClick={() => void load()}>Try again</Button>} />;
  if (!data || !view) return null;

  const toggleCountry = (country: string) => patch({ countries: filters.countries.includes(country) ? filters.countries.filter((item) => item !== country) : [...filters.countries, country] });
  const summary = filterSummary(data, filters);
  const anyFilter = summary.length > 0;
  const openStudent = openStudentId ? data.students.find((item) => item.id === openStudentId) : null;
  const sourceMax = Math.max(1, ...view.bySource.map((row) => row.total));
  const resourceMax = Math.max(1, ...view.resourceRows.map((row) => row.total));
  const programmeMax = Math.max(1, ...view.programmeRows.map((row) => row.count));
  const topCountries = [...view.countries.entries()].sort((a, b) => b[1] - a[1]);
  const countryOptions = [...countBy(data.students, (item) => item.homeCountry || NO_COUNTRY).entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([name, count]) => ({ value: name, label: name, count }));
  const minutes = updatedAt ? Math.floor((Date.now() - updatedAt.getTime()) / 60_000) : 0;

  const exportPdf = async () => {
    if (!reportRef.current) return;
    setExporting(true);
    try { await downloadDashboardReport(reportRef.current, summary); }
    catch (reason) { showToast(`Could not build the PDF: ${reason instanceof Error ? reason.message : 'export failed'}`); }
    finally { setExporting(false); }
  };

  const kpis = [
    { label: 'Students', value: view.students.length, note: `${view.withCv} with a CV on file`, onClick: () => directoryRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) },
    { label: 'Employers', value: view.employers.length, note: view.pendingEmployers ? `${view.pendingEmployers} waiting for approval` : 'None waiting for approval', attention: view.pendingEmployers > 0, onClick: () => navigate('adm-company-approvals') },
    { label: 'Internships posted', value: view.opportunities.length, note: `${view.liveListings} live, ${view.waitingListings} waiting for review`, onClick: () => navigate('adm-opportunities-discovery') },
    { label: 'Match rate', value: `${pct(view.matchedStudents, view.students.length)}%`, note: `${view.matchedStudents} of ${view.students.length} students, ${plural(view.matchPairs, 'match', 'matches')}`, onClick: () => directoryRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) },
    { label: 'Learning resources', value: view.publishedResources, note: `published, ${view.resources.length - view.publishedResources} not yet`, onClick: () => navigate('adm-learning-resources') },
  ];

  return <div className="space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Overview</h2>
        <p className="mt-0.5 flex items-center gap-2 text-sm text-slate-500"><span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" /></span>Live, updated {minutes < 1 ? 'just now' : `${minutes} min ago`}. Refreshes every minute.</p>
      </div>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" onClick={() => void load(true)} loading={refreshing}><RefreshCw size={14} />Refresh</Button>
        <Button size="sm" onClick={() => void exportPdf()} loading={exporting}><Download size={14} />Download report (PDF)</Button>
      </div>
    </div>

    <div className="sticky top-[63px] z-30 -mx-1 rounded-xl bg-[#f6f8fc]/95 px-1 py-2 backdrop-blur">
      <div className="flex flex-wrap items-center gap-2">
        <DateRangeSlicer filters={filters} onChange={patch} />
        <MultiSelect label="Programme" options={data.programmes.map((item) => ({ value: item.id, label: shortProgramme(item.name), count: data.students.filter((student) => student.programmeId === item.id).length }))} value={filters.programmes} onChange={(programmes) => patch({ programmes })} />
        <MultiSelect label="Location" searchable options={locationOptions(data).map((place) => ({ value: place, label: place }))} value={filters.locations} onChange={(locations) => patch({ locations })} />
        <MultiSelect label="Internship source" options={SOURCES.map((source) => ({ value: source, label: source, count: data.opportunities.filter((item) => item.source === source).length }))} value={filters.sources} onChange={(sources) => patch({ sources })} />
        <MultiSelect label="Resource category" options={RESOURCE_GROUPS.map((group) => ({ value: group, label: group, count: data.resources.filter((item) => item.group === group).length }))} value={filters.categories} onChange={(categories) => patch({ categories })} />
        <MultiSelect label="Home country" searchable options={countryOptions} value={filters.countries} onChange={(countries) => patch({ countries })} />
        {anyFilter && <button type="button" onClick={() => setFilters(EMPTY_FILTERS)} className="h-9 rounded-lg px-3 text-sm font-medium text-slate-600 hover:bg-slate-200/60">Clear all</button>}
      </div>
      {anyFilter && <div className="mt-2 flex flex-wrap gap-1.5">
        {filters.datePreset !== 'all' && <FilterChip label={summary[0]} onRemove={() => patch({ datePreset: 'all', from: '', to: '' })} />}
        {filters.programmes.map((id) => <FilterChip key={id} label={shortProgramme(data.programmes.find((item) => item.id === id)?.name || id)} onRemove={() => patch({ programmes: filters.programmes.filter((item) => item !== id) })} />)}
        {filters.locations.map((place) => <FilterChip key={place} label={place} onRemove={() => patch({ locations: filters.locations.filter((item) => item !== place) })} />)}
        {filters.sources.map((source) => <FilterChip key={source} label={source} onRemove={() => patch({ sources: filters.sources.filter((item) => item !== source) })} />)}
        {filters.categories.map((group) => <FilterChip key={group} label={group} onRemove={() => patch({ categories: filters.categories.filter((item) => item !== group) })} />)}
        {filters.countries.map((country) => <FilterChip key={country} label={`From ${country}`} onRemove={() => toggleCountry(country)} />)}
      </div>}
    </div>

    <div ref={reportRef} className="space-y-4">
      <section data-report-section className="grid grid-cols-2 overflow-hidden rounded-2xl border border-slate-200 bg-white sm:grid-cols-3 xl:grid-cols-5" aria-label="Key numbers">
        {kpis.map((kpi, index) => <button key={kpi.label} type="button" onClick={kpi.onClick} className={`group border-slate-200 p-5 text-left transition hover:bg-slate-50 ${index > 0 ? 'border-l' : ''} ${index >= 2 ? 'max-sm:border-t' : ''} ${index >= 3 ? 'sm:max-xl:border-t' : ''}`}>
          <p className="flex items-center justify-between text-sm font-medium text-slate-500">{kpi.label}<ArrowUpRight size={14} className="text-slate-300 transition group-hover:text-blue-600" data-export="skip" /></p>
          <p className="mt-2 text-3xl font-bold tabular-nums tracking-tight text-slate-900">{kpi.value}</p>
          <p className={`mt-1 text-xs ${kpi.attention ? 'font-medium text-amber-700' : 'text-slate-500'}`}>{kpi.note}</p>
        </button>)}
      </section>

      <div data-report-section className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2.5fr)_minmax(0,1fr)]">
        <Panel title="Internships by source" subtitle={plural(view.opportunities.length, 'listing')} action={<LinkButton onClick={() => navigate('adm-opportunities-discovery')}>Review</LinkButton>}>
          <ul className="space-y-3.5">
            {view.bySource.map((row) => <li key={row.source}>
              <div className="mb-1.5 flex items-baseline justify-between text-sm"><span className="text-slate-700">{row.source}</span><span className="font-semibold tabular-nums text-slate-900">{row.total}</span></div>
              <SplitBar label={row.source} max={sourceMax} parts={[{ label: 'Live', value: row.live, colour: COLOURS.live }, { label: 'Waiting for review', value: row.waiting, colour: COLOURS.waitingReview }]} />
            </li>)}
          </ul>
          <div className="mt-4"><Legend items={[{ label: 'Live', colour: COLOURS.live }, { label: 'Waiting for review', colour: COLOURS.waitingReview }]} /></div>
          <h4 className="mt-6 text-sm font-semibold text-slate-900">Top locations</h4>
          <ol className="mt-2 space-y-1.5">
            {view.topLocations.map(([place, count]) => <li key={place} className="flex items-center justify-between text-sm"><button type="button" onClick={() => patch({ locations: filters.locations.includes(place) ? filters.locations : [...filters.locations, place] })} className="truncate text-left text-slate-700 hover:text-blue-700">{place}</button><span className="tabular-nums text-slate-500">{count}</span></li>)}
            {view.topLocations.length === 0 && <li className="text-sm text-slate-500">No listings in this view.</li>}
          </ol>
        </Panel>

        <Panel
          title="Where students are from"
          subtitle={topCountries.length ? `${plural(topCountries.length, 'country', 'countries')}${view.noCountry ? `, ${view.noCountry} student${view.noCountry === 1 ? " hasn't" : "s haven't"} set a home country` : ''}` : 'No student has set a home country yet'}
          action={filters.countries.length ? <button type="button" data-export="skip" onClick={() => patch({ countries: [] })} className="text-sm font-medium text-blue-700 hover:text-blue-900">Show all countries</button> : undefined}
        >
          <WorldMap counts={view.countries} total={view.studentsForMap.length} selected={filters.countries} onToggle={toggleCountry} />
          {topCountries.length > 0 && <div className="mt-4 flex flex-wrap gap-1.5">
            {topCountries.slice(0, 8).map(([country, count]) => {
              const active = filters.countries.includes(country);
              return <button key={country} type="button" onClick={() => toggleCountry(country)} className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-sm transition ${active ? 'border-slate-900 bg-slate-900 text-white' : 'border-slate-200 text-slate-700 hover:border-slate-300'}`}>{country}<span className={`tabular-nums ${active ? 'text-slate-300' : 'text-slate-400'}`}>{count}</span></button>;
            })}
            {topCountries.length > 8 && <span className="self-center px-1 text-sm text-slate-500">and {topCountries.length - 8} more</span>}
          </div>}
          <p className="mt-3 text-xs text-slate-400">Counts per country only. Students choose their home country on their profile.</p>
        </Panel>

        <Panel title="Career Support" subtitle="CV reviews and mock interviews" action={<LinkButton onClick={() => navigate('adm-career-requests')}>Requests</LinkButton>}>
          {[{ title: 'CV reviews', stats: view.cv }, { title: 'Mock interviews', stats: view.mock }].map(({ title, stats }, index) => <div key={title} className={index ? 'mt-5 border-t border-slate-100 pt-5' : ''}>
            <div className="flex items-baseline justify-between"><h4 className="text-sm font-semibold text-slate-900">{title}</h4><span className="text-2xl font-bold tabular-nums text-slate-900">{stats.total}</span></div>
            <div className="mt-2"><SplitBar label={title} max={stats.waiting + stats.confirmed + stats.done} parts={[{ label: 'Done', value: stats.done, colour: COLOURS.done }, { label: 'Confirmed', value: stats.confirmed, colour: COLOURS.confirmed }, { label: 'Waiting', value: stats.waiting, colour: COLOURS.waiting }]} /></div>
            <dl className="mt-3 grid grid-cols-3 gap-2 text-sm">
              {[['Done', stats.done, COLOURS.done], ['Confirmed', stats.confirmed, COLOURS.confirmed], ['Waiting', stats.waiting, COLOURS.waiting]].map(([label, value, colour]) => <div key={label as string}><dt className="flex items-center gap-1.5 text-xs text-slate-500"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: colour as string }} />{label}</dt><dd className="mt-0.5 font-semibold tabular-nums text-slate-900">{value}</dd></div>)}
            </dl>
            {title === 'Mock interviews' && stats.peer > 0 && <p className="mt-2 text-xs text-slate-500">{stats.peer} of these are between two students.</p>}
          </div>)}
          <p className="mt-5 text-xs text-slate-400">Waiting means a student is in the queue or a time is still being agreed. Cancelled and declined requests are not counted.</p>
        </Panel>
      </div>

      <div data-report-section className="grid gap-4 lg:grid-cols-2">
        <Panel title="Learning resources by category" subtitle={`${view.publishedResources} published of ${view.resources.length}`} action={<LinkButton onClick={() => navigate('adm-learning-resources')}>Open</LinkButton>}>
          <ul className="space-y-3.5">
            {view.resourceRows.map((row) => <li key={row.group}>
              <div className="mb-1.5 flex items-baseline justify-between text-sm"><button type="button" onClick={() => patch({ categories: filters.categories.includes(row.group) ? filters.categories.filter((item) => item !== row.group) : [...filters.categories, row.group] })} className="text-slate-700 hover:text-blue-700">{row.group}</button><span className="tabular-nums text-slate-500"><span className="font-semibold text-slate-900">{row.published}</span> published{row.other ? `, ${row.other} not yet` : ''}</span></div>
              <SplitBar label={row.group} max={resourceMax} parts={[{ label: 'Published', value: row.published, colour: COLOURS.published }, { label: 'Not published yet', value: row.other, colour: COLOURS.draft }]} />
            </li>)}
          </ul>
          <div className="mt-4"><Legend items={[{ label: 'Published', colour: COLOURS.published }, { label: 'Draft, in review or hidden', colour: COLOURS.draft }]} /></div>
        </Panel>

        <Panel title="Students by programme" subtitle="Share of each programme with at least one strong match">
          <ul className="space-y-3">
            {view.programmeRows.map((row) => <li key={row.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5">
              <button type="button" onClick={() => patch({ programmes: filters.programmes.includes(row.id) ? filters.programmes.filter((item) => item !== row.id) : [...filters.programmes, row.id] })} className="truncate text-left text-sm text-slate-700 hover:text-blue-700">{row.name}</button>
              <span className="text-sm tabular-nums text-slate-500"><span className="font-semibold text-slate-900">{row.count}</span> · {pct(row.matched, row.count)}% matched</span>
              <div className="col-span-2"><SplitBar label={row.name} max={programmeMax} parts={[{ label: 'Matched', value: row.matched, colour: COLOURS.live }, { label: 'No strong match yet', value: row.count - row.matched, colour: COLOURS.draft }]} /></div>
            </li>)}
            {view.programmeRows.length === 0 && <li className="text-sm text-slate-500">No students in this view.</li>}
          </ul>
          <div className="mt-4"><Legend items={[{ label: 'Has a strong match (80+)', colour: COLOURS.live }, { label: 'No strong match yet', colour: COLOURS.draft }]} /></div>
        </Panel>
      </div>
    </div>

    <section ref={directoryRef} className="scroll-mt-20 rounded-2xl border border-slate-200 bg-white">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
        <div><h3 className="font-semibold text-slate-900">Students</h3><p className="mt-0.5 text-sm text-slate-500">{directory.length === view.students.length ? plural(view.students.length, 'student') : `${directory.length} of ${view.students.length} students`}. Click a student to see their profile.</p></div>
        <label className="relative w-full sm:w-80"><Search size={15} className="absolute left-3 top-2.5 text-slate-400" aria-hidden="true" /><input value={query} onChange={(event) => { setQuery(event.target.value); setVisibleRows(10); }} placeholder="Search by name, email, student ID or country" aria-label="Search students" className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-3 text-sm outline-none focus:border-blue-500" /></label>
      </header>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="text-xs text-slate-500"><tr className="border-b border-slate-100"><th className="px-5 py-2.5 font-medium">Student</th><th className="px-3 py-2.5 font-medium">Programme</th><th className="px-3 py-2.5 font-medium">Home country</th><th className="px-3 py-2.5 text-right font-medium">Matches</th><th className="px-3 py-2.5 text-right font-medium">CV reviews</th><th className="px-5 py-2.5 text-right font-medium">Mock interviews</th></tr></thead>
          <tbody>
            {directory.slice(0, visibleRows).map((student) => {
              const counts = bookingCounts.get(student.id) || { cv: 0, mock: 0 };
              return <tr key={student.id} onClick={() => setOpenStudentId(student.id)} className="cursor-pointer border-b border-slate-100 last:border-0 hover:bg-slate-50">
                <td className="px-5 py-3"><button type="button" onClick={(event) => { event.stopPropagation(); setOpenStudentId(student.id); }} className="text-left"><span className="block font-medium text-slate-900">{student.name}</span><span className="block text-xs text-slate-500">{student.email}</span></button></td>
                <td className="px-3 py-3 text-slate-700">{shortProgramme(student.programme)}</td>
                <td className="px-3 py-3 text-slate-700">{student.homeCountry || <span className="text-slate-400">Not set</span>}</td>
                <td className="px-3 py-3 text-right tabular-nums text-slate-900">{student.matchCount}</td>
                <td className="px-3 py-3 text-right tabular-nums text-slate-900">{counts.cv}</td>
                <td className="px-5 py-3 text-right tabular-nums text-slate-900">{counts.mock}</td>
              </tr>;
            })}
            {directory.length === 0 && <tr><td colSpan={6} className="px-5 py-8 text-center text-sm text-slate-500">{query ? `No student matches "${query}".` : 'No students in this view.'}</td></tr>}
          </tbody>
        </table>
      </div>
      {directory.length > visibleRows && <div className="border-t border-slate-100 px-5 py-3"><button type="button" onClick={() => setVisibleRows((count) => count + 20)} className="text-sm font-medium text-blue-700 hover:text-blue-900">Show {Math.min(20, directory.length - visibleRows)} more</button></div>}
    </section>

    {data.hasSampleData && <p className="pt-2 text-center text-xs text-slate-400">Sample data</p>}

    {openStudent && <StudentPanel student={openStudent} bookings={data.bookings} onClose={() => setOpenStudentId(null)} onOpenFull={() => { setOpenStudentId(null); onOpenStudent(openStudent.id); }} />}
  </div>;
};
