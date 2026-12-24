import { API_CONFIG, apiRequest } from './apiClient';

export type SupportKind = 'cv_review' | 'mock_interview';
export type SupportProvider = 'staff' | 'peer';
export type SlotService = SupportKind | 'both';
export type SupportStatus = 'queued' | 'pending' | 'rescheduled' | 'accepted' | 'rejected' | 'completed' | 'cancelled';
export type SupportAction = 'accept' | 'reschedule' | 'reject' | 'cancel' | 'complete';
export type InterviewPurpose = 'upcoming_interview' | 'practice';

export const INTERVIEW_TYPES = [
  { value: 'Behavioural', hint: 'Past situations, teamwork, STAR answers' },
  { value: 'Technical', hint: 'Coding, tools and problem solving for your field' },
  { value: 'Situational', hint: '"What would you do if…" scenarios' },
  { value: 'Case', hint: 'Work through a business or product problem out loud' },
] as const;

export const PURPOSE_OPTIONS: { value: InterviewPurpose; label: string }[] = [
  { value: 'upcoming_interview', label: 'I have a real interview coming up' },
  { value: 'practice', label: 'General practice' },
];

export const SERVICE_LABEL: Record<SupportKind, string> = {
  cv_review: 'CV review',
  mock_interview: 'Mock interview',
};

export const SLOT_SERVICE_LABEL: Record<SlotService, string> = {
  cv_review: 'CV review',
  mock_interview: 'Mock interview',
  both: 'CV review or mock interview',
};

export interface SupportSlot {
  id: string;
  service: SlotService;
  startsAt: string;
  durationMinutes: number;
  mode: 'In person' | 'Online';
  location: string;
  capacity: number;
  booked: number;
  remaining: number;
  status: string;
  staffName: string;
}

export interface SupportPerson {
  id: string;
  name: string;
  email?: string;
  programme: string;
  location: string;
  initials: string;
  skills?: string[];
  isDemo?: boolean;
}

export interface SupportDetails {
  purpose: InterviewPurpose;
  company: string;
  role: string;
  interviewDate: string;
  interviewType: string;
  focus: string;
  notes: string;
  shareCv: boolean;
}

export interface SupportHistoryEntry {
  status: SupportStatus;
  by: string;
  at: string;
  note?: string;
  time?: string;
}

export interface SupportBooking {
  id: string;
  kind: SupportKind;
  provider: SupportProvider;
  status: SupportStatus;
  awaiting: '' | 'staff' | 'recipient' | 'requester';
  scheduledAt: string | null;
  durationMinutes: number;
  mode: string;
  location: string;
  slotId: string | null;
  availability: string;
  details: SupportDetails;
  requester: SupportPerson;
  recipient: SupportPerson | null;
  staffName: string;
  cvFileName: string | null;
  feedback: string;
  history: SupportHistoryEntry[];
  createdAt: string;
  updatedAt: string;
  viewerSide: 'requester' | 'recipient' | 'staff';
  isDemo?: boolean;
  actions: SupportAction[];
}

export interface NewBookingPayload {
  kind: SupportKind;
  provider: SupportProvider;
  slotId?: string;
  joinQueue?: boolean;
  availability?: string;
  peerId?: string;
  proposedTime?: string;
  details: Partial<SupportDetails>;
}

export interface BookingActionPayload {
  action: SupportAction;
  slotId?: string;
  proposedTime?: string;
  note?: string;
  feedback?: string;
}

export interface NewSlotPayload {
  service: SlotService;
  startsAt: string;
  durationMinutes: number;
  mode: 'In person' | 'Online';
  location: string;
  capacity: number;
  repeatWeeks: number;
}

const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) });

export const careerSupportApi = {
  openSlots: (service: SupportKind) => apiRequest<SupportSlot[]>(`/career-support/slots?service=${service}`).then((r) => r.data),
  searchPeers: (query: string) => apiRequest<SupportPerson[]>(`/career-support/peers?q=${encodeURIComponent(query)}`).then((r) => r.data),
  createBooking: (payload: NewBookingPayload) => apiRequest<SupportBooking>('/career-support/bookings', json(payload)).then((r) => r.data),
  myBookings: () => apiRequest<{ sent: SupportBooking[]; received: SupportBooking[] }>('/career-support/bookings').then((r) => r.data),
  act: (id: string, payload: BookingActionPayload) => apiRequest<SupportBooking>(`/career-support/bookings/${encodeURIComponent(id)}/actions`, json(payload)).then((r) => r.data),
  staffSlots: () => apiRequest<SupportSlot[]>('/admin/career-support/slots').then((r) => r.data),
  createSlots: (payload: NewSlotPayload) => apiRequest<SupportSlot[]>('/admin/career-support/slots', json(payload)).then((r) => r.data),
  removeSlot: (id: string) => apiRequest<{ requestsMovedToQueue: number }>(`/admin/career-support/slots/${encodeURIComponent(id)}`, { method: 'DELETE' }).then((r) => r.data),
  staffBookings: () => apiRequest<SupportBooking[]>('/admin/career-support/bookings').then((r) => r.data),
  staffAct: (id: string, payload: BookingActionPayload) => apiRequest<SupportBooking>(`/admin/career-support/bookings/${encodeURIComponent(id)}/actions`, json(payload)).then((r) => r.data),
};

/** Opens the CV attached to a booking in a new tab, using the signed-in token. */
export async function openBookingCv(bookingId: string): Promise<void> {
  const token = localStorage.getItem('apu_next_access_token');
  const response = await fetch(`${API_CONFIG.baseUrl}/career-support/bookings/${encodeURIComponent(bookingId)}/cv`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail || 'The CV could not be opened');
  }
  const url = URL.createObjectURL(await response.blob());
  window.open(url, '_blank', 'noopener');
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export const STATUS_META: Record<SupportStatus, { label: string; tone: 'neutral' | 'brand' | 'success' | 'warning' | 'danger' }> = {
  queued: { label: 'In queue', tone: 'neutral' },
  pending: { label: 'Pending', tone: 'warning' },
  rescheduled: { label: 'New time proposed', tone: 'brand' },
  accepted: { label: 'Confirmed', tone: 'success' },
  rejected: { label: 'Declined', tone: 'danger' },
  completed: { label: 'Done', tone: 'success' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
};

export const formatDay = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });

export const formatTime = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });

export const formatDateTime = (iso: string) => `${formatDay(iso)} · ${formatTime(iso)}`;

export const localDayKey = (iso: string) => {
  const date = new Date(iso);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};

/** Combines a date input (yyyy-mm-dd) and a time (hh:mm) in the browser's time zone. */
export const toIsoFromLocal = (day: string, time: string) => new Date(`${day}T${time}:00`).toISOString();

export const todayInputValue = (offsetDays = 0) => {
  const date = new Date();
  date.setDate(date.getDate() + offsetDays);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};

export const TIME_OPTIONS = Array.from({ length: 21 }, (_, index) => {
  const minutes = 8 * 60 + index * 30;
  const value = `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
  const label = new Date(`2000-01-01T${value}:00`).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  return { value, label };
});
