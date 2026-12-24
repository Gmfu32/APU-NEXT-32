import React, { useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import { BookOpen, CalendarDays, ExternalLink, GraduationCap, MapPin, Play, Sparkles, Video, X } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { API_CONFIG, apiRequest } from '../../services/apiClient';

const PROGRAMMES = ['Software Engineering', 'Artificial Intelligence', 'Information Technology', 'Data Science/Analytics', 'Cyber Security', 'Accounting & Finance (FinTech)'];
const LOCATIONS = ['Kuala Lumpur', 'Singapore', 'Riyadh', 'Dubai', 'Doha', 'Jakarta'];
const CATEGORIES = [
  { value: 'all', label: 'For you', icon: BookOpen },
  { value: 'videos', label: 'Videos', icon: Video },
  { value: 'news', label: 'News & insights', icon: Sparkles },
  { value: 'events', label: 'Events & courses', icon: CalendarDays },
  { value: 'guides', label: 'Skills & guides', icon: GraduationCap },
] as const;
// Mirrors the Career Centre page: CV guides, interview guides, and skills sit under Skills & guides.
const GUIDE_FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'cv', label: 'CV guides' },
  { value: 'interview', label: 'Interview guides' },
  { value: 'skills', label: 'Skills' },
] as const;

type LearnResource = {
  id: string;
  isDemo?: boolean;
  title: string;
  category: string;
  description: string;
  sourceName: string;
  sourceUrl: string;
  imageUrl: string;
  imageAlt: string;
  programmes: string[];
  locations: string[];
  skills: string[];
  eventType: string;
  eventCity: string;
  eventDate: string;
  eventEndDate: string;
  startTime: string;
  endTime: string;
  venueType: string;
  room: string;
  venueName: string;
  address: string;
  onlineUrl: string;
  registrationUrl: string;
  evergreen: boolean;
  focus?: string;
  status: string;
};

const categoryLabels: Record<string, string> = {
  videos: 'Video', news: 'Industry insight', events: 'Event or course', guides: 'Guide', skills: 'Skills',
};

function studentProgramme(profile: { programmeId?: string; degree: string; major: string }): string | null {
  const text = `${profile.programmeId || ''} ${profile.degree || ''} ${profile.major || ''}`.toLowerCase();
  if (/cyber security|cyber-security/.test(text)) return 'Cyber Security';
  if (/fintech|accounting/.test(text)) return 'Accounting & Finance (FinTech)';
  if (/software/.test(text)) return 'Software Engineering';
  if (/artificial intelligence|intelligent systems|artificial-intelligence/.test(text)) return 'Artificial Intelligence';
  if (/information technology|cloud computing|information-technology/.test(text)) return 'Information Technology';
  if (/data science|data analytics|data-analytics|analytics/.test(text)) return 'Data Science/Analytics';
  return null;
}

function imageSource(imageUrl: string) {
  return imageUrl.startsWith('/') ? `${API_CONFIG.baseUrl.replace(/\/api\/v1\/?$/, '')}${imageUrl}` : imageUrl;
}

function resourceLink(resource: LearnResource) {
  return resource.registrationUrl || resource.onlineUrl || resource.sourceUrl;
}

function eventSortKey(resource: LearnResource) {
  if (resource.category !== 'events') return '';
  return resource.eventType === 'online_self_paced' || !resource.eventDate ? '9999-12-31' : resource.eventDate;
}

function eventHasEnded(resource: LearnResource, today: string) {
  if (resource.category !== 'events' || resource.eventType === 'online_self_paced') return false;
  const last = resource.eventEndDate || resource.eventDate;
  return Boolean(last) && last < today;
}

function guideFocus(resource: LearnResource): 'cv' | 'interview' | 'skills' | '' {
  if (resource.category === 'skills') return 'skills';
  if (resource.category !== 'guides') return '';
  if (resource.focus === 'interview' || resource.focus === 'cv') return resource.focus;
  return /interview/i.test(`${resource.title} ${resource.description}`) ? 'interview' : 'cv';
}

function youtubeVideoId(sourceUrl: string) {
  try {
    const url = new URL(sourceUrl);
    const host = url.hostname.toLowerCase();
    let id = '';
    if (host === 'youtu.be' || host === 'www.youtu.be') id = url.pathname.split('/').filter(Boolean)[0] || '';
    else if (host === 'youtube.com' || host === 'www.youtube.com' || host === 'm.youtube.com' || host === 'youtube-nocookie.com' || host === 'www.youtube-nocookie.com') {
      id = url.searchParams.get('v') || url.pathname.match(/^\/(?:embed|shorts)\/([^/?]+)/)?.[1] || '';
    }
    return /^[\w-]{11}$/.test(id) ? id : '';
  } catch {
    return '';
  }
}

