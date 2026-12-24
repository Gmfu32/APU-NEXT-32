// Data and filter logic for the Career Centre dashboard. The API sends every
// record once; the browser applies the slicers so changes feel instant.

export type OpportunitySource = 'CareerJet' | 'Exa' | 'Employer' | 'Career Centre';
export type ResourceGroup = 'Videos' | 'News & insights' | 'Events & courses' | 'Skills & guides';
export type BookingStage = 'Waiting' | 'Confirmed' | 'Done' | 'Closed';

export interface DashboardMatch { opportunityId: string; title: string; company: string; score: number; response: string | null }
export interface DashboardStudent {
  id: string; name: string; email: string; programme: string; programmeId: string; major: string; yearOfStudy: string;
  homeCountry: string; preferredLocations: string[]; skills: string[]; hasCv: boolean; openToMatches: boolean;
  createdAt: string | null; matches: DashboardMatch[]; matchCount: number; applicationCount: number; isDemo?: boolean;
}
export interface DashboardEmployer { id: string; name: string; status: 'Pending' | 'Approved' | 'Rejected'; location: string; createdAt: string | null }
export interface DashboardOpportunity { id: string; title: string; company: string; status: string; source: OpportunitySource; location: string; programmes: string[]; createdAt: string | null }
export interface DashboardResource { id: string; title: string; category: string; group: ResourceGroup; status: string; locations: string[]; programmes: string[]; createdAt: string | null }
export interface DashboardBooking {
  id: string; kind: 'cv_review' | 'mock_interview'; provider: 'staff' | 'peer'; status: string; stage: BookingStage;
  studentId: string; recipientId: string | null; scheduledAt: string | null; createdAt: string | null; interviewType: string; isDemo?: boolean;
}
export interface DashboardOverview {
  generatedAt: string;
  programmes: Array<{ id: string; name: string }>;
  students: DashboardStudent[];
  employers: DashboardEmployer[];
  opportunities: DashboardOpportunity[];
  resources: DashboardResource[];
  bookings: DashboardBooking[];
  /** True while records added by the demo seed scripts are in the database. */
  hasSampleData?: boolean;
}

export const SOURCES: OpportunitySource[] = ['CareerJet', 'Exa', 'Employer', 'Career Centre'];
export const RESOURCE_GROUPS: ResourceGroup[] = ['Videos', 'News & insights', 'Events & courses', 'Skills & guides'];

export type DatePreset = 'all' | '7d' | '30d' | '90d' | 'year' | 'custom';
export interface DashboardFilters {
  datePreset: DatePreset;
  from: string; // yyyy-mm-dd, used when datePreset is custom
  to: string;
  programmes: string[]; // programme ids
  locations: string[];
  sources: OpportunitySource[];
  categories: ResourceGroup[];
  countries: string[];
}

export const EMPTY_FILTERS: DashboardFilters = { datePreset: 'all', from: '', to: '', programmes: [], locations: [], sources: [], categories: [], countries: [] };

export const DATE_PRESETS: Array<{ value: DatePreset; label: string }> = [
  { value: 'all', label: 'All time' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: '90d', label: 'Last 90 days' },
  { value: 'year', label: 'This year' },
  { value: 'custom', label: 'Custom range' },
];

export const NO_COUNTRY = 'Not set';

export function dateWindow(filters: DashboardFilters, now = new Date()): { start: number; end: number } {
  const end = now.getTime();
  const day = 86_400_000;
  switch (filters.datePreset) {
    case '7d': return { start: end - 7 * day, end };
    case '30d': return { start: end - 30 * day, end };
    case '90d': return { start: end - 90 * day, end };
    case 'year': return { start: new Date(now.getFullYear(), 0, 1).getTime(), end };
    case 'custom': {
      const start = filters.from ? new Date(`${filters.from}T00:00:00`).getTime() : -Infinity;
      const stop = filters.to ? new Date(`${filters.to}T23:59:59`).getTime() : Infinity;
      return { start, end: stop };
    }
    default: return { start: -Infinity, end: Infinity };
  }
}

const within = (value: string | null, window: { start: number; end: number }) => {
  if (window.start === -Infinity && window.end === Infinity) return true;
  if (!value) return false;
  const time = new Date(value).getTime();
  return time >= window.start && time <= window.end;
};

