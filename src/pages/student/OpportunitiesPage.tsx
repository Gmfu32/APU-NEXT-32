import React, { useEffect, useMemo, useRef, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import { ArrowDownUp, ArrowRight, BriefcaseBusiness, CalendarDays, Check, ExternalLink, Heart, MapPin, RotateCcw, Search, X } from 'lucide-react';
import { Badge, Button, Card, PageHeader, StatePanel, TextField } from '../../components/common/ui';
import { useApp } from '../../context/AppContext';
import { getStrongMatches, MatchResult } from '../../services/matching';
import { Opportunity } from '../../types';

type Tab = 'for-you' | 'interested' | 'passed' | 'applications';
type SortOrder = 'match' | 'deadline' | 'company';
interface OpportunitiesPageProps {
  initialTab?: Tab;
}

interface OpportunityItem {
  opportunity: Opportunity;
  result: MatchResult | null;
}

const isUsableExternalUrl = (value: string | undefined): value is string =>
  Boolean(value && /^https:\/\//i.test(value) && !/localhost|127\.0\.0\.1|\/api\/|backend/i.test(value));

const formatDate = (value: string) => {
  const parsed = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
};

export const OpportunitiesPage: React.FC<OpportunitiesPageProps> = ({ initialTab = 'for-you' }) => {
  const {
    studentProfile,
    opportunities,
    matchResponses,
    appliedOpportunityMap,
    respondToMatch,
    applyToOpportunity,
    focusedEntityId,
    navigate,
    refreshWorkspaceData,
    workspaceDataError,
    workspaceDataStatus,
  } = useApp();
  const [tab, setTab] = useState<Tab>(initialTab);
  const [query, setQuery] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [sortOrder, setSortOrder] = useState<SortOrder>('match');
  const [selectedOpportunityId, setSelectedOpportunityId] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [shareCvConsent, setShareCvConsent] = useState(false);
  const [applicationSubmitting, setApplicationSubmitting] = useState(false);
  const [applicationError, setApplicationError] = useState('');
  const detailsDialogRef = useRef<HTMLElement | null>(null);

  const matches = useMemo(() => getStrongMatches(studentProfile, opportunities), [studentProfile, opportunities]);
  const applicationItems = useMemo<OpportunityItem[]>(
    () => opportunities
      .filter(({ id }) => Boolean(appliedOpportunityMap[id]))
      .map((opportunity) => ({ opportunity, result: null })),
    [opportunities, appliedOpportunityMap],
  );
  const baseItems = useMemo<OpportunityItem[]>(() => {
    if (tab === 'applications') return applicationItems;
    return matches
      .filter(({ opportunity }) => {
        const response = matchResponses[opportunity.id];
        if (appliedOpportunityMap[opportunity.id]) return false;
        if (tab === 'for-you') return !response;
        return response === tab;
      })
      .map(({ opportunity, result }) => ({ opportunity, result }));
  }, [tab, applicationItems, matches, matchResponses, appliedOpportunityMap]);
  const visible = useMemo(() => {
    const search = query.trim().toLowerCase();
    return baseItems
      .filter(({ opportunity }) => {
        const searchText = [
          opportunity.title,
          opportunity.company,
          opportunity.location,
          opportunity.industry,
          ...opportunity.skills,
        ].join(' ').toLowerCase();
        return (!search || searchText.includes(search))
          && (!locationFilter || opportunity.location === locationFilter)
          && (!roleFilter || opportunity.roleType === roleFilter);
      })
      .sort((a, b) => {
        if (sortOrder === 'company') return a.opportunity.company.localeCompare(b.opportunity.company);
        if (sortOrder === 'deadline') {
          const aDeadline = a.opportunity.deadline ? new Date(a.opportunity.deadline).getTime() : Number.POSITIVE_INFINITY;
          const bDeadline = b.opportunity.deadline ? new Date(b.opportunity.deadline).getTime() : Number.POSITIVE_INFINITY;
          return aDeadline - bDeadline;
        }
        return (b.result?.score ?? 0) - (a.result?.score ?? 0);
      });
  }, [baseItems, query, locationFilter, roleFilter, sortOrder]);

  const locations = useMemo(
    () => [...new Set(baseItems.map(({ opportunity }) => opportunity.location).filter(Boolean))].sort((a, b) => a.localeCompare(b)),
    [baseItems],
  );
  const roleTypes = useMemo(
    () => [...new Set(baseItems.map(({ opportunity }) => opportunity.roleType).filter(Boolean))].sort((a, b) => a.localeCompare(b)),
    [baseItems],
  );
  const selectedOpportunity = opportunities.find(({ id }) => id === selectedOpportunityId) ?? null;
  const selectedMatch = selectedOpportunity
    ? matches.find(({ opportunity }) => opportunity.id === selectedOpportunity.id)?.result ?? null
    : null;
  const selectedApplication = selectedOpportunity ? appliedOpportunityMap[selectedOpportunity.id] : undefined;

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    if (!focusedEntityId) return;
    const match = matches.find(({ opportunity }) => opportunity.id === focusedEntityId);
    if (!match) return;
    const response = matchResponses[focusedEntityId];
    const targetTab: Tab = appliedOpportunityMap[focusedEntityId]
      ? 'applications'
      : response === 'interested' || response === 'passed'
        ? response
        : 'for-you';
    setTab(targetTab);
    setSelectedOpportunityId(focusedEntityId);
  }, [focusedEntityId, matches, matchResponses, appliedOpportunityMap]);

  const companyUrl = (opportunity: Opportunity) => {
    const company = opportunity.company.toLowerCase();
    const known: Record<string, string> = {
      'allianz malaysia': 'https://www.allianz.com.my/',
      allianz: 'https://www.allianz.com.my/',
      petronas: 'https://www.petronas.com/',
      'sd guthrie': 'https://www.sdguthrie.com/',
      maybank: 'https://www.maybank.com/',
      airasia: 'https://www.airasia.com/',
      teleperformance: 'https://careers.teleperformance.com/',
    };
    if (isUsableExternalUrl(opportunity.applicationUrl)) return opportunity.applicationUrl;
    if (isUsableExternalUrl(opportunity.sourceUrl)) return opportunity.sourceUrl;
    const knownCompany = Object.keys(known).find((name) => company.includes(name));
    if (knownCompany) return known[knownCompany];
    return `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(`${opportunity.company} ${opportunity.title}`)}`;
  };

  const respond = (opportunity: Opportunity, answer: 'interested' | 'passed') => {
    if (appliedOpportunityMap[opportunity.id]) {
      setTab('applications');
      return;
    }
    if (answer === 'interested') window.open(companyUrl(opportunity), '_blank', 'noopener,noreferrer');
    respondToMatch(opportunity.id, answer);
    setTab(answer);
    setSelectedOpportunityId(null);
  };

  const openDetails = (opportunityId: string) => {
    setSelectedOpportunityId(opportunityId);
    setShareCvConsent(false);
    setApplicationError('');
    setDetailsOpen(true);
  };

  const closeDetails = () => {
    setDetailsOpen(false);
    setSelectedOpportunityId(null);
  };

  useEffect(() => {
    if (!detailsOpen) return;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const dialog = detailsDialogRef.current;
    const closeButton = dialog?.querySelector<HTMLButtonElement>('[data-dialog-close]');
    closeButton?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeDetails();
        return;
      }
      if (event.key !== 'Tab' || !dialog) return;

      const focusable = Array.from(dialog.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ));
      if (focusable.length === 0) {
        event.preventDefault();
        dialog.focus();
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const activeElement = document.activeElement;
      if (event.shiftKey && (activeElement === first || !dialog.contains(activeElement))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (activeElement === last || !dialog.contains(activeElement))) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      previousFocus?.focus();
    };
  }, [detailsOpen]);

  const openExternalApplication = async () => {
    if (!selectedOpportunity) return;
    const destination = selectedOpportunity.applicationUrl;
    if (!isUsableExternalUrl(destination)) {
      setApplicationError('The original application link is unavailable.');
      return;
    }
    if (selectedApplication) {
      if (!window.open(destination, '_blank', 'noopener,noreferrer')) window.location.assign(destination);
      return;
    }

    const applicationWindow = window.open('about:blank', '_blank');
    if (applicationWindow) applicationWindow.opener = null;
    setApplicationSubmitting(true);
    setApplicationError('');
    try {
      await applyToOpportunity(
        selectedOpportunity.id,
        'Opened the external application website from APU NEXT; submission completion cannot be verified.',
        false,
      );
      setDetailsOpen(false);
      setTab('applications');
      if (applicationWindow && !applicationWindow.closed) {
        applicationWindow.location.replace(destination);
      } else if (!applicationWindow) {
        window.location.assign(destination);
      }
    } catch (error) {
      if (applicationWindow && !applicationWindow.closed) applicationWindow.close();
      setApplicationError(error instanceof Error ? error.message : 'The application link could not be recorded.');
    } finally {
      setApplicationSubmitting(false);
    }
  };

  const submitInternalApplication = async () => {
    if (!selectedOpportunity) return;
    setApplicationSubmitting(true);
    setApplicationError('');
    try {
      await applyToOpportunity(selectedOpportunity.id, 'Submitted from opportunity details.', shareCvConsent);
      setDetailsOpen(false);
      setTab('applications');
      setShareCvConsent(false);
    } catch (error) {
      setApplicationError(error instanceof Error ? error.message : 'Application could not be submitted.');
    } finally {
      setApplicationSubmitting(false);
    }
  };

  const tabCounts: Record<Tab, number> = {
    'for-you': matches.filter(({ opportunity }) => !matchResponses[opportunity.id] && !appliedOpportunityMap[opportunity.id]).length,
    interested: matches.filter(({ opportunity }) => matchResponses[opportunity.id] === 'interested' && !appliedOpportunityMap[opportunity.id]).length,
    passed: matches.filter(({ opportunity }) => matchResponses[opportunity.id] === 'passed' && !appliedOpportunityMap[opportunity.id]).length,
    applications: applicationItems.length,
  };
  const tabs: { id: Tab; label: string }[] = [
    { id: 'for-you', label: 'For you' },
    { id: 'interested', label: 'Interested' },
    { id: 'passed', label: 'Passed' },
    { id: 'applications', label: 'Applications' },
  ];

  if (workspaceDataStatus !== 'ready') {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <StatePanel
          kind={workspaceDataStatus === 'error' ? 'error' : 'loading'}
          title={workspaceDataStatus === 'error' ? 'Opportunities could not load' : 'Loading opportunities'}
          description={workspaceDataStatus === 'error'
            ? workspaceDataError || 'Check your connection and try again.'
            : 'Fetching approved listings, match details, and application activity.'}
          action={workspaceDataStatus === 'error'
            ? <Button onClick={refreshWorkspaceData}>Try again</Button>
            : undefined}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-8">
      <PageHeader
        eyebrow="Student workspace"
        title={tab === 'applications' ? 'My applications' : 'Internship opportunities'}
        description={tab === 'applications'
          ? 'Review applications you started or submitted through APU NEXT.'
          : 'Explore roles relevant to your profile, review why they match, and keep application activity together.'}
        actions={
          tab === 'applications'
            ? <Button variant="outline" onClick={() => navigate('opportunities')}>Explore opportunities</Button>
            : <Button variant="outline" onClick={() => navigate('profile')}>
                <BriefcaseBusiness className="h-4 w-4" /> Update profile
              </Button>
        }
      />

      <Card className="flex flex-wrap items-center justify-between gap-4 border-blue-100 bg-gradient-to-r from-blue-50 to-white p-4 sm:p-5">
        <div>
          <p className="text-sm font-bold text-slate-900">
            {matches.length} strong match{matches.length === 1 ? '' : 'es'} for your profile
          </p>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Match scores are explainable relevance signals, not predictions of hiring outcomes.
          </p>
        </div>
        <Badge variant="brand">Based on your saved profile</Badge>
      </Card>

      <div className="overflow-x-auto border-b border-slate-200" role="group" aria-label="Opportunity filters">
        <div className="flex min-w-max gap-1">
          {tabs.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              aria-pressed={tab === id}
              onClick={() => {
                setTab(id);
                setSelectedOpportunityId(null);
              }}
              className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition-colors ${
                tab === id
                  ? 'border-blue-600 text-blue-700'
                  : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'
              }`}
            >
              {label}
              <span className={`rounded-full px-2 py-0.5 text-xs ${tab === id ? 'bg-blue-100 text-blue-800' : 'bg-slate-100 text-slate-600'}`}>
                {tabCounts[id]}
              </span>
            </button>
          ))}
        </div>
      </div>

      <section aria-label={`${tabs.find(({ id }) => id === tab)?.label} opportunities`} className="space-y-4">
        <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.5fr)_minmax(150px,0.8fr)_minmax(160px,0.8fr)_minmax(170px,0.9fr)]">
          <TextField
            type="search"
            aria-label="Search opportunities"
            placeholder="Search role, company, location, or skill"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <select
            aria-label="Filter by location"
            value={locationFilter}
            onChange={(event) => setLocationFilter(event.target.value)}
            className="ui-field__control"
          >
            <option value="">All locations</option>
            {locations.map((location) => <option key={location} value={location}>{location}</option>)}
          </select>
          <select
            aria-label="Filter by role type"
            value={roleFilter}
            onChange={(event) => setRoleFilter(event.target.value)}
            className="ui-field__control"
          >
            <option value="">All role types</option>
            {roleTypes.map((roleType) => <option key={roleType} value={roleType}>{roleType}</option>)}
          </select>
          <label className="relative">
            <ArrowDownUp className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <select
              aria-label="Sort opportunities"
              value={sortOrder}
              onChange={(event) => setSortOrder(event.target.value as SortOrder)}
              className="ui-field__control pl-9"
            >
              <option value="match">Sort: Best match</option>
              <option value="deadline">Sort: Deadline</option>
              <option value="company">Sort: Company</option>
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-slate-600" aria-live="polite">
            Showing <span className="font-semibold text-slate-900">{visible.length}</span> of {baseItems.length}
          </p>
          {(query || locationFilter || roleFilter) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setQuery('');
                setLocationFilter('');
                setRoleFilter('');
              }}
            >
              <X className="h-4 w-4" /> Clear filters
            </Button>
          )}
        </div>

        {visible.length === 0 ? (
          <Card className="px-6 py-12 text-center">
            <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
              {query || locationFilter || roleFilter ? <Search className="h-5 w-5" /> : <BriefcaseBusiness className="h-5 w-5" />}
            </div>
            <h2 className="mt-4 text-lg font-bold text-slate-900">
              {query || locationFilter || roleFilter
                ? 'No opportunities match these filters'
                : tab === 'for-you'
                  ? 'No strong matches right now'
                  : tab === 'applications'
                    ? 'No applications tracked yet'
                    : `No ${tab} opportunities`}
            </h2>
            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-500">
              {query || locationFilter || roleFilter
                ? 'Try another search or clear some filters.'
                : tab === 'for-you'
                  ? 'Complete your profile with skills, programme, location, and placement dates to improve match relevance.'
                  : tab === 'applications'
                    ? 'Applications you submit or start from an opportunity will be listed here.'
                    : 'Your choices will appear here when you mark a match as interested or passed.'}
            </p>
            {query || locationFilter || roleFilter ? (
              <Button
                variant="outline"
                className="mt-4"
                onClick={() => {
                  setQuery('');
                  setLocationFilter('');
                  setRoleFilter('');
                }}
              >
                Clear filters
              </Button>
            ) : tab === 'for-you' ? (
              <Button className="mt-4" onClick={() => navigate('profile')}>Update profile</Button>
            ) : tab === 'applications' ? (
              <Button className="mt-4" onClick={() => setTab('for-you')}>Explore matches</Button>
            ) : null}
          </Card>
        ) : (
          <div className="grid gap-4 xl:grid-cols-2">
            {visible.map(({ opportunity, result }) => {
              const application = appliedOpportunityMap[opportunity.id];
              const isExternalApplication = opportunity.applicationMode === 'external';
              return (
                <Card key={opportunity.id} className="flex flex-col gap-4 p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-500">{opportunity.company}</p>
                      <h2 className="mt-1 text-lg font-bold leading-snug text-slate-900">{opportunity.title}<DemoTag show={opportunity.isDemoListing} /></h2>
                    </div>
                    <Badge variant={application ? 'success' : 'brand'} className="shrink-0">
                      {application ? application.status : `${result?.score ?? 0}% match`}
                    </Badge>
                  </div>

                  <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" aria-hidden="true" />{opportunity.location}</span>
                    <span className="inline-flex items-center gap-1"><BriefcaseBusiness className="h-3.5 w-3.5" aria-hidden="true" />{opportunity.roleType}</span>
                    <span className="inline-flex items-center gap-1"><CalendarDays className="h-3.5 w-3.5" aria-hidden="true" />{opportunity.deadline ? `Deadline ${formatDate(opportunity.deadline)}` : 'Deadline not listed'}</span>
                  </div>

                  <p className="line-clamp-3 text-sm leading-relaxed text-slate-600">{opportunity.summary}</p>

                  {result && (
                    <div className="rounded-xl bg-slate-50 p-3.5">
                      <p className="text-xs font-bold text-slate-800">Why it may fit</p>
                      <p className="mt-1 text-xs leading-relaxed text-slate-600">{result.reasons[0]}</p>
                    </div>
                  )}

                  {application ? (
                    <div className="rounded-xl border border-emerald-100 bg-emerald-50 p-3.5">
                      <p className="text-sm font-semibold text-emerald-900">
                        {isExternalApplication ? 'External application started' : application.status}
                      </p>
                      <p className="mt-1 text-xs leading-relaxed text-emerald-800">
                        {isExternalApplication
                          ? 'APU NEXT recorded that you opened the employer’s website; it cannot confirm form completion or submission.'
                          : application.note || 'Your application activity is recorded.'}
                      </p>
                      <p className="mt-2 text-xs text-emerald-700">Recorded {application.appliedAt}</p>
                    </div>
                  ) : opportunity.skills.length > 0 ? (
                    <div className="flex flex-wrap gap-2">
                      {opportunity.skills.slice(0, 5).map((skill) => <Badge key={skill} variant="neutral">{skill}</Badge>)}
                      {opportunity.skills.length > 5 && <Badge variant="neutral">+{opportunity.skills.length - 5} more</Badge>}
                    </div>
                  ) : null}

                  <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
                    <Button variant="outline" size="sm" onClick={() => openDetails(opportunity.id)}>
                      View details <ArrowRight className="h-4 w-4" />
                    </Button>
                    {application ? (
                      isUsableExternalUrl(opportunity.applicationUrl) && (
                        <Button variant="ghost" size="sm" onClick={() => openDetails(opportunity.id)}>
                          Open application options <ExternalLink className="h-4 w-4" />
                        </Button>
                      )
                    ) : (
                      <>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="text-slate-600"
                          onClick={() => respond(opportunity, 'passed')}
                          aria-label={`Pass on ${opportunity.title}`}
                        >
                          <X className="h-4 w-4" /> Pass
                        </Button>
                        <Button
                          variant="soft"
                          size="sm"
                          onClick={() => respond(opportunity, 'interested')}
                          aria-label={`Mark ${opportunity.title} as interesting`}
                        >
                          <Heart className="h-4 w-4" /> Interested
                        </Button>
                      </>
                    )}
                    {tab === 'passed' && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          respondToMatch(opportunity.id, 'interested');
                          setTab('interested');
                        }}
                      >
                        <RotateCcw className="h-4 w-4" /> Undo pass
                      </Button>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {detailsOpen && selectedOpportunity && (
        <div
          className="fixed inset-0 z-[80] overflow-y-auto bg-slate-950/60 p-4"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeDetails();
          }}
        >
          <section
            ref={detailsDialogRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="opportunity-dialog-title"
            tabIndex={-1}
            className="mx-auto my-4 max-h-[calc(100vh-2rem)] max-w-3xl overflow-y-auto rounded-2xl bg-white p-4 shadow-2xl sm:my-8 sm:max-h-[calc(100vh-4rem)] sm:p-8"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-blue-700">{selectedOpportunity.company}</p>
                <h2 id="opportunity-dialog-title" className="mt-1 text-2xl font-extrabold text-slate-900">{selectedOpportunity.title}<DemoTag show={selectedOpportunity.isDemoListing} /></h2>
                <p className="mt-2 text-sm text-slate-500">
                  {selectedOpportunity.location} · {selectedOpportunity.duration} · {selectedOpportunity.internshipStartDate || 'Dates TBD'} to {selectedOpportunity.internshipEndDate || 'TBD'}
                </p>
              </div>
              <Button data-dialog-close variant="ghost" size="icon" onClick={closeDetails} aria-label="Close opportunity details"><X /></Button>
            </div>

            <p className="mt-6 text-sm leading-7 text-slate-700">{selectedOpportunity.summary}</p>
            <div className="mt-6 grid gap-5 sm:grid-cols-2">
              <div>
                <h3 className="font-bold text-slate-900">Responsibilities</h3>
                {selectedOpportunity.responsibilities.length ? (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">
                    {selectedOpportunity.responsibilities.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                ) : <p className="mt-2 text-sm text-slate-500">No responsibilities listed.</p>}
              </div>
              <div>
                <h3 className="font-bold text-slate-900">Requirements</h3>
                {selectedOpportunity.requirements.length ? (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">
                    {selectedOpportunity.requirements.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                ) : <p className="mt-2 text-sm text-slate-500">No requirements listed.</p>}
              </div>
            </div>

            {selectedMatch && (
              <div className="mt-6 rounded-xl bg-slate-50 p-4">
                <div className="flex items-center justify-between gap-3">
                  <h3 className="font-bold text-slate-900">Match explanation</h3>
                  <Badge variant="brand">{selectedMatch.score}% fit</Badge>
                </div>
                <ul className="mt-3 space-y-2 text-sm text-slate-600">
                  {selectedMatch.reasons.map((reason) => (
                    <li key={reason} className="flex gap-2">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />{reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {selectedOpportunity.applicationMode === 'external' ? (
              <p className="mt-6 rounded-lg border border-blue-100 bg-blue-50 p-3 text-sm text-blue-900">
                Starting an external application records that the employer’s website was opened. APU NEXT cannot verify whether you completed or submitted its form.
              </p>
            ) : (
              <label className="mt-6 flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={shareCvConsent}
                  onChange={(event) => setShareCvConsent(event.target.checked)}
                  className="mt-0.5"
                />
                <span><strong>Optional: share my CV with this employer.</strong> You can apply without sharing it.</span>
              </label>
            )}

            {applicationError && <p role="alert" className="mt-3 text-sm text-red-700">{applicationError}</p>}

            <div className="mt-7 flex flex-wrap justify-end gap-3">
              {selectedOpportunity.applicationMode === 'external' ? (
                isUsableExternalUrl(selectedOpportunity.applicationUrl) ? (
                  <Button
                    disabled={applicationSubmitting}
                    loading={applicationSubmitting}
                    onClick={() => void openExternalApplication()}
                  >
                    <ExternalLink className="h-4 w-4" />
                    {selectedApplication ? 'Open website again' : 'Continue to employer website'}
                  </Button>
                ) : (
                  <p className="self-center text-sm text-slate-600">The original application link is unavailable.</p>
                )
              ) : (
                <>
                  <Button variant="outline" onClick={() => window.open(companyUrl(selectedOpportunity), '_blank', 'noopener,noreferrer')}>
                    Open company site <ExternalLink className="h-4 w-4" />
                  </Button>
                  <Button
                    disabled={applicationSubmitting || Boolean(selectedApplication)}
                    loading={applicationSubmitting}
                    onClick={() => void submitInternalApplication()}
                  >
                    {selectedApplication ? 'Already applied' : 'Submit application'}
                  </Button>
                </>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