export const CareerGuidancePage: React.FC = () => {
  const { studentProfile, navigate } = useApp();
  const [resources, setResources] = useState<LearnResource[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]['value']>('all');
  const [guideFilter, setGuideFilter] = useState<(typeof GUIDE_FILTERS)[number]['value']>('all');
  const [playingVideoResourceId, setPlayingVideoResourceId] = useState<string | null>(null);
  const matchedProgram = studentProgramme(studentProfile);
  const profileLocations = useMemo(() => LOCATIONS.filter((city) => studentProfile.preferredLocations.some((item) => {
    const normalized = item.toLowerCase();
    return normalized === city.toLowerCase() || (city === 'Kuala Lumpur' && /\bkl\b|kuala lumpur|greater kuala lumpur/.test(normalized));
  })), [studentProfile.preferredLocations]);
  const [location, setLocation] = useState<string>(() => profileLocations[0] || 'All locations');

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError('');
    void apiRequest<LearnResource[]>('/learning-resources')
      .then(({ data }) => { if (mounted) setResources(data); })
      .catch((reason) => { if (mounted) setError(reason instanceof Error ? reason.message : 'Published learning resources could not be loaded.'); })
      .finally(() => { if (mounted) setLoading(false); });
    return () => { mounted = false; };
  }, []);

  const today = useMemo(() => new Date().toLocaleDateString('en-CA'), []);
  const matchedResources = useMemo(() => resources
    .filter((resource) => resource.status === 'Published')
    .filter((resource) => !eventHasEnded(resource, today))
    .filter((resource) => Boolean(matchedProgram) && resource.programmes.includes(matchedProgram!))
    .filter((resource) => location === 'All locations' || resource.locations.includes(location)), [resources, matchedProgram, location, today]);

  const visibleResources = useMemo(() => matchedResources
    .filter((resource) => category === 'all'
      || (category === 'guides' ? Boolean(guideFocus(resource)) && (guideFilter === 'all' || guideFocus(resource) === guideFilter) : resource.category === category))
    .sort((a, b) => {
      if (category === 'events') return eventSortKey(a).localeCompare(eventSortKey(b));
      const aSkill = a.skills.some((skill) => studentProfile.skills.some((studentSkill) => studentSkill.toLowerCase() === skill.toLowerCase())) ? 1 : 0;
      const bSkill = b.skills.some((skill) => studentProfile.skills.some((studentSkill) => studentSkill.toLowerCase() === skill.toLowerCase())) ? 1 : 0;
      return bSkill - aSkill;
    }), [matchedResources, category, guideFilter, studentProfile.skills]);


  return <main className="mx-auto max-w-7xl space-y-5 pb-10">
    <header className="relative isolate overflow-hidden rounded-2xl bg-gradient-to-br from-[#0D1526] via-[#152c60] to-blue-700 p-6 text-white shadow-sm sm:p-8"><p className="text-xs font-bold uppercase tracking-[.16em] text-blue-200">Career Guidance</p><h1 className="mt-2 text-3xl font-bold">Learn</h1><p className="mt-2 max-w-2xl text-sm leading-6 text-blue-100">Build your skills, prepare for interviews, and find career events selected for you.</p><div className="mt-5 inline-flex flex-wrap items-center gap-2 rounded-xl bg-white/10 px-3 py-2 text-sm"><GraduationCap size={16}/><span>{matchedProgram || 'Programme not set'}</span><span className="text-blue-200">·</span><MapPin size={15}/><span>{location}</span></div></header>

    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-bold text-slate-900">Explore resources</h2><p className="mt-0.5 text-xs text-slate-500">Only resources published by the Career Centre appear here.</p></div><label className="flex items-center gap-2 text-xs font-semibold text-slate-600">Location<select value={location} onChange={(event) => setLocation(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800"><option>All locations</option>{LOCATIONS.map((city) => <option key={city}>{city}</option>)}</select></label></div><div className="mt-4 flex flex-wrap gap-2">{CATEGORIES.map(({ value, label, icon: Icon }) => <button key={value} type="button" onClick={() => setCategory(value)} className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-2 text-xs font-bold transition ${category === value ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-200 bg-white text-slate-600 hover:border-blue-200 hover:text-blue-700'}`}><Icon size={13}/>{label}</button>)}</div>{category === 'guides' && <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3" aria-label="Skills and guides filter">{GUIDE_FILTERS.map(({ value, label }) => <button key={value} type="button" onClick={() => setGuideFilter(value)} className={`rounded-full px-3 py-1.5 text-[11px] font-bold transition ${guideFilter === value ? 'bg-blue-50 text-blue-800 ring-1 ring-blue-200' : 'text-slate-500 hover:bg-slate-50 hover:text-blue-700'}`}>{label}</button>)}</div>}</section>

    {!matchedProgram && <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><p className="font-bold">Add your programme to see matched resources.</p><p className="mt-1 text-xs">Your Learn feed is matched using the academic programme in your student profile.</p><button type="button" onClick={() => navigate('profile')} className="mt-2 text-xs font-bold underline">Update my profile</button></section>}
    {error && <section role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</section>}
    {loading ? <section role="status" className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">Loading published resources…</section> : visibleResources.length === 0 ? <section className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center"><BookOpen className="mx-auto h-9 w-9 text-slate-300"/><h2 className="mt-3 font-bold text-slate-800">No published resources for this selection yet</h2><p className="mx-auto mt-1 max-w-lg text-sm text-slate-500">When the Career Centre publishes videos, guides, skills resources, news, or events for {matchedProgram || 'your programme'} and {location.toLowerCase()}, they will appear here.</p></section> : <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{visibleResources.map((resource) => {
      const link = resourceLink(resource);
      const videoId = resource.category === 'videos' ? youtubeVideoId(resource.sourceUrl) : '';
      const isVideoPlaying = Boolean(videoId && playingVideoResourceId === resource.id);
      const eventPlace = resource.eventType === 'apu_in_person' ? `At APU campus · ${resource.eventCity || 'Kuala Lumpur'}` : resource.eventType === 'city_in_person' ? `Off campus · ${resource.eventCity}` : resource.eventType === 'online_live' || resource.eventType === 'online_self_paced' ? 'Online' : '';
      return <article key={resource.id} className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-blue-200 hover:shadow-md">{isVideoPlaying && videoId ? <div><iframe className="aspect-video w-full bg-slate-950" src={`https://www.youtube-nocookie.com/embed/${videoId}?autoplay=1&rel=0`} title={`YouTube video: ${resource.title}`} allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" referrerPolicy="strict-origin-when-cross-origin" allowFullScreen/><div className="flex justify-end border-b border-slate-100 px-3 py-2"><button type="button" onClick={() => setPlayingVideoResourceId(null)} className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100"><X size={13}/>Close video</button></div></div> : videoId ? <button type="button" onClick={() => setPlayingVideoResourceId(resource.id)} aria-label={`Play ${resource.title}`} className="group relative block aspect-video w-full overflow-hidden bg-slate-100 text-left">{resource.imageUrl ? <img src={imageSource(resource.imageUrl)} alt={resource.imageAlt || ''} className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.02]"/> : <div className="grid h-full place-items-center bg-gradient-to-br from-slate-100 to-blue-50 text-blue-300"><Video size={34}/></div>}<span className="absolute inset-0 grid place-items-center bg-slate-950/10 transition group-hover:bg-slate-950/25"><span className="grid h-14 w-14 place-items-center rounded-full bg-white/95 text-red-600 shadow-lg"><Play size={23} fill="currentColor"/></span></span></button> : resource.imageUrl ? <img src={imageSource(resource.imageUrl)} alt={resource.imageAlt || ''} className="h-48 w-full bg-slate-100 object-cover"/> : <div className="grid h-36 place-items-center bg-gradient-to-br from-slate-100 to-blue-50 text-blue-300"><BookOpen size={34}/></div>}<div className="p-4"><div className="flex flex-wrap items-center justify-between gap-2"><span className="rounded-full bg-blue-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-blue-700">{resource.category === 'guides' ? (guideFocus(resource) === 'interview' ? 'Interview guide' : 'CV guide') : categoryLabels[resource.category] || resource.category}</span><DemoTag show={resource.isDemo} />{resource.evergreen && <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-bold text-emerald-700">Evergreen</span>}</div><h2 className="mt-3 text-lg font-bold leading-snug text-slate-900">{resource.title}</h2><p className="mt-1 text-xs font-semibold text-slate-500">{resource.sourceName}</p>{resource.description && <p className="mt-3 line-clamp-3 text-sm leading-5 text-slate-600">{resource.description}</p>}<div className="mt-3 space-y-1.5 text-xs text-slate-500">{eventPlace && <p className="flex items-center gap-1.5"><MapPin size={13}/>{eventPlace}{resource.venueType ? ` · ${resource.venueType.replace('_', ' ')}` : ''}{resource.room ? ` · ${resource.room}` : ''}{resource.venueName ? ` · ${resource.venueName}` : ''}</p>}{resource.address && <p>{resource.address}</p>}{resource.eventDate && <p className="flex items-center gap-1.5"><CalendarDays size={13}/>{resource.eventDate}{resource.startTime ? ` · ${resource.startTime}` : ''}{resource.endTime ? `–${resource.endTime}` : ''}</p>}{resource.skills.length > 0 && <p className="flex items-center gap-1.5"><GraduationCap size={13}/>{resource.skills.join(' · ')}</p>}</div><div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3"><span className="text-[10px] text-slate-400">For {resource.programmes.join(', ')}</span>{link ? <a href={link} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs font-bold text-blue-700 hover:underline">{resource.category === 'videos' ? 'Open video' : resource.category === 'events' ? 'View details' : 'Open resource'}<ExternalLink size={12}/></a> : <span className="text-xs font-semibold text-slate-400">Details provided by APU</span>}</div></div></article>;
    })}</section>}
  </main>;
};