export interface Sliced {
  students: DashboardStudent[];
  employers: DashboardEmployer[];
  opportunities: DashboardOpportunity[];
  resources: DashboardResource[];
  bookings: DashboardBooking[];
  /** Students after every slicer except the country one, so the map keeps showing other countries. */
  studentsForMap: DashboardStudent[];
}

export function sliceOverview(data: DashboardOverview, filters: DashboardFilters, now = new Date()): Sliced {
  const window = dateWindow(filters, now);
  const programmeNames = new Set(data.programmes.filter((item) => filters.programmes.includes(item.id)).map((item) => item.name));
  const byProgramme = (names: string[]) => !programmeNames.size || names.some((name) => programmeNames.has(name));
  const byLocation = (places: string[]) => !filters.locations.length || places.some((place) => filters.locations.includes(place));
  const countryOf = (student: DashboardStudent) => student.homeCountry || NO_COUNTRY;

  const studentsForMap = data.students.filter((student) => within(student.createdAt, window) && (!filters.programmes.length || filters.programmes.includes(student.programmeId)));
  const students = studentsForMap.filter((student) => !filters.countries.length || filters.countries.includes(countryOf(student)));
  const studentIndex = new Map(data.students.map((student) => [student.id, student]));
  const sliceStudentIds = new Set(data.students
    .filter((student) => (!filters.programmes.length || filters.programmes.includes(student.programmeId)) && (!filters.countries.length || filters.countries.includes(countryOf(student))))
    .map((student) => student.id));

  return {
    studentsForMap,
    students,
    employers: data.employers.filter((item) => within(item.createdAt, window) && byLocation([item.location])),
    opportunities: data.opportunities.filter((item) => within(item.createdAt, window) && byLocation([item.location]) && byProgramme(item.programmes) && (!filters.sources.length || filters.sources.includes(item.source))),
    resources: data.resources.filter((item) => within(item.createdAt, window) && byLocation(item.locations) && byProgramme(item.programmes) && (!filters.categories.length || filters.categories.includes(item.group))),
    bookings: data.bookings.filter((item) => within(item.createdAt, window) && studentIndex.has(item.studentId) && sliceStudentIds.has(item.studentId)),
  };
}

export function locationOptions(data: DashboardOverview): string[] {
  const values = new Set<string>();
  data.opportunities.forEach((item) => values.add(item.location));
  data.employers.forEach((item) => values.add(item.location));
  data.resources.forEach((item) => item.locations.forEach((place) => values.add(place)));
  values.delete('Not stated');
  return [...values].sort((a, b) => a.localeCompare(b));
}

export function countBy<T>(items: T[], key: (item: T) => string): Map<string, number> {
  const counts = new Map<string, number>();
  items.forEach((item) => { const value = key(item); counts.set(value, (counts.get(value) || 0) + 1); });
  return counts;
}

export function filterSummary(data: DashboardOverview, filters: DashboardFilters): string[] {
  const parts: string[] = [];
  const preset = DATE_PRESETS.find((item) => item.value === filters.datePreset);
  if (filters.datePreset === 'custom') parts.push(`Dates: ${filters.from || 'start'} to ${filters.to || 'today'}`);
  else if (preset && filters.datePreset !== 'all') parts.push(`Dates: ${preset.label.toLowerCase()}`);
  if (filters.programmes.length) parts.push(`Programme: ${data.programmes.filter((item) => filters.programmes.includes(item.id)).map((item) => item.name.replace(/^B(Sc|A) \(Hons\) in |^Bachelor of Arts \(Honours\) in /, '')).join(', ')}`);
  if (filters.locations.length) parts.push(`Location: ${filters.locations.join(', ')}`);
  if (filters.sources.length) parts.push(`Internship source: ${filters.sources.join(', ')}`);
  if (filters.categories.length) parts.push(`Resource category: ${filters.categories.join(', ')}`);
  if (filters.countries.length) parts.push(`Home country: ${filters.countries.join(', ')}`);
  return parts;
}

export const shortProgramme = (name: string) => name.replace(/^B(Sc|A) \(Hons\) in /, '').replace(/^Bachelor of Arts \(Honours\) in /, '') || 'Programme not set';
