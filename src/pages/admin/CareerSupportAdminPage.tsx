import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import { CalendarDays, CalendarPlus, ChevronDown, ChevronLeft, ChevronRight, ClipboardList, Clock, ListOrdered, MapPin, Trash2, Users, Video } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Button, Card, StatePanel, TextField } from '../../components/common/ui';
import { BookingCard } from '../../components/careerSupport/BookingCard';
import { Avatar, EmptyState, Segmented, SelectField } from '../../components/careerSupport/SupportUi';
import {
  BookingActionPayload,
  NewSlotPayload,
  SERVICE_LABEL,
  SLOT_SERVICE_LABEL,
  SlotService,
  SupportBooking,
  SupportSlot,
  TIME_OPTIONS,
  careerSupportApi,
  formatDay,
  formatTime,
  localDayKey,
  toIsoFromLocal,
  todayInputValue,
} from '../../services/careerSupportService';

type Tab = 'queue' | 'schedule';
type QueueView = 'action' | 'queued' | 'upcoming' | 'past' | 'all';

const QUEUE_VIEWS = [
  { value: 'action', label: 'Needs action' },
  { value: 'queued', label: 'Waiting in queue' },
  { value: 'upcoming', label: 'Upcoming sessions' },
  { value: 'past', label: 'Done, declined or cancelled' },
  { value: 'all', label: 'Everything' },
];

const matchesView = (booking: SupportBooking, view: QueueView) => {
  if (view === 'action') return booking.actions.includes('accept') || booking.status === 'queued';
  if (view === 'queued') return booking.status === 'queued';
  if (view === 'upcoming') return booking.status === 'accepted' || (booking.status === 'rescheduled' && booking.awaiting === 'requester');
  if (view === 'past') return ['completed', 'rejected', 'cancelled'].includes(booking.status);
  return true;
};

const SERVICE_STYLE: Record<SlotService, string> = {
  cv_review: 'border-l-blue-600 bg-blue-50/70',
  mock_interview: 'border-l-emerald-500 bg-emerald-50/70',
  both: 'border-l-violet-500 bg-violet-50/70',
};

const startOfWeek = (date: Date) => {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7));
  return copy;
};

const defaultSlotForm = (): Omit<NewSlotPayload, 'startsAt'> & { day: string; time: string } => ({
  service: 'cv_review',
  day: todayInputValue(1),
  time: '10:00',
  durationMinutes: 30,
  mode: 'In person',
  location: 'Career Centre, Level 3',
  capacity: 1,
  repeatWeeks: 0,
});

