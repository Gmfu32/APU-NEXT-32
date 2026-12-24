import React, { useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import { Archive, Check, CircleCheck, ExternalLink, LoaderCircle, RefreshCw, Search, XCircle } from 'lucide-react';
import { DiscoveryPanel, DiscoverySelect, DiscoveryTab } from '../../components/admin/DiscoveryPanel';
import { DiscoveryResultCard } from '../../components/admin/DiscoveryResultCard';
import { DISCOVERY_LOCATIONS, DISCOVERY_PROGRAMS, DiscoveryLocation, DiscoveryProgram } from '../../constants/opportunitiesDiscovery';
import { apiRequest } from '../../services/apiClient';
import { Opportunity, ProgrammeCatalogEntry } from '../../types';

type CareerjetJob = {
  title: string;
  company: string;
  date: string;
  description: string;
  locations: string;
  salary: string;
  site?: string;
  url: string;
};

type SearchResults = {
  hits: number;
  totalHits: number;
  message: string;
  pages: number;
  page: number;
  hasMore: boolean;
  queries: string[];
  jobs: CareerjetJob[];
  locations: string[];
};

type CareerjetIpStatus = {
  publicIp: string | null;
  matchesConfigured: boolean;
  message: string | null;
};

type ManagedOpportunity = {
  opportunity: Opportunity & {
    careerjetOriginalUrl?: string;
    careerjetDate?: string;
    availabilityStatus?: string;
    availabilityCheckMessage?: string;
  };
  status: string;
  importedAt: string | null;
  lastCheckedAt: string | null;
};

type ManagedResponse = {
  stats: { imported: number; pending: number; published: number };
  opportunities: ManagedOpportunity[];
};

type WebSearchResult = {
  company: string | null;
  title: string | null;
  description: string | null;
  location: string | null;
  requiredSkills: string[];
  academicDiscipline: string | null;
  duration: string | null;
  applicationDeadline: string | null;
  eligibility: string | null;
  applicationUrl: string | null;
  isInternshipPosting: boolean;
  confidence: number;
  pageType: string;
  isInternship: boolean;
  isExpired: boolean;
  programMatch: boolean;
  programMatchReason: string;
  locationMatch: boolean;
  locationMatchReason: string;
  internshipReason: string;
  relevanceScore: number;
  reason: string;
  postedDate: string | null;
  postedDateIso: string | null;
  daysOld: number | null;
  freshnessBadge: 'Fresh' | 'Older' | null;
  applicationUrlIsGeneralCareersPage: boolean;
  show: boolean;
  filteredReasons: Array<{ code: string; label: string }>;
  warnings: string[];
  resultIndex: number;
  sourceUrl: string;
  sourceDomain: string;
  possibleDuplicate: boolean;
  potentialLead: boolean;
  dateUnknownReview?: boolean;
  dateUnknownReviewReason?: string;
  provider?: string;
  linkUnverified: boolean;
  urlCheckStatus?: 'verified' | 'unverified' | 'invalid';
  originalSearchTitle?: string | null;
  originalSearchSnippet?: string | null;
  mayNotBeInternship: boolean;
  alreadyImported: boolean;
};

type FilteredWebSearchResult = {
  url: string | null;
  title: string | null;
  company: string | null;
  location: string | null;
  pageType: string | null;
  relevanceScore: number | null;
  confidence: number | null;
  sourceDomain: string | null;
  reasonCode: string;
  reason: string;
  reasons: Array<{ code: string; label: string }>;
  resultIndex: number | null;
  dateUnknown: boolean;
  originalSearchTitle?: string | null;
  originalSearchSnippet?: string | null;
  prefilter?: boolean;
  duplicateCount?: number;
};

type WebSearchRun = {
  runId: string;
  queries: string[];
  totalSearchResults: number;
  validCount: number;
  searchesUsed?: number;
  searchLimit?: number;
  provider?: string;
  estimatedCost?: number | null;
  uniqueUrlCount?: number;
  reviewLeadCount?: number;
  dateUnknownReviewCount?: number;
  processedResultCount?: number;
  resultProcessingLimit?: number;
  resultLimitCount?: number;
  contentFetchesUsed?: number;
  contentFetchLimit?: number;
  contentFetchLimitReached?: boolean;
  plannedQueries?: string[];
  fallbackQuery?: string | null;
  fallbackReason?: string | null;
  shownCount?: number;
  filteredCount?: number;
  preFilterRemovedCount?: number;
  preFilterCounts?: Record<string, number>;
  filteredOut: FilteredWebSearchResult[];
  results: WebSearchResult[];
  dateWindow?: { startDate: string; endDate: string; freshDays: number; maxAgeDays: number };
  fallbackUsed?: boolean;
  limitReached?: boolean;
  errors: string[];
  startedAt: string;
  completedAt: string | null;
};

type WebSearchProgressEvent = { stage: string; at: string };
type WebSearchRunStatus = WebSearchRun & {
  status: 'queued' | 'running' | 'complete' | 'failed';
  stage: string;
  progressEvents: WebSearchProgressEvent[];
};

type WebSearchLatestRun = {
  runId: string;
  startedAt: string;
  completedAt: string | null;
  resultsFound: number;
  errorCount: number;
  errors: string[];
  provider?: string;
  activeProvider?: string;
  estimatedCost?: number | null;
};

type WebSearchManagedItem = {
  opportunity: Opportunity & {
    webSearchSourceUrl?: string;
    webSearchSourceDomain?: string;
    webSearchProvider?: string;
    duration?: string;
    requirements?: string[];
    possibleDuplicate?: boolean;
    linkUnverified?: boolean;
    mayNotBeInternship?: boolean;
  };
  status: string;
};

type WebSearchManagedResponse = { opportunities: WebSearchManagedItem[] };
type WebSearchLatestResponse = { run: WebSearchLatestRun | null; activeProvider?: string };
type DiscoveryStage = 'planning' | 'searching' | 'reading' | 'checking';

const PROGRAM_OPTIONS = DISCOVERY_PROGRAMS.map(({ label }) => ({ label, value: label }));
const LOCATION_OPTIONS = DISCOVERY_LOCATIONS.map((label) => ({ label, value: label }));
const CAREERJET_STATUS_OPTIONS = [
  { label: 'All statuses', value: 'all' },
  { label: 'Pending Review', value: 'Pending Review' },
  { label: 'Published', value: 'Approved' },
  { label: 'Rejected', value: 'Rejected' },
  { label: 'Archived', value: 'Archived' },
];
const STAGE_LABELS: Record<DiscoveryStage, string> = {
  planning: 'Planning searches',
  searching: 'Searching',
  reading: 'Reading pages',
  checking: 'Checking links',
};

const cleanText = (value: string) => value.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
const safeUrl = (value: string) => /^https?:\/\//i.test(value);
const parseDiscoveryDate = (value: string) => new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`);
const sourceDomain = (value: string) => {
  try { return new URL(value).hostname.replace(/^www\./, ''); } catch { return ''; }
};
const formatDate = (value: string | null | undefined) => {
  if (!value) return 'Not available';
  const date = parseDiscoveryDate(value);
  return Number.isNaN(date.getTime()) ? 'Not available' : new Intl.DateTimeFormat('en-SG', {
    timeZone: 'Asia/Singapore', dateStyle: 'medium', timeStyle: 'short',
  }).format(date);
};
const isConfigurationError = (value: string) => /EXA_API_KEY|GEMINI_API_KEY|GEMINI_MODEL|backend\/\.env/i.test(value);
function ResultSkeletons() {
  return <div role="status" aria-label="Loading search results" className="space-y-3">
    {Array.from({ length: 3 }, (_, index) => <div key={index} className="animate-pulse rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex gap-3"><div className="h-11 w-11 rounded-xl bg-slate-100" /><div className="flex-1 space-y-2"><div className="h-4 w-2/3 rounded bg-slate-100" /><div className="h-3 w-1/3 rounded bg-slate-100" /></div></div>
      <div className="mt-4 h-3 w-full rounded bg-slate-100" /><div className="mt-2 h-3 w-4/5 rounded bg-slate-100" />
      <div className="mt-4 flex gap-2"><div className="h-6 w-20 rounded-full bg-slate-100" /><div className="h-6 w-24 rounded-full bg-slate-100" /></div>
    </div>)}
  </div>;
}

export const OpportunitiesDiscoveryPage: React.FC = () => {
  const [tab, setTab] = useState<DiscoveryTab>('discover');
  const [programmes, setProgrammes] = useState<ProgrammeCatalogEntry[]>([]);
  const [loadingProgrammes, setLoadingProgrammes] = useState(true);
  const [program, setProgram] = useState<DiscoveryProgram>('Software Engineering');
  const [location, setLocation] = useState<DiscoveryLocation>('Kuala Lumpur');
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);

  const [careerjetResults, setCareerjetResults] = useState<SearchResults | null>(null);
  const [careerjetManaged, setCareerjetManaged] = useState<ManagedResponse>({ stats: { imported: 0, pending: 0, published: 0 }, opportunities: [] });
  const [careerjetStatus, setCareerjetStatus] = useState('Pending Review');
  const [careerjetLoading, setCareerjetLoading] = useState(true);
  const [careerjetSearching, setCareerjetSearching] = useState(false);
  const [combinedSearching, setCombinedSearching] = useState(false);
  const [careerjetLastRunAt, setCareerjetLastRunAt] = useState<string | null>(null);
  const [careerjetImporting, setCareerjetImporting] = useState('');
  const [careerjetWorkingId, setCareerjetWorkingId] = useState('');
  const [careerjetError, setCareerjetError] = useState('');
  const [careerjetManageError, setCareerjetManageError] = useState('');
  const [careerjetNotice, setCareerjetNotice] = useState('');
  const [careerjetIpStatus, setCareerjetIpStatus] = useState<CareerjetIpStatus | null>(null);
  const [careerjetIpStatusError, setCareerjetIpStatusError] = useState('');
  const [rejectionReasons, setRejectionReasons] = useState<Record<string, string>>({});

  const [webResults, setWebResults] = useState<WebSearchRun | null>(null);
  const [webManaged, setWebManaged] = useState<WebSearchManagedItem[]>([]);
  const [webLatestRun, setWebLatestRun] = useState<WebSearchLatestRun | null>(null);
  const [webLoadingLatest, setWebLoadingLatest] = useState(true);
  const [webProgress, setWebProgress] = useState<WebSearchRunStatus | null>(null);
  const [webLoading, setWebLoading] = useState(false);
  const [webLoadingManaged, setWebLoadingManaged] = useState(true);
  const [webImportingIndex, setWebImportingIndex] = useState<number | null>(null);
  const [webWorkingId, setWebWorkingId] = useState('');
  const [webError, setWebError] = useState('');
  const [configurationError, setConfigurationError] = useState('');
  const [webNotice, setWebNotice] = useState('');

  const programmeId = DISCOVERY_PROGRAMS.find((item) => item.label === program)?.careerjetProgrammeId || '';
  const programme = programmes.find((item) => item.id === programmeId);
  const skillOptions = programme?.skills || [];
  const careerjetExistingUrls = useMemo(() => new Set(
    careerjetManaged.opportunities
      .map((row) => row.opportunity.careerjetOriginalUrl)
      .filter((value): value is string => typeof value === 'string')
      .map((value) => value.toLowerCase().replace(/\/$/, '')),
  ), [careerjetManaged.opportunities]);
  const careerjetVisibleManaged = careerjetManaged.opportunities.filter((row) => {
    if (tab === 'published') return careerjetStatus === 'all' ? row.status === 'Approved' || row.status === 'Archived' : row.status === careerjetStatus;
    return careerjetStatus === 'all' || row.status === careerjetStatus;
  });
  const webStats = useMemo(() => ({
    imported: webManaged.length,
    pending: webManaged.filter((item) => item.status === 'Pending Review').length,
    published: webManaged.filter((item) => item.status === 'Approved').length,
  }), [webManaged]);
  const webVisibleManaged = webManaged.filter((item) => tab === 'review'
    ? item.status === 'Pending Review'
    : item.status === 'Approved');

  const loadProgrammes = async () => {
    try {
      const { data } = await apiRequest<ProgrammeCatalogEntry[]>('/programmes');
      setProgrammes(data);
    } catch (reason) {
      setCareerjetManageError(reason instanceof Error ? reason.message : 'Programme catalogue could not be loaded.');
    } finally {
      setLoadingProgrammes(false);
    }
  };

  const loadCareerjetManaged = async () => {
    setCareerjetLoading(true);
    setCareerjetManageError('');
    try {
      const { data } = await apiRequest<ManagedResponse>('/admin/careerjet/opportunities');
      setCareerjetManaged(data);
    } catch (reason) {
      setCareerjetManageError(reason instanceof Error ? reason.message : 'CareerJet opportunities could not be loaded.');
    } finally {
      setCareerjetLoading(false);
    }
  };

  const loadCareerjetIpStatus = async () => {
    try {
      const { data } = await apiRequest<CareerjetIpStatus>('/admin/careerjet/ip-status');
      setCareerjetIpStatus(data);
      setCareerjetIpStatusError('');
    } catch (reason) {
      setCareerjetIpStatusError(reason instanceof Error ? reason.message : 'Current public IP status could not be checked.');
    }
  };

  const loadWebManaged = async () => {
    setWebLoadingManaged(true);
    try {
      const { data } = await apiRequest<WebSearchManagedResponse>('/admin/web-search/opportunities');
      setWebManaged(data.opportunities);
    } catch (reason) {
      setWebError(reason instanceof Error ? reason.message : 'Imported Web Search opportunities could not be loaded.');
    } finally {
      setWebLoadingManaged(false);
    }
  };

  const loadLatestWebRun = async () => {
    setWebLoadingLatest(true);
    try {
      const { data } = await apiRequest<WebSearchLatestResponse>('/admin/web-search/runs/latest');
      setWebLatestRun(data.run);
      if (data.run?.errors.some(isConfigurationError)) setConfigurationError(data.run.errors.join(' '));
    } catch (reason) {
      setWebError(reason instanceof Error ? reason.message : 'Web Search run status could not be loaded.');
    } finally {
      setWebLoadingLatest(false);
    }
  };

  useEffect(() => {
    void loadProgrammes();
    void loadCareerjetManaged();
    void loadCareerjetIpStatus();
    void loadWebManaged();
    void loadLatestWebRun();
  }, []);

  const changeProgram = (value: string) => {
    if (!DISCOVERY_PROGRAMS.some((item) => item.label === value)) return;
    setProgram(value as DiscoveryProgram);
    setSelectedSkills([]);
    setCareerjetResults(null);
    setWebResults(null);
  };

  const toggleSkill = (skill: string) => {
    setSelectedSkills((current) => current.includes(skill)
      ? current.filter((value) => value !== skill)
      : [...current, skill]);
  };

  const discoverCareerjet = async (event?: React.FormEvent, nextPage = 1) => {
    event?.preventDefault();
    setCareerjetNotice('');
    setCareerjetError('');
    if (!programme) { setCareerjetError('The selected programme is not available in the APU catalogue.'); return; }
    setCareerjetSearching(true);
    try {
      await loadCareerjetIpStatus();
      const { data } = await apiRequest<SearchResults>('/admin/careerjet/discover', {
        method: 'POST',
        body: JSON.stringify({ programme_id: programme.id, location, skills: selectedSkills, page: nextPage }),
      });
      setCareerjetResults(data);
      setCareerjetLastRunAt(new Date().toISOString());
    } catch (reason) {
      setCareerjetError(reason instanceof Error ? reason.message : 'CareerJet search failed.');
    } finally {
      setCareerjetSearching(false);
    }
  };

  const searchBothSources = async () => {
    setCombinedSearching(true);
    setCareerjetResults(null);
    setWebResults(null);
    try {
      await Promise.all([discoverCareerjet(), runWebSearch()]);
    } finally {
      setCombinedSearching(false);
    }
  };

  const importCareerjetJob = async (job: CareerjetJob) => {
    if (!programme) { setCareerjetError('Select a programme before importing a listing.'); return; }
    setCareerjetImporting(job.url);
    setCareerjetNotice('');
    setCareerjetError('');
    try {
      const { data } = await apiRequest<{ duplicate: boolean; opportunity: Opportunity; status: string }>('/admin/careerjet/import', {
        method: 'POST',
        body: JSON.stringify({ programme_id: programme.id, job }),
      });
      setCareerjetNotice(data.duplicate
        ? `Duplicate: “${data.opportunity.title}” is already in APU NEXT (${data.status}).`
        : `“${data.opportunity.title}” was imported for Career Centre review.`);
      await loadCareerjetManaged();
    } catch (reason) {
      setCareerjetError(reason instanceof Error ? reason.message : 'The listing could not be imported.');
    } finally {
      setCareerjetImporting('');
    }
  };

  const decideCareerjet = async (row: ManagedOpportunity, action: 'approve' | 'reject' | 'archive') => {
    setCareerjetWorkingId(row.opportunity.id);
    setCareerjetManageError('');
    setCareerjetNotice('');
    try {
      await apiRequest(`/admin/careerjet/opportunities/${encodeURIComponent(row.opportunity.id)}/decision`, {
        method: 'PUT',
        body: JSON.stringify({ action, reason: rejectionReasons[row.opportunity.id] || '' }),
      });
      setCareerjetNotice(action === 'approve'
        ? 'Opportunity approved and published to student matches.'
        : action === 'reject'
          ? 'Opportunity rejected and retained for review history.'
          : 'Opportunity archived; its history is retained.');
      setRejectionReasons((current) => ({ ...current, [row.opportunity.id]: '' }));
      await loadCareerjetManaged();
      if (action === 'approve') {
        setTab('published');
        setCareerjetStatus('Approved');
      }
    } catch (reason) {
      setCareerjetManageError(reason instanceof Error ? reason.message : `Could not ${action} this opportunity.`);
    } finally {
      setCareerjetWorkingId('');
    }
  };

  const refreshCareerjetListing = async (row: ManagedOpportunity) => {
    setCareerjetWorkingId(row.opportunity.id);
    setCareerjetManageError('');
    try {
      const { data } = await apiRequest<{ availabilityStatus: string }>(`/admin/careerjet/opportunities/${encodeURIComponent(row.opportunity.id)}/refresh`, { method: 'POST' });
      setCareerjetNotice(`Recheck complete: ${data.availabilityStatus}. A listing not found in search is not automatically considered expired.`);
      await loadCareerjetManaged();
    } catch (reason) {
      setCareerjetManageError(reason instanceof Error ? reason.message : 'Could not recheck this listing.');
    } finally {
      setCareerjetWorkingId('');
    }
  };

  const runWebSearch = async () => {
    setWebLoading(true);
    setWebError('');
    setConfigurationError('');
    setWebNotice('');
    setWebResults(null);
    setWebProgress(null);
    try {
      const { data: started } = await apiRequest<{ runId: string; startedAt: string }>('/admin/web-search/discover/start', {
        method: 'POST',
        body: JSON.stringify({ program, location, skills: selectedSkills }),
      });
      let status: WebSearchRunStatus | null = null;
      while (true) {
        const { data } = await apiRequest<WebSearchRunStatus>(`/admin/web-search/runs/${encodeURIComponent(started.runId)}`);
        status = data;
        setWebProgress(data);
        if (data.status === 'complete' || data.status === 'failed') break;
        await new Promise((resolve) => window.setTimeout(resolve, 750));
      }
      if (status.status === 'failed') {
        const message = status.errors.join(' ') || 'Web Search did not complete.';
        if (isConfigurationError(message)) setConfigurationError(message);
        else setWebError('Exa search could not complete. Please try again.');
      } else {
        setWebLatestRun({
          runId: status.runId, startedAt: status.startedAt, completedAt: status.completedAt,
          resultsFound: status.validCount, errorCount: status.errors.length, errors: status.errors,
          provider: status.provider, estimatedCost: status.estimatedCost,
        });
        setWebResults({
          runId: status.runId,
          queries: status.queries,
          searchesUsed: status.searchesUsed,
          provider: status.provider,
          estimatedCost: status.estimatedCost,
          uniqueUrlCount: status.uniqueUrlCount,
          reviewLeadCount: status.reviewLeadCount,
          dateUnknownReviewCount: status.dateUnknownReviewCount,
          processedResultCount: status.processedResultCount,
          resultProcessingLimit: status.resultProcessingLimit,
          resultLimitCount: status.resultLimitCount,
          contentFetchesUsed: status.contentFetchesUsed,
          contentFetchLimit: status.contentFetchLimit,
          contentFetchLimitReached: status.contentFetchLimitReached,
          plannedQueries: status.plannedQueries,
          fallbackQuery: status.fallbackQuery,
          fallbackReason: status.fallbackReason,
          totalSearchResults: status.totalSearchResults,
          validCount: status.validCount,
          shownCount: status.shownCount,
          filteredCount: status.filteredCount,
          preFilterRemovedCount: status.preFilterRemovedCount,
          preFilterCounts: status.preFilterCounts,
          filteredOut: status.filteredOut,
          results: status.results,
          errors: status.errors,
          dateWindow: status.dateWindow,
          fallbackUsed: status.fallbackUsed,
          limitReached: status.limitReached,
          startedAt: status.startedAt,
          completedAt: status.completedAt,
        });
        setWebNotice('Search complete. Importing a result sends it to Pending Review; it is not published until approved.');
      }
      await Promise.all([loadLatestWebRun(), loadWebManaged()]);
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : 'Web Search failed.';
      if (isConfigurationError(message)) setConfigurationError(message);
      else setWebError(message);
    } finally {
      setWebLoading(false);
    }
  };

  const importWebResult = async (index: number) => {
    if (!webResults) return;
    setWebImportingIndex(index);
    setWebError('');
    setWebNotice('');
    try {
      const { data } = await apiRequest<{ duplicate: boolean; opportunity: Opportunity; status: string }>('/admin/web-search/import', {
        method: 'POST',
        body: JSON.stringify({ run_id: webResults.runId, result_index: index }),
      });
      setWebResults((current) => current ? {
        ...current,
          results: current.results.map((result) => result.resultIndex === index ? { ...result, alreadyImported: true } : result),
      } : current);
      setWebNotice(data.duplicate
        ? `Already imported or matched an existing listing: “${data.opportunity.title}” (${data.status}).`
        : `“${data.opportunity.title}” was imported for Career Centre review.`);
      await loadWebManaged();
    } catch (reason) {
      setWebError(reason instanceof Error ? reason.message : 'The opportunity could not be imported.');
    } finally {
      setWebImportingIndex(null);
    }
  };

  const decideWebOpportunity = async (item: WebSearchManagedItem, decision: 'approve' | 'reject') => {
    setWebWorkingId(item.opportunity.id);
    setWebError('');
    setWebNotice('');
    try {
      await apiRequest(`/admin/opportunities/${encodeURIComponent(item.opportunity.id)}/decision`, {
        method: 'PUT',
        body: JSON.stringify({ decision }),
      });
      setWebNotice(decision === 'approve' ? 'Web-discovered opportunity approved and published.' : 'Web-discovered opportunity rejected.');
      await loadWebManaged();
    } catch (reason) {
      setWebError(reason instanceof Error ? reason.message : 'The review decision could not be saved.');
    } finally {
      setWebWorkingId('');
    }
  };

  const changeTab = (next: DiscoveryTab) => {
    setTab(next);
    setCareerjetStatus(next === 'published' ? 'Approved' : 'Pending Review');
    setCareerjetManageError('');
  };

  const combinedStats = {
    imported: careerjetManaged.stats.imported + webStats.imported,
    pending: careerjetManaged.stats.pending + webStats.pending,
    published: careerjetManaged.stats.published + webStats.published,
  };
  const combinedStatsLoading = careerjetLoading || webLoadingManaged;

  const renderWebConfigurationBanner = configurationError ? <div role="status" className="flex flex-col gap-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-950 sm:flex-row sm:items-center sm:justify-between">
    <span><strong>Web Search needs configuration.</strong> Set the required provider keys in <code className="rounded bg-amber-100 px-1">backend/.env</code>, then restart the API.</span>
    <span className="font-medium">{configurationError.match(/EXA_API_KEY|GEMINI_API_KEY|GEMINI_MODEL/g)?.filter((key, index, list) => list.indexOf(key) === index).join(', ')}</span>
  </div> : null;

  const lastCombinedRunAt = [careerjetLastRunAt, webLatestRun?.completedAt || webLatestRun?.startedAt]
    .filter((value): value is string => Boolean(value))
    .sort((first, second) => parseDiscoveryDate(second).getTime() - parseDiscoveryDate(first).getTime())[0] || null;
  const renderWebStatusStrip = <section aria-label="Latest Internship Discovery search" className="grid grid-cols-1 gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs sm:grid-cols-2">
    <div><p className="font-semibold text-slate-500">Last run · Singapore time</p><p className="mt-1 font-bold text-slate-800">{webLoadingLatest || combinedSearching || careerjetSearching || webLoading ? 'Loading…' : formatDate(lastCombinedRunAt)}</p></div>
    <div><p className="font-semibold text-slate-500">Results found · by source</p><p className="mt-1 font-bold text-slate-800">CareerJet {careerjetResults?.jobs.length ?? '—'} · Exa {webResults?.validCount ?? '—'}</p></div>
  </section>;

  return <div className="mx-auto max-w-5xl space-y-4 pb-8">
    <header className="rounded-2xl bg-gradient-to-br from-[#0D1526] via-[#152c60] to-blue-700 px-5 py-4 text-white shadow-sm sm:px-6 sm:py-5">
      <p className="text-[10px] font-bold uppercase tracking-[.16em] text-blue-200">Career Centre</p>
      <h1 className="mt-1 text-xl font-extrabold sm:text-2xl">Internship Discovery</h1>
      <p className="mt-1 max-w-3xl text-xs leading-5 text-blue-100 sm:text-sm">Discover internships, import selected listings for review, then publish approved roles to the student opportunity feed.</p>
    </header>

    <DiscoveryPanel
      source="internship_discovery"
      tab={tab}
      onTabChange={changeTab}
      stats={combinedStats}
      loadingStats={combinedStatsLoading}
      program={program}
      programs={PROGRAM_OPTIONS}
      onProgramChange={changeProgram}
      location={location}
      locations={LOCATION_OPTIONS}
      onLocationChange={(value) => setLocation(value as DiscoveryLocation)}
      skillOptions={skillOptions}
      selectedSkills={selectedSkills}
      onSkillToggle={toggleSkill}
      onDiscover={() => void searchBothSources()}
      discoverLabel="Search internships"
      searching={combinedSearching || careerjetSearching || webLoading}
      filtersDisabled={loadingProgrammes}
      statusBanner={renderWebConfigurationBanner}
    >
    {renderWebStatusStrip}
    <DiscoveryPanel
      source="careerjet"
      tab={tab}
      onTabChange={changeTab}
      stats={careerjetManaged.stats}
      loadingStats={careerjetLoading}
      program={program}
      programs={PROGRAM_OPTIONS}
      onProgramChange={changeProgram}
      location={location}
      locations={LOCATION_OPTIONS}
      onLocationChange={(value) => setLocation(value as DiscoveryLocation)}
      skillOptions={skillOptions}
      selectedSkills={selectedSkills}
      onSkillToggle={toggleSkill}
      onDiscover={() => void discoverCareerjet()}
      discoverLabel="Discover Internships"
      searching={careerjetSearching}
      filtersDisabled={loadingProgrammes}
      hideControls
    >
      {careerjetIpStatus?.message && <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{careerjetIpStatus.message}</p>}
      {careerjetIpStatusError && <p role="status" className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">{careerjetIpStatusError}</p>}
      {careerjetNotice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{careerjetNotice}</p>}
      {(careerjetError || careerjetManageError) && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{careerjetError || careerjetManageError}</p>}

      {tab === 'discover' ? <section className="space-y-3">
        {careerjetSearching && <ResultSkeletons />}
        {!careerjetSearching && careerjetResults && <>
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div><h2 className="font-bold text-slate-900">CareerJet</h2><p className="text-sm text-slate-500">{careerjetResults.jobs.length} listings found</p></div>
            <button type="button" onClick={() => void discoverCareerjet(undefined, careerjetResults.page)} disabled={careerjetSearching} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"><RefreshCw size={14} />Refresh search</button>
          </div>
          {careerjetResults.jobs.length ? <div className="space-y-3">
            {careerjetResults.jobs.map((job, index) => {
              const normalizedUrl = (job.url || '').toLowerCase().replace(/\/$/, '');
              const alreadyImported = careerjetExistingUrls.has(normalizedUrl);
              return <DiscoveryResultCard
                key={`${job.url}-${index}`}
                title={job.title || 'Title not provided'}
                company={job.company || ''}
                location={job.locations || location}
                skills={selectedSkills}
                source="CareerJet"
                sourceDomain={job.site || sourceDomain(job.url)}
                originalUrl={job.url}
                description={cleanText(job.description) || 'Description not provided by CareerJet.'}
                alreadyImported={alreadyImported}
                importing={careerjetImporting === job.url}
                onImport={() => void importCareerjetJob(job)}
                details={[
                  { label: 'CareerJet date', value: job.date },
                  { label: 'Salary', value: job.salary },
                  { label: 'Search skills', value: selectedSkills.join(', ') },
                  { label: 'Description', value: cleanText(job.description) },
                ]}
              />;
            })}
          </div> : <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
            <Search className="mx-auto text-slate-300" size={24} />
            <p className="mt-2 text-sm font-bold text-slate-700">No CareerJet listings found</p>
            <p className="mt-1 text-xs text-slate-500">Try another program or location.</p>
          </div>}
          {careerjetResults.hasMore && <div className="flex justify-center"><button type="button" onClick={() => void discoverCareerjet(undefined, careerjetResults.page + 1)} disabled={careerjetSearching} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-bold text-slate-700 disabled:opacity-50">Load more</button></div>}
        </>}
        {!careerjetResults && !careerjetSearching && <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">Choose filters, then discover internship listings from CareerJet.</div>}
      </section> : <>
        <section className="flex flex-wrap items-end justify-between gap-3">
          <div><h2 className="text-lg font-bold text-slate-900">{tab === 'review' ? 'Review imported opportunities' : 'Published CareerJet opportunities'}</h2><p className="text-sm text-slate-500">Review details and keep the original listing available to students.</p></div>
          <label className="space-y-1 text-xs font-semibold text-slate-600">Status
            <DiscoverySelect label="CareerJet status" value={careerjetStatus} options={CAREERJET_STATUS_OPTIONS} onChange={setCareerjetStatus} className="min-w-44" />
          </label>
        </section>
        {careerjetLoading ? <div className="flex justify-center p-8"><LoaderCircle className="animate-spin text-blue-600" /></div> : careerjetVisibleManaged.length ? <div className="space-y-3">
          {careerjetVisibleManaged.map((row) => <article key={row.opportunity.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2"><h3 className="text-base font-bold text-slate-900">{row.opportunity.title}<DemoTag show={row.opportunity.isDemoListing} /></h3><span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${row.status === 'Approved' ? 'bg-emerald-50 text-emerald-700' : row.status === 'Pending Review' ? 'bg-amber-50 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>{row.status === 'Approved' ? 'Published' : row.status}</span></div>
                <p className="mt-1 text-sm font-semibold text-slate-700">{row.opportunity.company || 'Company not provided'} · {row.opportunity.location || 'Location not provided'}</p>
                <p className="mt-1 text-xs text-slate-500">CareerJet · Imported {formatDate(row.importedAt)}{row.lastCheckedAt ? ` · Last checked ${formatDate(row.lastCheckedAt)}` : ''}</p>
                {row.opportunity.availabilityStatus && <p className="mt-1 text-xs text-amber-800">{row.opportunity.availabilityStatus}{row.opportunity.availabilityCheckMessage ? ` — ${row.opportunity.availabilityCheckMessage}` : ''}</p>}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void refreshCareerjetListing(row)} disabled={careerjetWorkingId === row.opportunity.id} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 disabled:opacity-50"><RefreshCw size={14} />Recheck</button>
                {row.status === 'Pending Review' && <>
                  <button type="button" onClick={() => void decideCareerjet(row, 'approve')} disabled={careerjetWorkingId === row.opportunity.id} className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white disabled:opacity-50"><Check size={14} />Approve and Publish</button>
                  <button type="button" onClick={() => void decideCareerjet(row, 'reject')} disabled={careerjetWorkingId === row.opportunity.id} className="rounded-lg border border-red-200 px-3 py-2 text-xs font-bold text-red-700 disabled:opacity-50">Reject</button>
                </>}
                {row.status !== 'Archived' && <button type="button" onClick={() => void decideCareerjet(row, 'archive')} disabled={careerjetWorkingId === row.opportunity.id} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 disabled:opacity-50"><Archive size={14} />Archive</button>}
              </div>
            </div>
            {row.status === 'Pending Review' && <label className="mt-3 block text-xs font-semibold text-slate-600">Optional rejection reason<input value={rejectionReasons[row.opportunity.id] || ''} onChange={(event) => setRejectionReasons((current) => ({ ...current, [row.opportunity.id]: event.target.value }))} maxLength={1000} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-normal" /></label>}
            <details className="mt-4 border-t border-slate-100 pt-3">
              <summary className="cursor-pointer text-xs font-bold text-blue-700">Details</summary>
              <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Description</p><p className="mt-1 whitespace-pre-wrap leading-5 text-slate-700">{row.opportunity.summary || 'Not provided'}</p></div>
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Original page</p>{safeUrl(String(row.opportunity.careerjetOriginalUrl || row.opportunity.applicationUrl || '')) ? <a href={String(row.opportunity.careerjetOriginalUrl || row.opportunity.applicationUrl)} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 break-all text-blue-700 hover:underline">Open CareerJet listing <ExternalLink size={12} /></a> : <p className="mt-1 text-slate-500">Not available</p>}</div>
              </div>
            </details>
          </article>)}
        </div> : <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
          <Archive className="mx-auto text-slate-300" size={24} />
          <p className="mt-2 text-sm font-bold text-slate-700">Nothing to review yet</p>
          <p className="mt-1 text-xs text-slate-500">Imported CareerJet listings will appear here for staff review.</p>
        </div>}
      </>}
    </DiscoveryPanel>
    <DiscoveryPanel
      source="web_search"
      tab={tab}
      onTabChange={changeTab}
      stats={webStats}
      loadingStats={webLoadingManaged}
      program={program}
      programs={PROGRAM_OPTIONS}
      onProgramChange={changeProgram}
      location={location}
      locations={LOCATION_OPTIONS}
      onLocationChange={(value) => setLocation(value as DiscoveryLocation)}
      skillOptions={skillOptions}
      selectedSkills={selectedSkills}
      onSkillToggle={toggleSkill}
      onDiscover={() => void runWebSearch()}
      discoverLabel="Search the web"
      searching={webLoading}
      filtersDisabled={loadingProgrammes}
      hideControls
    >
      {webNotice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{webNotice}</p>}
      {webError && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{webError}</p>}
      {tab === 'discover' ? <section className="space-y-3">
        {webLoading && <div className="space-y-3">
          <ol className="grid grid-cols-2 gap-2 rounded-xl border border-blue-100 bg-blue-50/60 p-3 sm:grid-cols-4">
            {(Object.keys(STAGE_LABELS) as DiscoveryStage[]).map((stage) => {
              const seen = webProgress?.progressEvents.some((event) => event.stage === stage) || false;
              const active = webProgress?.status === 'running' && webProgress.stage === stage;
              return <li key={stage} className={`flex items-center gap-2 rounded-lg px-2 py-2 text-[11px] font-semibold sm:text-xs ${active ? 'bg-white text-blue-800 shadow-sm' : seen ? 'text-emerald-800' : 'text-slate-400'}`}>
                {active ? <LoaderCircle size={14} className="shrink-0 animate-spin" /> : seen ? <CircleCheck size={14} className="shrink-0" /> : <span className="h-3.5 w-3.5 shrink-0 rounded-full border border-current" />}
                {STAGE_LABELS[stage]}
              </li>;
            })}
          </ol>
          <ResultSkeletons />
        </div>}
        {!webLoading && webResults && <>
          <div><h2 className="font-bold text-slate-900">Exa</h2><p className="text-sm text-slate-500">{webResults.validCount} validated · {webResults.dateUnknownReviewCount ?? 0} date unconfirmed</p></div>
          {webResults.results.some((result) => result.show) ? <div className="space-y-3">
            {webResults.results.filter((result) => result.show).map((result, index) => <DiscoveryResultCard
              key={`${result.sourceUrl}-${result.resultIndex}`}
              title={result.title ?? 'Title not stated'}
              company={result.company || ''}
              location={result.location || 'Not stated'}
              skills={result.requiredSkills}
              deadline={result.applicationDeadline}
              source={result.provider === 'exa' ? 'Exa' : result.provider ? 'Legacy search' : 'Web Search'}
              sourceDomain={result.sourceDomain}
              originalUrl={result.sourceUrl}
              description={result.description || undefined}
              linkVerified={!result.linkUnverified}
              possibleDuplicate={result.possibleDuplicate}
              mayNotBeInternship={result.mayNotBeInternship}
              pageType={result.pageType}
              postedDate={result.postedDate || 'Date not stated'}
              freshnessBadge={result.freshnessBadge}
              relevanceScore={result.relevanceScore}
              confidence={result.confidence}
              warning={result.warnings.join(' · ') || undefined}
              isExpired={result.isExpired}
              isInternship={result.isInternship}
              importDisabled={!result.isInternship || result.isExpired}
              alreadyImported={result.alreadyImported}
              importing={webImportingIndex === result.resultIndex}
              onImport={() => void importWebResult(result.resultIndex)}
              details={[
                { label: 'Academic discipline', value: result.academicDiscipline },
                { label: 'Duration', value: result.duration },
                { label: 'Eligibility', value: result.eligibility },
                { label: 'Application URL', value: result.applicationUrl },
                { label: 'Confidence', value: `${Math.round(result.confidence * 100)}%` },
              ]}
            />)}
          </div> : <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
            <Search className="mx-auto text-slate-300" size={24} />
            <p className="mt-2 text-sm font-bold text-slate-700">No validated Exa results found</p>
            <p className="mt-1 text-xs text-slate-500">Try another program or location. Every imported result is reviewed before publishing.</p>
          </div>}
          {webResults.results.some((result) => result.dateUnknownReview) && <section className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div><h3 className="text-sm font-bold text-slate-900">Date unconfirmed · staff review (up to 3)</h3><p className="mt-0.5 text-xs text-slate-600">Check the posting date before approving these listings.</p></div>
            {webResults.results.filter((result) => result.dateUnknownReview).slice(0, 3).map((result) => <article key={`date-unknown-${result.resultIndex}`} className="rounded-lg border border-slate-200 bg-white p-3">
              <h4 className="text-sm font-semibold text-slate-900">{result.title || 'Untitled listing'}</h4>
              <p className="mt-1 text-xs text-slate-600">{result.company || 'Company not identified'} · {result.location || 'Location not stated'} · {result.provider === 'exa' ? 'Exa' : result.provider ? 'Legacy search' : 'Web Search'}</p>
              <p className="mt-1 text-xs text-slate-600">Posting date not confirmed.</p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {result.sourceUrl && safeUrl(result.sourceUrl) && <a href={result.sourceUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all text-xs font-semibold text-blue-700 hover:underline">Check posting date on source <ExternalLink size={12} /></a>}
                <button
                  type="button"
                  onClick={() => void importWebResult(result.resultIndex)}
                  disabled={result.alreadyImported || webImportingIndex === result.resultIndex || !result.isInternship || result.isExpired || !result.sourceUrl || !safeUrl(result.sourceUrl)}
                  className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-bold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {result.alreadyImported ? 'Already imported' : webImportingIndex === result.resultIndex ? 'Importing…' : 'Import for Review'}
                </button>
              </div>
            </article>)}
          </section>}
        </>}
        {!webResults && !webLoading && <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">Choose filters and search for current internship postings on the web.</div>}
      </section> : <>
        <section><h2 className="text-lg font-bold text-slate-900">{tab === 'review' ? 'Web Search · Pending Review' : 'Published Web Search opportunities'}</h2><p className="text-sm text-slate-500">Externally discovered listings stay separate from employer submissions and remain unpublished until approved.</p></section>
        {webLoadingManaged ? <div className="flex justify-center p-8"><LoaderCircle className="animate-spin text-blue-600" /></div> : webVisibleManaged.length ? <div className="space-y-3">
          {webVisibleManaged.map((item) => <article key={item.opportunity.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h3 className="text-base font-bold text-slate-900">{item.opportunity.title}<DemoTag show={item.opportunity.isDemoListing} /></h3><span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${item.status === 'Approved' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>{item.status === 'Approved' ? 'Published' : item.status}</span></div>
                <p className="mt-1 text-sm font-semibold text-slate-700">{item.opportunity.company || 'Company not identified'} · {item.opportunity.location || 'Location not identified'}</p>
                <p className="mt-1 text-xs text-slate-500">{item.opportunity.webSearchProvider === 'exa' ? 'Exa' : 'Web Search'} · {item.opportunity.webSearchSourceDomain || 'Unknown domain'}</p>
              </div>
              {item.status === 'Pending Review' && <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void decideWebOpportunity(item, 'approve')} disabled={webWorkingId === item.opportunity.id} className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white disabled:opacity-50"><Check size={14} />Approve and Publish</button>
                <button type="button" onClick={() => void decideWebOpportunity(item, 'reject')} disabled={webWorkingId === item.opportunity.id} className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-3 py-2 text-xs font-bold text-red-700 disabled:opacity-50"><XCircle size={14} />Reject</button>
              </div>}
            </div>
            <details className="mt-4 border-t border-slate-100 pt-3">
              <summary className="cursor-pointer text-xs font-bold text-blue-700">Details</summary>
              <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Description</p><p className="mt-1 whitespace-pre-wrap leading-5 text-slate-700">{item.opportunity.summary || 'Not provided'}</p></div>
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Skills</p><p className="mt-1 leading-5 text-slate-700">{item.opportunity.skills.join(', ') || 'Not provided'}</p></div>
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Source URL</p>{safeUrl(String(item.opportunity.webSearchSourceUrl || '')) ? <a href={String(item.opportunity.webSearchSourceUrl)} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 break-all text-blue-700 hover:underline">Open original page <ExternalLink size={12} /></a> : <p className="mt-1 text-slate-500">Not available</p>}</div>
                <div><p className="font-bold uppercase tracking-wide text-slate-400">Deadline · duration</p><p className="mt-1 text-slate-700">{[item.opportunity.deadline, item.opportunity.duration].filter(Boolean).join(' · ') || 'Not provided'}</p></div>
              </div>
            </details>
          </article>)}
        </div> : <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
          <Archive className="mx-auto text-slate-300" size={24} />
          <p className="mt-2 text-sm font-bold text-slate-700">{tab === 'review' ? 'Nothing imported for review yet' : 'No published Web Search opportunities yet'}</p>
          <p className="mt-1 text-xs text-slate-500">{tab === 'review' ? 'Import a web result from Discover and it will appear here.' : 'Approved Web Search listings will appear here.'}</p>
        </div>}
      </>}
    </DiscoveryPanel>
    </DiscoveryPanel>
  </div>;
};
