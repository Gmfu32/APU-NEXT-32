import React, { useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import {
  ArrowUpRight, BookOpen, CalendarDays, Check, CircleHelp, ExternalLink,
  EyeOff, FileText, Filter, GraduationCap, MapPin, Plus, RefreshCw, Save, Trash2,
  Search, Sparkles, Video, X,
} from 'lucide-react';
import { API_CONFIG, apiRequest } from '../../services/apiClient';
import { useApp } from '../../context/AppContext';

const PROGRAMMES = ['Software Engineering', 'Artificial Intelligence', 'Information Technology', 'Data Science/Analytics', 'Cyber Security', 'Accounting & Finance (FinTech)'];
const LOCATIONS = ['Kuala Lumpur', 'Singapore', 'Riyadh', 'Dubai', 'Doha', 'Jakarta'];
const CATEGORY_OPTIONS = [
  { value: 'videos', label: 'Videos', icon: Video },
  { value: 'news', label: 'News & industry insights', icon: Sparkles },
  { value: 'events', label: 'Events & courses', icon: CalendarDays },
  { value: 'guides', label: 'CV & interview guides', icon: FileText },
  { value: 'skills', label: 'Skills', icon: GraduationCap },
] as const;
const FOCUS_OPTIONS = [
  { value: 'cv', label: 'CV writing' },
  { value: 'interview', label: 'Interview preparation' },
] as const;
const EVENT_TYPES = [
  { value: 'apu_in_person', label: 'In-person at APU campus' },
  { value: 'city_in_person', label: 'Off campus in a selected city' },
  { value: 'online_live', label: 'Online live course or webinar' },
  { value: 'online_self_paced', label: 'Self-paced online course' },
] as const;
type Category = typeof CATEGORY_OPTIONS[number]['value'];
type EventType = typeof EVENT_TYPES[number]['value'];
type ResourceStatus = 'Draft' | 'Pending Review' | 'Published' | 'Hidden';
type Focus = '' | 'cv' | 'interview' | 'skills';
type Resource = {
  id: string;
  isDemo?: boolean;
  title: string;
  category: Category;
  description: string;
  sourceDescription: string;
  sourceName: string;
  sourceUrl: string;
  imageUrl: string;
  imageAlt: string;
  programmes: string[];
  locations: string[];
  skills: string[];
  status: ResourceStatus;
  createdAt: string;
  updatedAt: string;
  eventType: EventType | '';
  eventCity: string;
  venueType: string;
  eventDate: string;
  eventEndDate: string;
  startTime: string;
  endTime: string;
  timezone: string;
  venueName: string;
  building: string;
  room: string;
  address: string;
  onlineUrl: string;
  organizer: string;
  registrationUrl: string;
  evergreen: boolean;
  focus: Focus;
};
type DiscoveryKind = 'events' | 'guides';
type DiscoveryCandidate = Omit<Resource, 'id' | 'status' | 'createdAt' | 'updatedAt'> & {
  track: string;
  reason: string;
  publishedAt?: string | null;
  countrySpecific?: boolean;
  apuEvent?: boolean;
};
type YouTubeCandidate = {
  videoId: string;
  title: string;
  description: string;
  summary: string;
  channelTitle: string;
  publishedAt: string | null;
  url: string;
  thumbnailUrl: string;
};
type NewsCandidate = {
  title: string;
  description: string;
  sourceDescription: string;
  sourceName: string;
  sourceUrl: string;
  imageUrl: string;
  imageAlt: string;
  publishedAt: string;
  author: string;
  snippet: string;
  provider: string;
  sourceScope: 'country' | 'global_fallback';
};

const EMPTY_RESOURCE: Omit<Resource, 'id' | 'status' | 'createdAt' | 'updatedAt'> = {
  title: '', category: 'videos', description: '', sourceDescription: '', sourceName: 'APU Career Centre', sourceUrl: '', imageUrl: '', imageAlt: '',
  programmes: [], locations: [], skills: [], eventType: '', eventCity: '', venueType: '', eventDate: '', eventEndDate: '',
  startTime: '', endTime: '', timezone: 'Asia/Kuala_Lumpur', venueName: '', building: '',
  room: '', address: '', onlineUrl: '', organizer: '', registrationUrl: '', evergreen: false, focus: '',
};

const TRACK_LABELS: Record<string, string> = {
  apu_events: 'APU', city_events: 'In the city', online_live: 'Online live', courses: 'Self-paced course',
  cv: 'CV writing', interview: 'Interview prep', skills: 'In-demand skills',
};
const DISCOVERY_COPY: Record<DiscoveryKind, { title: string; description: string; button: string; empty: string }> = {
  events: {
    title: 'Find upcoming events & courses',
    description: 'Searches APU events first, then in-person events in the chosen city, online live sessions, and self-paced courses for the programme. Past events, listing pages, and pages without a clear date are left out.',
    button: 'Search events & courses',
    empty: 'No upcoming events or courses were found. Try another topic or add one manually.',
  },
  guides: {
    title: 'Find CV, interview & skills guidance',
    description: 'Searches for CV advice, interview preparation, and the skills employers in the chosen country ask for. Country-specific guidance is listed first.',
    button: 'Search guidance',
    empty: 'No suitable guidance was found. Try another topic or add one manually.',
  },
};

function eventWhen(candidate: Pick<Resource, 'eventType' | 'eventDate' | 'eventEndDate' | 'startTime' | 'endTime'>) {
  if (candidate.eventType === 'online_self_paced') return 'Any time';
  if (!candidate.eventDate) return '';
  const range = candidate.eventEndDate && candidate.eventEndDate !== candidate.eventDate ? `${candidate.eventDate} to ${candidate.eventEndDate}` : candidate.eventDate;
  return `${range}${candidate.startTime ? ` · ${candidate.startTime}${candidate.endTime ? `–${candidate.endTime}` : ''}` : ''}`;
}

function DiscoveryPanel({ kind, onUse, onCreate }: { kind: DiscoveryKind; onUse: (candidate: DiscoveryCandidate) => void; onCreate: () => void }) {
  const { showToast } = useApp();
  const [programme, setProgramme] = useState('');
  const [location, setLocation] = useState('');
  const [topic, setTopic] = useState('');
  const [results, setResults] = useState<DiscoveryCandidate[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const copy = DISCOVERY_COPY[kind];

  useEffect(() => { setResults([]); setError(''); setNote(''); }, [kind]);

  const search = async () => {
    if (!programme || !location) return showToast('Choose a programme and location first.');
    setLoading(true);
    setError('');
    setNote('');
    setResults([]);
    try {
      const { data } = await apiRequest<{ results: DiscoveryCandidate[]; errors?: string[]; error?: string | null; filteredCount?: number }>(`/admin/learning-resources/discover/${kind}`, {
        method: 'POST',
        body: JSON.stringify({ programme, location, topic }),
      });
      setResults(data.results);
      if (data.error) setError(data.error);
      else if (!data.results.length) setNote(copy.empty);
      else setNote(`${data.results.length} suggestions to review${data.filteredCount ? ` · ${data.filteredCount} other pages were left out` : ''}.${data.errors?.length ? ' Some searches failed, so these are partial results.' : ''}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Search failed.');
    } finally {
      setLoading(false);
    }
  };

  return <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4">
    <div className="mb-3"><h3 className="font-bold text-slate-900">{copy.title}</h3><p className="mt-1 text-xs text-slate-600">{copy.description} Nothing is saved until you review a suggestion.</p></div>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1.2fr_auto]">
      <label className={labelClass}>Programme<select className={fieldClass} value={programme} onChange={(event) => setProgramme(event.target.value)}><option value="">Choose a programme</option>{PROGRAMMES.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label className={labelClass}>Location<select className={fieldClass} value={location} onChange={(event) => setLocation(event.target.value)}><option value="">Choose a location</option>{LOCATIONS.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label className={labelClass}>Topic (optional)<input className={fieldClass} maxLength={120} value={topic} onChange={(event) => setTopic(event.target.value)} placeholder={kind === 'events' ? 'Cloud, hackathon, AI' : 'Technical interviews, ATS, SQL'}/></label>
      <button type="button" onClick={() => void search()} disabled={loading} className="mt-1.5 inline-flex items-center justify-center gap-2 self-end rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-blue-700 disabled:opacity-50"><Search size={15}/>{loading ? 'Searching…' : copy.button}</button>
    </div>
    {error && <p role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
    {note && <p className="mt-3 rounded-lg border border-blue-100 bg-blue-50 p-3 text-xs text-blue-900">{note}</p>}
    {results.length > 0 && <div className="mt-4 grid gap-3 lg:grid-cols-2">{results.map((candidate) => <article key={candidate.sourceUrl} className="flex gap-3 rounded-xl border border-slate-200 bg-white p-3">
      {candidate.imageUrl ? <img src={candidate.imageUrl} alt="" className="h-24 w-36 shrink-0 rounded-lg bg-slate-100 object-cover"/> : <div className="grid h-24 w-36 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs text-slate-400">No image</div>}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap gap-1.5"><span className="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">{TRACK_LABELS[candidate.track] || candidate.track}</span>{candidate.apuEvent && candidate.track !== 'apu_events' && <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">APU</span>}{candidate.eventType === 'apu_in_person' && <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold text-amber-800">On campus · add venue type and room</span>}{candidate.countrySpecific && <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">Local</span>}</div>
        <h3 className="mt-1.5 line-clamp-2 text-sm font-bold text-slate-900">{candidate.title}</h3>
        <p className="mt-1 text-xs text-slate-500">{candidate.sourceName}{kind === 'events' && eventWhen(candidate) ? ` · ${eventWhen(candidate)}` : ''}{candidate.eventType === 'city_in_person' && (candidate.venueName || candidate.address) ? ` · ${candidate.venueName || candidate.address}` : ''}</p>
        <p className="mt-2 line-clamp-3 text-xs leading-5 text-slate-700">{candidate.description || 'Review the original source and add a summary.'}</p>
        <div className="mt-2 flex flex-wrap gap-3"><a href={candidate.sourceUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline">Open source <ExternalLink size={11}/></a><button type="button" onClick={() => onUse(candidate)} className="text-xs font-bold text-blue-700 hover:underline">Review &amp; edit</button></div>
      </div>
    </article>)}</div>}
    <div className="mt-3 flex justify-end"><button type="button" onClick={onCreate} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-bold text-slate-700 hover:border-blue-200 hover:text-blue-700"><Plus size={15}/>Create manually</button></div>
  </div>;
}

const statusStyles: Record<ResourceStatus, string> = {
  Draft: 'bg-slate-100 text-slate-700',
  'Pending Review': 'bg-amber-50 text-amber-800',
  Published: 'bg-emerald-50 text-emerald-700',
  Hidden: 'bg-rose-50 text-rose-700',
};

const fieldClass = 'mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none transition focus:border-blue-400 focus:ring-2 focus:ring-blue-100';
const labelClass = 'block text-xs font-semibold text-slate-700';

function categoryName(category: string) {
  return CATEGORY_OPTIONS.find((item) => item.value === category)?.label || category;
}

function MultiChoice({ label, choices, value, onChange }: { label: string; choices: string[]; value: string[]; onChange: (items: string[]) => void }) {
  const toggle = (choice: string) => onChange(value.includes(choice) ? value.filter((item) => item !== choice) : [...value, choice]);
  const selectAll = () => onChange(value.length === choices.length ? [] : [...choices]);
  return <fieldset>
    <div className="mb-2 flex items-center justify-between gap-2"><legend className={labelClass}>{label}</legend><button type="button" onClick={selectAll} className="text-[11px] font-bold text-blue-700 hover:underline">{value.length === choices.length ? 'Clear all' : 'Select all'}</button></div>
    <div className="flex flex-wrap gap-2">{choices.map((choice) => <label key={choice} className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${value.includes(choice) ? 'border-blue-300 bg-blue-50 text-blue-800' : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'}`}><input type="checkbox" checked={value.includes(choice)} onChange={() => toggle(choice)} className="sr-only"/><span aria-hidden="true" className={`grid h-3.5 w-3.5 place-items-center rounded border ${value.includes(choice) ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300 bg-white'}`}>{value.includes(choice) && <Check size={10}/>}</span>{choice}</label>)}</div>
    {value.length === 0 && <p className="mt-1.5 text-[11px] text-rose-600">Choose at least one.</p>}
  </fieldset>;
}

export const LearningResourcesPage: React.FC = () => {
  const { showToast } = useApp();
  const [resources, setResources] = useState<Resource[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({ ...EMPTY_RESOURCE });
  const [statusFilter, setStatusFilter] = useState<'All' | ResourceStatus>('All');
  const [categoryFilter, setCategoryFilter] = useState<'All' | Category>('All');
  const [programmeFilter, setProgrammeFilter] = useState('All programmes');
  const [locationFilter, setLocationFilter] = useState('All locations');
  const [searchText, setSearchText] = useState('');
  const [youtubeProgramme, setYoutubeProgramme] = useState('');
  const [youtubeLocation, setYoutubeLocation] = useState('');
  const [youtubeTopic, setYoutubeTopic] = useState('');
  const [youtubeResults, setYoutubeResults] = useState<YouTubeCandidate[]>([]);
  const [youtubeLoading, setYoutubeLoading] = useState(false);
  const [youtubeError, setYoutubeError] = useState('');
  const [youtubeSummaryNote, setYoutubeSummaryNote] = useState('');
  const [newsProgramme, setNewsProgramme] = useState('');
  const [newsLocation, setNewsLocation] = useState('');
  const [newsTopic, setNewsTopic] = useState('');
  const [newsResults, setNewsResults] = useState<NewsCandidate[]>([]);
  const [newsLoading, setNewsLoading] = useState(false);
  const [newsError, setNewsError] = useState('');
  const [newsNote, setNewsNote] = useState('');
  const [activeCategory, setActiveCategory] = useState<Category>('videos');

  const loadResources = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const { data } = await apiRequest<Resource[]>('/admin/learning-resources');
      setResources(data);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Learning resources could not be loaded.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void loadResources(); }, []);

  const counts = useMemo(() => ({
    total: resources.length,
    draft: resources.filter((item) => item.status === 'Draft').length,
    review: resources.filter((item) => item.status === 'Pending Review').length,
    published: resources.filter((item) => item.status === 'Published').length,
  }), [resources]);

  const filteredResources = useMemo(() => resources.filter((item) =>
    (statusFilter === 'All' || item.status === statusFilter)
    && (categoryFilter === 'All' || item.category === categoryFilter)
    && (programmeFilter === 'All programmes' || item.programmes.includes(programmeFilter))
    && (locationFilter === 'All locations' || item.locations.includes(locationFilter))
    && (!searchText.trim() || `${item.title} ${item.description} ${item.skills.join(' ')}`.toLowerCase().includes(searchText.trim().toLowerCase()))
  ), [resources, statusFilter, categoryFilter, programmeFilter, locationFilter, searchText]);

  const resetForm = () => {
    setEditingId(null);
    setForm({ ...EMPTY_RESOURCE });
  };

  const switchResourceCategory = (category: Category) => {
    setActiveCategory(category);
    setEditingId(null);
    setForm({ ...EMPTY_RESOURCE, category });
  };

  const startNewResource = (category: Category) => {
    switchResourceCategory(category);
    document.getElementById('resource-editor')?.scrollIntoView({ behavior: 'smooth' });
  };

  const beginEdit = (resource: Resource) => {
    setEditingId(resource.id);
    setForm({ ...EMPTY_RESOURCE, ...resource });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const saveResource = async (status: 'Draft' | 'Pending Review') => {
    if (!form.title.trim()) return showToast('Add a resource title first.');
    if (!form.programmes.length || !form.locations.length) return showToast('Choose at least one programme and location.');
    if (form.category === 'events' && !form.eventType) return showToast('Choose the event or course format.');
    if (status === 'Pending Review' && !form.imageUrl) return showToast('Upload a cover image before submitting for review.');
    setSaving(true);
    try {
      const endpoint = editingId ? `/admin/learning-resources/${encodeURIComponent(editingId)}` : '/admin/learning-resources';
      const method = editingId ? 'PUT' : 'POST';
      const focus: Focus = form.category === 'guides' ? (form.focus === 'interview' ? 'interview' : 'cv') : form.category === 'skills' ? 'skills' : '';
      await apiRequest<Resource>(endpoint, { method, body: JSON.stringify({ resource: { ...form, focus }, status }) });
      await loadResources();
      resetForm();
      showToast(status === 'Draft' ? 'Draft saved.' : 'Resource submitted for review.');
    } catch (error) {
      showToast(`Could not save resource: ${error instanceof Error ? error.message : 'API error'}`);
    } finally {
      setSaving(false);
    }
  };

  const changeStatus = async (resource: Resource, status: ResourceStatus) => {
    try {
      await apiRequest<Resource>(`/admin/learning-resources/${encodeURIComponent(resource.id)}/status`, { method: 'PUT', body: JSON.stringify({ status }) });
      await loadResources();
      showToast(status === 'Published' ? 'Resource published.' : status === 'Hidden' ? 'Resource hidden from students.' : status === 'Pending Review' ? 'Resource submitted for review.' : 'Resource moved to drafts.');
    } catch (error) {
      showToast(`Could not update resource: ${error instanceof Error ? error.message : 'API error'}`);
    }
  };

  const deleteDraft = async (resource: Resource) => {
    if (resource.status !== 'Draft') return;
    if (!window.confirm(`Permanently delete “${resource.title}”? This cannot be undone.`)) return;
    try {
      await apiRequest<{ deleted: boolean }>(`/admin/learning-resources/${encodeURIComponent(resource.id)}`, { method: 'DELETE' });
      if (editingId === resource.id) resetForm();
      await loadResources();
      showToast('Draft deleted.');
    } catch (error) {
      showToast(`Could not delete draft: ${error instanceof Error ? error.message : 'API error'}`);
    }
  };

  const setField = <K extends keyof typeof EMPTY_RESOURCE>(key: K, value: typeof EMPTY_RESOURCE[K]) => setForm((current) => ({ ...current, [key]: value }));

  const uploadCoverImage = async (file?: File) => {
    if (!file) return;
    const body = new FormData();
    body.append('file', file);
    setUploadingImage(true);
    try {
      const { data } = await apiRequest<{ imageUrl: string }>('/admin/learning-resources/images', { method: 'POST', body });
      setForm((current) => ({ ...current, imageUrl: data.imageUrl, imageAlt: current.imageAlt || current.title || file.name.replace(/\.[^.]+$/, '') }));
      showToast('Cover image uploaded.');
    } catch (error) {
      showToast(`Could not upload cover image: ${error instanceof Error ? error.message : 'API error'}`);
    } finally {
      setUploadingImage(false);
    }
  };

  const searchYouTube = async () => {
    if (!youtubeProgramme || !youtubeLocation) {
      showToast('Choose a programme and location first.');
      return;
    }
    setYoutubeLoading(true);
    setYoutubeError('');
    setYoutubeSummaryNote('');
    setYoutubeResults([]);
    try {
      const { data } = await apiRequest<{ results: YouTubeCandidate[]; summaryError?: string | null }>('/admin/learning-resources/discover/youtube', {
        method: 'POST',
        body: JSON.stringify({ programme: youtubeProgramme, location: youtubeLocation, topic: youtubeTopic }),
      });
      setYoutubeResults(data.results);
      setYoutubeSummaryNote(data.summaryError || '');
      if (!data.results.length) showToast('YouTube returned no matching videos. Try another topic.');
    } catch (error) {
      setYoutubeError(error instanceof Error ? error.message : 'YouTube search failed.');
    } finally {
      setYoutubeLoading(false);
    }
  };

  const useYouTubeCandidate = (candidate: YouTubeCandidate) => {
    setEditingId(null);
    setForm({
      ...EMPTY_RESOURCE,
      title: candidate.title,
      category: 'videos',
      description: candidate.summary || candidate.description,
      sourceDescription: candidate.description,
      sourceName: candidate.channelTitle || 'YouTube',
      sourceUrl: candidate.url,
      imageUrl: candidate.thumbnailUrl,
      imageAlt: `Thumbnail for ${candidate.title}`,
      programmes: [youtubeProgramme],
      locations: [youtubeLocation],
      skills: youtubeTopic ? [youtubeTopic] : [],
    });
    document.getElementById('resource-editor')?.scrollIntoView({ behavior: 'smooth' });
    showToast('Video details loaded. Review and edit the resource before saving.');
  };

  const searchNews = async () => {
    if (!newsProgramme || !newsLocation) return showToast('Choose a programme and location first.');
    setNewsLoading(true);
    setNewsError('');
    setNewsNote('');
    setNewsResults([]);
    try {
      const { data } = await apiRequest<{ results: NewsCandidate[]; sourceScope: 'country' | 'mixed' | 'global_fallback'; errors?: string[]; error?: string }>('/admin/learning-resources/discover/news', {
        method: 'POST',
        body: JSON.stringify({ programme: newsProgramme, location: newsLocation, topic: newsTopic }),
      });
      setNewsResults(data.results);
      if (data.error) setNewsNote(data.error);
      else if (data.sourceScope === 'mixed') setNewsNote('Country results are combined with global sources where no suitable local match was found.');
      else if (data.sourceScope === 'global_fallback' && data.results.length) setNewsNote('No suitable country-specific items were found. Showing global sources from the same three-day window.');
      else if (!data.results.length) setNewsNote('No suitable local or global items were found in the last three days.');
      else setNewsNote('Country-specific results published within the last three days.');
      if (data.errors?.length && data.results.length) setNewsNote((current) => `${current} Some source searches failed, so these are partial results.`);
      if (!data.results.length && !data.error) showToast('No dated items from the last three days were found.');
    } catch (error) {
      setNewsError(error instanceof Error ? error.message : 'News search failed.');
    } finally {
      setNewsLoading(false);
    }
  };

  const useNewsCandidate = (candidate: NewsCandidate) => {
    setEditingId(null);
    setForm({
      ...EMPTY_RESOURCE,
      title: candidate.title,
      category: 'news',
      description: candidate.description,
      sourceDescription: candidate.sourceDescription,
      sourceName: candidate.sourceName || 'News source',
      sourceUrl: candidate.sourceUrl,
      imageUrl: candidate.imageUrl,
      imageAlt: candidate.imageAlt || candidate.title,
      programmes: [newsProgramme],
      locations: [newsLocation],
      skills: newsTopic ? [newsTopic] : [],
    });
    document.getElementById('resource-editor')?.scrollIntoView({ behavior: 'smooth' });
    showToast('Article details loaded. Review the source, image, and summary before saving.');
  };

  const useDiscoveryCandidate = (candidate: DiscoveryCandidate) => {
    const { track: _track, reason: _reason, publishedAt: _publishedAt, countrySpecific: _countrySpecific, apuEvent: _apuEvent, ...resource } = candidate;
    setEditingId(null);
    setForm({ ...EMPTY_RESOURCE, ...resource });
    document.getElementById('resource-editor')?.scrollIntoView({ behavior: 'smooth' });
    showToast(candidate.category === 'events' ? 'Event details loaded. Check the date, venue, and link against the source before saving.' : 'Guidance loaded. Check the source and summary before saving.');
  };

  const imageSource = (imageUrl: string) => imageUrl.startsWith('/')
    ? `${API_CONFIG.baseUrl.replace(/\/api\/v1\/?$/, '')}${imageUrl}`
    : imageUrl;

  const eventType = form.eventType;
  const isOnline = eventType === 'online_live' || eventType === 'online_self_paced';
  const formHasContent = Boolean(editingId || form.title || form.description || form.sourceUrl || form.imageUrl || form.skills.length || form.programmes.length || form.locations.length);

  return <main className="mx-auto max-w-7xl space-y-5 pb-10">
    <header className="relative isolate overflow-hidden rounded-2xl bg-gradient-to-br from-[#0D1526] via-[#152c60] to-blue-700 p-6 text-white shadow-sm sm:p-8">
      <div className="relative z-10 flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[.16em] text-blue-200">Career Centre · Content workspace</p><h1 className="mt-2 text-3xl font-bold">Learning Resources</h1><p className="mt-2 max-w-2xl text-sm leading-6 text-blue-100">Find videos, news, events, courses, and CV and interview guidance, then review what students can learn from.</p></div><button type="button" onClick={() => startNewResource(activeCategory)} className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-bold text-blue-800 shadow-sm hover:bg-blue-50"><Plus size={16}/>Create resource</button></div>
    </header>

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Learning resource counts">
      {[['Resources', counts.total, BookOpen], ['Drafts', counts.draft, Save], ['Pending review', counts.review, CircleHelp], ['Published', counts.published, Check]].map(([label, value, Icon]) => { const ResourceIcon = Icon as React.ComponentType<{ size?: number; className?: string }>; return <article key={String(label)} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"><div className="flex items-center justify-between"><p className="text-sm font-semibold text-slate-600">{label as string}</p><ResourceIcon size={17} className="text-blue-600"/></div><p className="mt-2 text-2xl font-extrabold text-slate-900">{value as number}</p></article>; })}
    </section>

    <div className="space-y-5">
      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5" aria-labelledby="resource-sources-title">
        <div className="mb-4"><p className="text-xs font-bold uppercase tracking-wide text-blue-700">Discover and create</p><h2 id="resource-sources-title" className="mt-1 text-xl font-bold text-slate-900">Learning resources</h2><p className="mt-1 text-sm text-slate-600">Choose what you want to work on.</p></div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{[
          { category: 'videos' as Category, title: 'YouTube', description: 'Find videos for a programme and city.', icon: Video, tone: 'border-blue-200 bg-blue-50 text-blue-700' },
          { category: 'news' as Category, title: 'News & insights', description: 'Share useful industry reading.', icon: Sparkles, tone: 'border-violet-200 bg-violet-50 text-violet-700' },
          { category: 'events' as Category, title: 'Events & courses', description: 'Add campus, city, or online events.', icon: CalendarDays, tone: 'border-amber-200 bg-amber-50 text-amber-700' },
          { category: 'guides' as Category, title: 'Skills & guides', description: 'Share CV, interview, and skills material.', icon: GraduationCap, tone: 'border-emerald-200 bg-emerald-50 text-emerald-700' },
        ].map(({ category, title, description, icon: Icon, tone }) => <button type="button" key={category} onClick={() => switchResourceCategory(category)} className={`rounded-xl border p-4 text-left transition hover:-translate-y-0.5 hover:shadow-sm ${activeCategory === category ? 'border-blue-300 bg-blue-50/70 ring-2 ring-blue-100' : 'border-slate-200 bg-white hover:border-slate-300'}`}><span className={`grid h-10 w-10 place-items-center rounded-xl border ${tone}`}><Icon size={19}/></span><span className="mt-3 block text-sm font-bold text-slate-900">{title}</span><span className="mt-1 block text-xs leading-5 text-slate-600">{description}</span></button>)}</div>

        {activeCategory === 'videos' ? <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4"><div className="mb-3"><h3 className="font-bold text-slate-900">Search video suggestions</h3><p className="mt-1 text-xs text-slate-600">Choose one to review its details in the resource form. Nothing is saved automatically.</p></div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1.2fr_auto]"><label className={labelClass}>Programme<select className={fieldClass} value={youtubeProgramme} onChange={(event) => setYoutubeProgramme(event.target.value)}><option value="">Choose a programme</option>{PROGRAMMES.map((item) => <option key={item}>{item}</option>)}</select></label><label className={labelClass}>Location<select className={fieldClass} value={youtubeLocation} onChange={(event) => setYoutubeLocation(event.target.value)}><option value="">Choose a location</option>{LOCATIONS.map((item) => <option key={item}>{item}</option>)}</select></label><label className={labelClass}>Topic or skill (optional)<input className={fieldClass} maxLength={120} value={youtubeTopic} onChange={(event) => setYoutubeTopic(event.target.value)} placeholder="React, data visualisation, interviews"/></label><button type="button" onClick={() => void searchYouTube()} disabled={youtubeLoading} className="mt-1.5 inline-flex items-center justify-center gap-2 self-end rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-blue-700 disabled:opacity-50"><Search size={15}/>{youtubeLoading ? 'Searching…' : 'Search'}</button></div>
          {youtubeError && <p role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{youtubeError}</p>}
          {youtubeSummaryNote && <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">{youtubeSummaryNote}</p>}
          {youtubeResults.length > 0 && <div className="mt-4 grid gap-3 lg:grid-cols-2"><p className="text-xs font-semibold text-slate-500 lg:col-span-2">{youtubeResults.length} suggestions</p>{youtubeResults.map((candidate) => <article key={candidate.videoId} className="flex gap-3 rounded-xl border border-slate-200 bg-white p-3"><img src={candidate.thumbnailUrl} alt="" className="h-20 w-32 shrink-0 rounded-lg bg-slate-100 object-cover"/><div className="min-w-0 flex-1"><h3 className="line-clamp-2 text-sm font-bold text-slate-900">{candidate.title}</h3><p className="mt-1 text-xs text-slate-500">{candidate.channelTitle}{candidate.publishedAt ? ` · ${new Date(candidate.publishedAt).toLocaleDateString()}` : ''}</p><p className="mt-2 line-clamp-2 text-xs leading-5 text-slate-700">{candidate.summary || candidate.description || 'No description was provided for this video.'}</p>{candidate.description && <details className="mt-1 text-[11px] text-slate-500"><summary className="cursor-pointer font-semibold">Original YouTube description</summary><p className="mt-1 whitespace-pre-line">{candidate.description}</p></details>}<div className="mt-2 flex flex-wrap gap-3"><a href={candidate.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline">Open video <ExternalLink size={11}/></a><button type="button" onClick={() => useYouTubeCandidate(candidate)} className="text-xs font-bold text-blue-700 hover:underline">Review &amp; edit</button></div></div></article>)}</div>}
        </div> : activeCategory === 'news' ? <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4"><div className="mb-3"><h3 className="font-bold text-slate-900">Find recent news &amp; insights</h3><p className="mt-1 text-xs text-slate-600">Searches the four student-relevance tracks in order, country sources first. Global sources are the fallback; only items dated within the last three days are shown.</p></div><div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1.2fr_1.2fr_auto]"><label className={labelClass}>Programme<select className={fieldClass} value={newsProgramme} onChange={(event) => setNewsProgramme(event.target.value)}><option value="">Choose a programme</option>{PROGRAMMES.map((item) => <option key={item}>{item}</option>)}</select></label><label className={labelClass}>Location<select className={fieldClass} value={newsLocation} onChange={(event) => setNewsLocation(event.target.value)}><option value="">Choose a location</option>{LOCATIONS.map((item) => <option key={item}>{item}</option>)}</select></label><label className={labelClass}>Topic (optional)<input className={fieldClass} maxLength={120} value={newsTopic} onChange={(event) => setNewsTopic(event.target.value)} placeholder="AI, software, data careers"/></label><button type="button" onClick={() => void searchNews()} disabled={newsLoading} className="mt-1.5 inline-flex items-center justify-center gap-2 self-end rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-blue-700 disabled:opacity-50"><Search size={15}/>{newsLoading ? 'Searching…' : 'Search news'}</button></div>{newsError && <p role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{newsError}</p>}{newsNote && <p className="mt-3 rounded-lg border border-blue-100 bg-blue-50 p-3 text-xs text-blue-900">{newsNote}</p>}{newsResults.length > 0 && <div className="mt-4 grid gap-3 lg:grid-cols-2"><p className="text-xs font-semibold text-slate-500 lg:col-span-2">{newsResults.length} recent suggestions</p>{newsResults.map((candidate) => <article key={candidate.sourceUrl} className="flex gap-3 rounded-xl border border-slate-200 bg-white p-3">{candidate.imageUrl ? <img src={candidate.imageUrl} alt="" className="h-24 w-36 shrink-0 rounded-lg bg-slate-100 object-cover"/> : <div className="grid h-24 w-36 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs text-slate-400">No image</div>}<div className="min-w-0 flex-1"><h3 className="line-clamp-2 text-sm font-bold text-slate-900">{candidate.title}</h3><p className="mt-1 text-xs text-slate-500">{candidate.sourceName}{candidate.publishedAt ? ` · ${new Date(candidate.publishedAt).toLocaleDateString()}` : ''}{candidate.sourceScope === 'global_fallback' ? ' · Global' : ''}</p><p className="mt-2 line-clamp-3 text-xs leading-5 text-slate-700">{candidate.description || candidate.snippet || 'Review the original source and add a summary.'}</p><div className="mt-2 flex flex-wrap gap-3"><a href={candidate.sourceUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline">Open article <ExternalLink size={11}/></a><button type="button" onClick={() => useNewsCandidate(candidate)} className="text-xs font-bold text-blue-700 hover:underline">Review &amp; edit</button></div></div></article>)}</div>}<div className="mt-3 flex justify-end"><button type="button" onClick={() => startNewResource('news')} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-bold text-slate-700 hover:border-blue-200 hover:text-blue-700"><Plus size={15}/>Create manually</button></div></div> : <DiscoveryPanel kind={activeCategory === 'events' ? 'events' : 'guides'} onUse={useDiscoveryCandidate} onCreate={() => startNewResource(activeCategory)}/>}
      </section>

      <section id="resource-editor" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-blue-700">Resource details</p><h2 className="mt-1 text-xl font-bold text-slate-900">{editingId ? 'Edit resource' : 'Create a resource'}</h2><p className="mt-1 text-sm text-slate-600">Add the details and choose its student audience.</p></div>{formHasContent && <button type="button" onClick={() => { if (window.confirm('Clear this resource form? Unsaved changes will be discarded.')) resetForm(); }} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"><X size={14}/>{editingId ? 'Cancel edit' : 'Clear form'}</button>}</div>
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <label className={`${labelClass} sm:col-span-2 xl:col-span-3`}>Resource title<input className={fieldClass} maxLength={180} value={form.title} onChange={(event) => setField('title', event.target.value)} placeholder="Enter a clear title" /></label>
            <label className={labelClass}>Category<select className={fieldClass} value={form.category} onChange={(event) => { const category = event.target.value as Category; setForm((current) => ({ ...current, category, focus: category === 'skills' ? 'skills' : category === 'guides' ? (current.focus === 'interview' ? 'interview' : 'cv') : '' })); }}>{CATEGORY_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
            {form.category === 'guides' && <label className={labelClass}>Guide focus<select className={fieldClass} value={form.focus || 'cv'} onChange={(event) => setField('focus', event.target.value as Focus)}>{FOCUS_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>}

            <label className={labelClass}>Source or publisher<input className={fieldClass} value={form.sourceName} onChange={(event) => setField('sourceName', event.target.value)} placeholder="APU Career Centre, YouTube channel…" /></label>
            <label className={`${labelClass} sm:col-span-2 xl:col-span-3`}>Short description<textarea className={fieldClass} rows={3} maxLength={5000} value={form.description} onChange={(event) => setField('description', event.target.value)} placeholder="One clear sentence describing the resource." /></label>
            {form.sourceDescription && <details className="sm:col-span-2 xl:col-span-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600"><summary className="cursor-pointer font-semibold text-slate-700">{form.category === 'videos' ? 'Original YouTube description' : 'Text from the source page'}</summary><p className="mt-2 whitespace-pre-line">{form.sourceDescription}</p></details>}
            <label className={`${labelClass} sm:col-span-2 xl:col-span-3`}>Resource link (optional for APU-created resources)<input type="url" className={fieldClass} value={form.sourceUrl} onChange={(event) => setField('sourceUrl', event.target.value)} placeholder="https://…" /></label>
          </div>

          <section className="rounded-xl border border-slate-200 bg-slate-50/70 p-4" aria-label="Resource cover image">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-sm font-bold text-slate-900">Card cover image</h3><p className="mt-1 text-xs text-slate-600">Upload a relevant image for the student card. PNG, JPEG, or WebP · up to 5 MB.</p></div>{form.imageUrl && <button type="button" onClick={() => { setField('imageUrl', ''); setField('imageAlt', ''); }} className="rounded-lg px-2 py-1 text-xs font-bold text-slate-500 hover:bg-white hover:text-rose-700">Remove image</button>}</div>
            {form.imageUrl && <img src={imageSource(form.imageUrl)} alt={form.imageAlt || 'Resource cover preview'} className="mt-3 h-40 w-full rounded-xl border border-slate-200 bg-white object-cover" />}
            <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"><label className={labelClass}>Choose image<input type="file" accept="image/png,image/jpeg,image/webp" disabled={uploadingImage} onChange={(event) => { void uploadCoverImage(event.target.files?.[0]); event.currentTarget.value = ''; }} className={`${fieldClass} file:mr-3 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-1.5 file:text-xs file:font-bold file:text-blue-700`} /></label><label className={labelClass}>Image description (alt text)<input className={fieldClass} value={form.imageAlt} onChange={(event) => setField('imageAlt', event.target.value)} maxLength={200} placeholder="Describe the image" /></label><span className="pb-2 text-xs font-semibold text-slate-500">{uploadingImage ? 'Uploading…' : form.imageUrl ? 'Image ready' : 'No image selected'}</span></div>
          </section>

          {form.category === 'events' && <section className="space-y-4 rounded-xl border border-blue-100 bg-blue-50/60 p-4"><div><h3 className="font-bold text-slate-900">Event or course details</h3><p className="mt-0.5 text-xs text-slate-600">Choose a format to show the relevant venue or online fields.</p></div>
            <label className={labelClass}>Event/course format<select className={fieldClass} value={eventType} onChange={(event) => { const next = event.target.value as EventType; setForm((current) => ({ ...current, eventType: next, ...(next === 'apu_in_person' || next === 'city_in_person' ? { eventCity: current.eventCity || current.locations[0] || '' } : {}) })); }}><option value="">Choose a format</option>{EVENT_TYPES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
            {(eventType === 'apu_in_person' || eventType === 'city_in_person' || eventType === 'online_live') && <div className="grid gap-3 sm:grid-cols-2"><label className={labelClass}>Start date<input className={fieldClass} type="date" value={form.eventDate} onChange={(event) => setField('eventDate', event.target.value)} /></label><label className={labelClass}>End date<input className={fieldClass} type="date" value={form.eventEndDate} onChange={(event) => setField('eventEndDate', event.target.value)} /></label><label className={labelClass}>Start time<input className={fieldClass} type="time" value={form.startTime} onChange={(event) => setField('startTime', event.target.value)} /></label><label className={labelClass}>End time<input className={fieldClass} type="time" value={form.endTime} onChange={(event) => setField('endTime', event.target.value)} /></label></div>}
            <div className="grid gap-3 sm:grid-cols-2"><label className={labelClass}>Organizer<input className={fieldClass} value={form.organizer} onChange={(event) => setField('organizer', event.target.value)} placeholder="Organizer name" /></label><label className={labelClass}>Registration link<input type="url" className={fieldClass} value={form.registrationUrl} onChange={(event) => setField('registrationUrl', event.target.value)} placeholder="https://…" /></label></div>
            {eventType === 'apu_in_person' && <div className="grid gap-3 sm:grid-cols-2"><label className={labelClass}>APU campus city<select className={fieldClass} value={form.eventCity} onChange={(event) => { const city = event.target.value; setForm((current) => ({ ...current, eventCity: city, locations: city ? [city] : [] })); }}><option value="">Choose city</option>{LOCATIONS.map((city) => <option key={city}>{city}</option>)}</select></label><label className={labelClass}>APU venue type<select className={fieldClass} value={form.venueType} onChange={(event) => setField('venueType', event.target.value)}><option value="">Choose venue type</option><option value="auditorium">Auditorium</option><option value="classroom">Classroom / room</option><option value="computer_lab">Computer lab</option><option value="other">Other campus venue</option></select></label><label className={`${labelClass} sm:col-span-2`}>Room or venue number<input className={fieldClass} value={form.room} onChange={(event) => setField('room', event.target.value)} placeholder="For example: Auditorium 2, Room 74, Lab 5B" /></label></div>}
            {eventType === 'city_in_person' && <div className="grid gap-3 sm:grid-cols-2"><label className={labelClass}>City<select className={fieldClass} value={form.eventCity} onChange={(event) => { const city = event.target.value; setForm((current) => ({ ...current, eventCity: city, locations: city ? [city] : [] })); }}><option value="">Choose city</option>{LOCATIONS.map((city) => <option key={city}>{city}</option>)}</select></label><label className={labelClass}>Venue name<input className={fieldClass} value={form.venueName} onChange={(event) => setField('venueName', event.target.value)} placeholder="Venue" /></label><label className={`${labelClass} sm:col-span-2`}>Full address<input className={fieldClass} value={form.address} onChange={(event) => setField('address', event.target.value)} placeholder="Street, district, city" /></label></div>}
            {isOnline && <label className={labelClass}>Course or joining URL<input type="url" className={fieldClass} value={form.onlineUrl} onChange={(event) => setField('onlineUrl', event.target.value)} placeholder="https://…" /></label>}
            <label className={labelClass}>Time zone<select className={fieldClass} value={form.timezone} onChange={(event) => setField('timezone', event.target.value)}>{['Asia/Kuala_Lumpur', 'Asia/Singapore', 'Asia/Riyadh', 'Asia/Dubai', 'Asia/Qatar', 'Asia/Jakarta'].map((zone) => <option key={zone} value={zone}>{zone.replaceAll('_', ' ')}</option>)}</select></label>
          </section>}

          <MultiChoice label="Programmes this resource is for" choices={PROGRAMMES} value={form.programmes} onChange={(value) => setField('programmes', value)} />
          {form.category === 'events' && (eventType === 'apu_in_person' || eventType === 'city_in_person') ? <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-3"><p className={labelClass}>Student location match</p><p className="mt-1 text-sm font-semibold text-slate-800">{form.eventCity ? `${form.eventCity} · ${eventType === 'apu_in_person' ? 'APU campus' : 'off-campus venue'}` : 'Choose the event city above'}</p><p className="mt-1 text-[11px] text-slate-500">In-person events are shown to students in the city where they take place.</p></div> : <MultiChoice label="Locations this resource is for" choices={LOCATIONS} value={form.locations} onChange={(value) => setField('locations', value)} />}
          <label className={labelClass}>Skill tags, comma separated<input className={fieldClass} value={form.skills.join(', ')} onChange={(event) => setField('skills', event.target.value.split(',').map((item) => item.trim()).filter(Boolean))} placeholder="React, communication, interview preparation" /></label>
          <label className="flex cursor-pointer items-start gap-2 rounded-xl border border-slate-200 p-3 text-sm text-slate-700"><input type="checkbox" checked={form.evergreen} onChange={(event) => setField('evergreen', event.target.checked)} className="mt-0.5 accent-blue-600"/><span><strong>Evergreen resource</strong><span className="mt-0.5 block text-xs text-slate-500">Mark material that remains useful over time, such as a CV checklist or fundamentals guide.</span></span></label>
          <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4"><button type="button" onClick={() => void saveResource('Draft')} disabled={saving} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-50"><Save size={15}/>{saving ? 'Saving…' : 'Save draft'}</button><button type="button" onClick={() => void saveResource('Pending Review')} disabled={saving} className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-blue-700 disabled:opacity-50">{saving ? 'Saving…' : 'Save and submit for review'}<ArrowUpRight size={15}/></button></div>
        </div>
      </section>
    </div>

    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-wide text-blue-700">Resource library</p><h2 className="mt-1 text-xl font-bold text-slate-900">Review and manage</h2><p className="mt-1 text-sm text-slate-600">Edit details, submit drafts for review, publish approved resources, or hide them.</p></div><button type="button" onClick={() => void loadResources()} disabled={loading} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-50"><RefreshCw size={14} className={loading ? 'animate-spin' : ''}/>Refresh list</button></div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-4"><label className="relative"><Search size={15} className="absolute left-3 top-3 text-slate-400"/><input value={searchText} onChange={(event) => setSearchText(event.target.value)} className={`${fieldClass} mt-0 pl-9`} placeholder="Search resources"/></label><select className={`${fieldClass} mt-0`} value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)}><option>All</option><option>Draft</option><option>Pending Review</option><option>Published</option><option>Hidden</option></select><select className={`${fieldClass} mt-0`} value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value as typeof categoryFilter)}><option value="All">All categories</option>{CATEGORY_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select><div className="grid grid-cols-2 gap-2"><select className={`${fieldClass} mt-0`} value={programmeFilter} onChange={(event) => setProgrammeFilter(event.target.value)}><option>All programmes</option>{PROGRAMMES.map((item) => <option key={item}>{item}</option>)}</select><select className={`${fieldClass} mt-0`} value={locationFilter} onChange={(event) => setLocationFilter(event.target.value)}><option>All locations</option>{LOCATIONS.map((item) => <option key={item}>{item}</option>)}</select></div></div>
      {loadError ? <div role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{loadError}<button type="button" onClick={() => void loadResources()} className="ml-2 font-bold underline">Try again</button></div> : loading ? <div className="mt-4 rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">Loading saved resources…</div> : filteredResources.length === 0 ? <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50/50 px-5 py-10 text-center"><BookOpen className="mx-auto h-8 w-8 text-slate-300"/><h3 className="mt-3 font-bold text-slate-800">{resources.length ? 'No resources match these filters' : 'No learning resources yet'}</h3><p className="mx-auto mt-1 max-w-lg text-sm text-slate-500">{resources.length ? 'Change a filter or search term to see other resources.' : 'Create the first resource manually. Nothing has been pre-filled or published.'}</p></div> : <div className="mt-4 grid gap-3 lg:grid-cols-2">{filteredResources.map((resource) => {
        const Icon = CATEGORY_OPTIONS.find((item) => item.value === resource.category)?.icon || BookOpen;
        return <article key={resource.id} className="overflow-hidden rounded-xl border border-slate-200 transition hover:border-blue-200 hover:shadow-sm">{resource.imageUrl ? <img src={imageSource(resource.imageUrl)} alt={resource.imageAlt || ''} className="h-40 w-full bg-slate-100 object-cover"/> : <div className="grid h-32 place-items-center bg-gradient-to-br from-slate-100 to-blue-50 text-blue-300"><Icon size={32}/></div>}<div className="p-4"><div className="flex items-start justify-between gap-3"><div className="flex min-w-0 items-start gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-blue-50 text-blue-700"><Icon size={18}/></span><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold text-slate-900">{resource.title}<DemoTag show={resource.isDemo} /></h3><span className={`rounded-full px-2 py-1 text-[10px] font-bold ${statusStyles[resource.status]}`}>{resource.status}</span></div><p className="mt-1 text-xs font-semibold text-slate-500">{categoryName(resource.category)}{resource.category === 'guides' && resource.focus ? ` · ${resource.focus === 'cv' ? 'CV' : 'Interview'}` : ''} · {resource.sourceName || 'Source not stated'}{resource.evergreen ? ' · Evergreen' : ''}</p></div></div><div className="flex shrink-0 gap-2"><button type="button" onClick={() => beginEdit(resource)} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50">Edit</button>{resource.status === 'Draft' && <button type="button" onClick={() => void deleteDraft(resource)} className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-2 text-xs font-bold text-rose-700 hover:bg-rose-50" aria-label={`Delete draft ${resource.title}`}><Trash2 size={13}/>Delete</button>}</div></div>
          {resource.description && <p className="mt-3 line-clamp-2 text-sm leading-5 text-slate-600">{resource.description}</p>}
          <div className="mt-3 flex flex-wrap gap-x-3 gap-y-1.5 text-[11px] text-slate-500"><span className="inline-flex items-center gap-1"><GraduationCap size={12}/>{resource.programmes.join(', ')}</span><span className="inline-flex items-center gap-1"><MapPin size={12}/>{resource.eventType === 'apu_in_person' ? 'At APU campus · Kuala Lumpur' : resource.eventType === 'city_in_person' ? `Off campus · ${resource.eventCity}` : resource.locations.join(', ')}</span>{resource.eventDate && <span className="inline-flex items-center gap-1"><CalendarDays size={12}/>{resource.eventDate}{resource.startTime ? ` · ${resource.startTime}` : ''}</span>}{resource.venueType && <span>{resource.venueType.replace('_', ' ')}{resource.room ? ` · ${resource.room}` : ''}</span>}{resource.venueName && <span>{resource.venueName}</span>}{resource.address && <span>{resource.address}</span>}{resource.onlineUrl && <a className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline" href={resource.onlineUrl} target="_blank" rel="noreferrer">Online details <ExternalLink size={11}/></a>}{resource.sourceUrl && <a className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline" href={resource.sourceUrl} target="_blank" rel="noreferrer">Resource link <ExternalLink size={11}/></a>}</div>
          {resource.skills.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5">{resource.skills.map((skill) => <span key={skill} className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-600">{skill}</span>)}</div>}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3"><span className="text-[10px] text-slate-400">Updated {new Date(resource.updatedAt).toLocaleString()}</span><div className="flex flex-wrap gap-2">{resource.status === 'Draft' && <button type="button" onClick={() => void changeStatus(resource, 'Pending Review')} className="rounded-lg border border-amber-200 px-3 py-2 text-[11px] font-bold text-amber-800 hover:bg-amber-50">Submit for review</button>}{resource.status === 'Pending Review' && <><button type="button" onClick={() => void changeStatus(resource, 'Draft')} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] font-bold text-slate-600 hover:bg-slate-50">Return to draft</button><button type="button" onClick={() => void changeStatus(resource, 'Published')} className="rounded-lg bg-blue-600 px-3 py-2 text-[11px] font-bold text-white hover:bg-blue-700">Approve &amp; publish</button></>}{(resource.status === 'Pending Review' || resource.status === 'Published') && <button type="button" onClick={() => void changeStatus(resource, 'Hidden')} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] font-bold text-slate-600 hover:bg-slate-50"><EyeOff size={12} className="mr-1 inline"/>Hide</button>}{resource.status === 'Hidden' && <button type="button" onClick={() => void changeStatus(resource, 'Draft')} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] font-bold text-slate-700 hover:bg-slate-50">Restore to draft</button>}</div></div>
        </div></article>;
      })}</div>}
    </section>
    {API_CONFIG.useMockData && <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">Backend mock-data mode is enabled. Manual saves require the live API.</p>}
  </main>;
};