const Stat: React.FC<{ icon: React.ReactNode; label: string; detail?: string; value: number; tone: string; active: boolean; onClick: () => void }> = ({ active, detail, icon, label, onClick, tone, value }) => (
  <button
    type="button"
    onClick={onClick}
    aria-pressed={active}
    className={`ui-card flex items-center gap-3 p-4 text-left transition hover:-translate-y-0.5 hover:shadow-md ${active ? 'ring-2 ring-blue-600' : ''}`}
  >
    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${tone}`}>{icon}</span>
    <span className="min-w-0 flex-1">
      <span className="block text-2xl font-bold leading-none text-slate-900">{value}</span>
      <span className="mt-1 block text-xs font-medium text-slate-500">{label}</span>
      {detail && <span className="mt-0.5 block text-[11px] text-slate-400">{detail}</span>}
    </span>
    <ChevronRight className="h-4 w-4 shrink-0 text-slate-300" aria-hidden="true" />
  </button>
);

const sessionStatus = (booking: SupportBooking) => booking.status === 'accepted'
  ? { label: 'Confirmed', className: 'bg-emerald-50 text-emerald-700' }
  : { label: 'Waiting for student to accept new time', className: 'bg-amber-50 text-amber-700' };

/** Upcoming sessions as a scannable list. A row opens the full request with its actions. */
const SessionList: React.FC<{ bookings: SupportBooking[]; slots: SupportSlot[]; onAct: (booking: SupportBooking, payload: BookingActionPayload) => Promise<void> }> = ({ bookings, onAct, slots }) => {
  const [openId, setOpenId] = useState('');
  const sorted = [...bookings].sort((a, b) => String(a.scheduledAt).localeCompare(String(b.scheduledAt)));
  return (
    <Card className="overflow-hidden">
      <div className="hidden grid-cols-[110px_1.4fr_1fr_1.3fr_1.2fr] gap-3 border-b border-slate-100 bg-slate-50 px-4 py-2.5 text-[11px] font-bold uppercase tracking-wide text-slate-400 md:grid">
        <span>When</span><span>Student</span><span>Service</span><span>Place</span><span>Status</span>
      </div>
      <ul className="divide-y divide-slate-100">
        {sorted.map((booking) => {
          const status = sessionStatus(booking);
          const open = openId === booking.id;
          return (
            <li key={booking.id}>
              <button
                type="button"
                aria-expanded={open}
                onClick={() => setOpenId(open ? '' : booking.id)}
                className={`grid w-full gap-2 px-4 py-3 text-left text-sm transition md:grid-cols-[110px_1.4fr_1fr_1.3fr_1.2fr] md:items-center md:gap-3 ${open ? 'bg-blue-50/50' : 'hover:bg-slate-50'}`}
              >
                <span>
                  <span className="block font-bold text-slate-900">{booking.scheduledAt ? formatDay(booking.scheduledAt) : 'No time yet'}</span>
                  {booking.scheduledAt && <span className="block text-xs text-slate-500">{formatTime(booking.scheduledAt)} · {booking.durationMinutes} min</span>}
                </span>
                <span className="flex min-w-0 items-center gap-2.5">
                  <Avatar person={booking.requester} size="sm" />
                  <span className="min-w-0">
                    <span className="block truncate font-semibold text-slate-900">{booking.requester.name}<DemoTag show={booking.isDemo} /></span>
                    <span className="block truncate text-xs text-slate-500">{booking.requester.programme || booking.requester.email}</span>
                  </span>
                </span>
                <span className="text-slate-700">
                  {SERVICE_LABEL[booking.kind]}
                  {booking.details.interviewType && <span className="block text-xs text-slate-500">{booking.details.interviewType}</span>}
                </span>
                <span className="flex min-w-0 items-center gap-1.5 text-slate-600">
                  {booking.mode === 'Online' ? <Video className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" /> : <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />}
                  <span className="truncate">{booking.location || booking.mode || 'To be set'}</span>
                </span>
                <span className="flex items-center justify-between gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${status.className}`}>{status.label}</span>
                  <ChevronDown className={`h-4 w-4 shrink-0 text-slate-400 transition ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
                </span>
              </button>
              {open && <div className="bg-slate-50/60 px-4 pb-4"><BookingCard booking={booking} slots={slots} onAct={(payload) => onAct(booking, payload)} /></div>}
            </li>
          );
        })}
      </ul>
    </Card>
  );
};

export const CareerSupportAdminPage: React.FC = () => {
  const { showToast } = useApp();
  const [tab, setTab] = useState<Tab>('queue');
  const [view, setView] = useState<QueueView>('action');
  const [service, setService] = useState<'all' | 'cv_review' | 'mock_interview'>('all');
  const [bookings, setBookings] = useState<SupportBooking[] | null>(null);
  const [slots, setSlots] = useState<SupportSlot[]>([]);
  const [error, setError] = useState('');
  const [form, setForm] = useState(defaultSlotForm);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState('');
  const [weekStart, setWeekStart] = useState(() => startOfWeek(new Date()));

  const load = useCallback(() => {
    setError('');
    Promise.all([careerSupportApi.staffBookings(), careerSupportApi.staffSlots()])
      .then(([bookingRows, slotRows]) => { setBookings(bookingRows); setSlots(slotRows); })
      .catch((err: Error) => setError(err.message));
  }, []);
  useEffect(load, [load]);

  const act = async (booking: SupportBooking, payload: BookingActionPayload) => {
    const updated = await careerSupportApi.staffAct(booking.id, payload);
    setBookings((current) => current?.map((item) => (item.id === updated.id ? updated : item)) || null);
    careerSupportApi.staffSlots().then(setSlots).catch(() => undefined);
    showToast({ accept: 'Session confirmed.', reschedule: 'New time sent to the student.', reject: 'Request declined.', cancel: 'Request cancelled.', complete: 'Marked as done.' }[payload.action]);
  };

  const addSlots = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setFormError('');
    try {
      const { day, time, ...rest } = form;
      const created = await careerSupportApi.createSlots({ ...rest, startsAt: toIsoFromLocal(day, time) });
      setSlots((current) => [...current, ...created].sort((a, b) => a.startsAt.localeCompare(b.startsAt)));
      setWeekStart(startOfWeek(new Date(created[0].startsAt)));
      showToast(created.length === 1 ? 'Time slot added.' : `${created.length} weekly time slots added.`);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'The slot could not be added');
    } finally {
      setSaving(false);
    }
  };

  const removeSlot = async (slot: SupportSlot) => {
    const warning = slot.booked > 0 ? `\n\n${slot.booked} booked student(s) will go back to the queue.` : '';
    if (!window.confirm(`Remove the ${formatTime(slot.startsAt)} slot?${warning}`)) return;
    try {
      const result = await careerSupportApi.removeSlot(slot.id);
      setSlots((current) => current.filter((item) => item.id !== slot.id));
      if (result.requestsMovedToQueue > 0) careerSupportApi.staffBookings().then(setBookings).catch(() => undefined);
      showToast('Time slot removed.');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'The slot could not be removed');
    }
  };

  const filtered = useMemo(
    () => (bookings || []).filter((item) => matchesView(item, view) && (service === 'all' || item.kind === service)),
    [bookings, view, service],
  );
  const days = useMemo(() => Array.from({ length: 7 }, (_, index) => {
    const date = new Date(weekStart);
    date.setDate(date.getDate() + index);
    return date;
  }), [weekStart]);
  const slotsByDay = useMemo(() => {
    const map = new Map<string, SupportSlot[]>();
    slots.forEach((slot) => map.set(localDayKey(slot.startsAt), [...(map.get(localDayKey(slot.startsAt)) || []), slot]));
    return map;
  }, [slots]);

  if (error) return <div className="mx-auto max-w-5xl py-8"><StatePanel kind="error" title="Career Support could not load" description={error} action={<Button onClick={load}>Try again</Button>} /></div>;
  if (!bookings) return <div className="mx-auto max-w-5xl py-8"><StatePanel kind="loading" title="Loading Career Support" description="Fetching the booking queue and your time slots." /></div>;

  const needsAction = bookings.filter((item) => matchesView(item, 'action')).length;
  const upcomingRows = bookings.filter((item) => matchesView(item, 'upcoming'));
  const confirmedCount = upcomingRows.filter((item) => item.status === 'accepted').length;
  const waitingOnStudent = upcomingRows.length - confirmedCount;
  const showQueue = (next: QueueView) => { setTab('queue'); setView(next); setService('all'); };
  const openPlaces = slots.filter((slot) => new Date(slot.startsAt).getTime() > Date.now()).reduce((sum, slot) => sum + slot.remaining, 0);
  const todayKey = localDayKey(new Date().toISOString());

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[.16em] text-blue-700">Career Centre</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">Requests</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Open time slots for CV reviews and mock interviews, then confirm, move or close the bookings students make.</p>
        </div>
        <Segmented<Tab> label="Career Support view" value={tab} onChange={setTab} options={[{ value: 'queue', label: 'Booking queue', count: needsAction }, { value: 'schedule', label: 'Schedule' }]} />
      </header>

      <div className="grid gap-3 sm:grid-cols-3">
        <Stat icon={<ListOrdered className="h-5 w-5" />} label="Need your action" value={needsAction} tone="bg-amber-50 text-amber-600" active={tab === 'queue' && view === 'action'} onClick={() => showQueue('action')} />
        <Stat
          icon={<CalendarDays className="h-5 w-5" />}
          label="Upcoming sessions"
          detail={`${confirmedCount} confirmed${waitingOnStudent ? ` · ${waitingOnStudent} waiting for the student` : ''}`}
          value={upcomingRows.length}
          tone="bg-emerald-50 text-emerald-600"
          active={tab === 'queue' && view === 'upcoming'}
          onClick={() => showQueue('upcoming')}
        />
        <Stat icon={<Users className="h-5 w-5" />} label="Open places in your slots" value={openPlaces} tone="bg-blue-50 text-blue-600" active={tab === 'schedule'} onClick={() => setTab('schedule')} />
      </div>

      {tab === 'queue' && (
        <section className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <SelectField label="Show" value={view} onChange={(value) => setView(value as QueueView)} options={QUEUE_VIEWS} className="w-60" />
            <SelectField label="Service" value={service} onChange={(value) => setService(value as typeof service)} options={[{ value: 'all', label: 'All services' }, { value: 'cv_review', label: 'CV reviews' }, { value: 'mock_interview', label: 'Mock interviews' }]} className="w-52" />
          </div>
          {view === 'upcoming' && filtered.length > 0
            ? <SessionList bookings={filtered} slots={slots} onAct={act} />
            : filtered.map((booking) => <BookingCard key={booking.id} booking={booking} slots={slots} onAct={(payload) => act(booking, payload)} />)}
          {filtered.length === 0 && (
            <EmptyState
              icon={<ClipboardList className="h-6 w-6" aria-hidden="true" />}
              title={bookings.length === 0 ? 'No bookings yet' : 'Nothing in this view'}
              description={bookings.length === 0 ? 'Once you open time slots, students can book CV reviews and mock interviews here.' : 'Try another filter to see the rest of the bookings.'}
              action={bookings.length === 0 ? <Button onClick={() => setTab('schedule')}><CalendarPlus className="h-4 w-4" aria-hidden="true" />Open time slots</Button> : undefined}
            />
          )}
        </section>
      )}

      {tab === 'schedule' && (
        <section className="grid gap-5 lg:grid-cols-[320px_1fr]">
          <Card className="h-fit p-5">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900"><CalendarPlus className="h-5 w-5 text-blue-600" aria-hidden="true" />Add time slots</h2>
            <form className="mt-4 space-y-3" onSubmit={(event) => void addSlots(event)}>
              <SelectField label="Service" value={form.service} onChange={(value) => setForm({ ...form, service: value as SlotService })} options={(Object.keys(SLOT_SERVICE_LABEL) as SlotService[]).map((key) => ({ value: key, label: SLOT_SERVICE_LABEL[key] }))} />
              <TextField label="Date" type="date" required min={todayInputValue(0)} value={form.day} onChange={(event) => setForm({ ...form, day: event.target.value })} />
              <div className="grid grid-cols-2 gap-3">
                <SelectField label="Start" value={form.time} onChange={(time) => setForm({ ...form, time })} options={TIME_OPTIONS} icon={<Clock className="h-4 w-4" />} />
                <SelectField label="Length" value={String(form.durationMinutes)} onChange={(value) => setForm({ ...form, durationMinutes: Number(value) })} options={[30, 45, 60].map((minutes) => ({ value: String(minutes), label: `${minutes} min` }))} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <SelectField label="Where" value={form.mode} onChange={(value) => setForm({ ...form, mode: value as NewSlotPayload['mode'], location: value === 'Online' ? 'Microsoft Teams' : 'Career Centre, Level 3' })} options={[{ value: 'In person', label: 'In person' }, { value: 'Online', label: 'Online' }]} />
                <SelectField label="Students" value={String(form.capacity)} onChange={(value) => setForm({ ...form, capacity: Number(value) })} options={[1, 2, 3, 4, 5].map((count) => ({ value: String(count), label: count === 1 ? '1 student' : `${count} students` }))} />
              </div>
              <TextField label={form.mode === 'Online' ? 'Meeting link or app' : 'Room'} required maxLength={300} value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} />
              <SelectField label="Repeat" value={String(form.repeatWeeks)} onChange={(value) => setForm({ ...form, repeatWeeks: Number(value) })} options={[{ value: '0', label: 'Just once' }, { value: '1', label: 'Same time next week too' }, { value: '3', label: 'Weekly for 4 weeks' }, { value: '7', label: 'Weekly for 8 weeks' }]} />
              {formError && <p role="alert" className="text-sm text-rose-700">{formError}</p>}
              <Button type="submit" loading={saving} className="w-full justify-center">Add to schedule</Button>
            </form>
          </Card>

          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-bold text-slate-900">
                {days[0].toLocaleDateString(undefined, { day: 'numeric', month: 'short' })} – {days[6].toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}
              </h2>
              <div className="flex items-center gap-1">
                <Button variant="ghost" size="icon" aria-label="Previous week" onClick={() => setWeekStart(new Date(weekStart.getTime() - 7 * 86_400_000))}><ChevronLeft className="h-4 w-4" /></Button>
                <Button variant="secondary" size="sm" onClick={() => setWeekStart(startOfWeek(new Date()))}>This week</Button>
                <Button variant="ghost" size="icon" aria-label="Next week" onClick={() => setWeekStart(new Date(weekStart.getTime() + 7 * 86_400_000))}><ChevronRight className="h-4 w-4" /></Button>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-3 text-[11px] font-semibold text-slate-500">
              {(Object.keys(SLOT_SERVICE_LABEL) as SlotService[]).map((key) => (
                <span key={key} className="inline-flex items-center gap-1.5"><span className={`h-2.5 w-2.5 rounded-sm border-l-4 ${SERVICE_STYLE[key]}`} />{SLOT_SERVICE_LABEL[key]}</span>
              ))}
            </div>
            <div className="mt-4 grid gap-2 sm:grid-cols-7">
              {days.map((day) => {
                const key = localDayKey(day.toISOString());
                const items = slotsByDay.get(key) || [];
                return (
                  <div key={key} className={`min-h-40 rounded-xl border p-2 ${key === todayKey ? 'border-blue-300 bg-blue-50/30' : 'border-slate-100 bg-slate-50/50'}`}>
                    <p className="px-1 text-[11px] font-bold uppercase text-slate-400">{day.toLocaleDateString(undefined, { weekday: 'short' })}</p>
                    <p className={`px-1 text-lg font-bold ${key === todayKey ? 'text-blue-700' : 'text-slate-800'}`}>{day.getDate()}</p>
                    <div className="mt-1 space-y-1.5">
                      {items.map((slot) => (
                        <div key={slot.id} className={`group rounded-lg border-l-4 p-2 text-[11px] ${SERVICE_STYLE[slot.service]}`}>
                          <div className="flex items-start justify-between gap-1">
                            <span className="font-bold text-slate-900">{formatTime(slot.startsAt)}</span>
                            <button type="button" aria-label={`Remove ${formatTime(slot.startsAt)} slot`} onClick={() => void removeSlot(slot)} className="text-slate-400 opacity-60 hover:text-rose-600 group-hover:opacity-100">
                              <Trash2 className="h-3 w-3" aria-hidden="true" />
                            </button>
                          </div>
                          <p className="text-slate-500">{slot.durationMinutes} min</p>
                          <p className="mt-0.5 flex items-center gap-1 truncate text-slate-500" title={slot.location}>
                            {slot.mode === 'Online' ? <Video className="h-3 w-3 shrink-0" aria-hidden="true" /> : <MapPin className="h-3 w-3 shrink-0" aria-hidden="true" />}
                            <span className="truncate">{slot.location}</span>
                          </p>
                          <p className={`mt-1 font-semibold ${slot.remaining === 0 ? 'text-rose-600' : 'text-emerald-700'}`}>{slot.remaining === 0 ? 'Full' : `${slot.booked}/${slot.capacity} booked`}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
            {slots.length === 0 && <p className="mt-4 text-center text-sm text-slate-500">No time slots yet. Add one on the left and students can book it straight away.</p>}
          </Card>
        </section>
      )}
    </div>
  );
};

export default CareerSupportAdminPage;
