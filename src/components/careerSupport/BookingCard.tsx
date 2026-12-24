import React, { useState } from 'react';
import { DemoTag } from '../common/DemoTag';
import { CalendarClock, Check, FileText, MessageSquareText, MessagesSquare, Quote, X } from 'lucide-react';
import { Button, Card } from '../common/ui';
import { Avatar, DateTimeProposal, RequestTimeline, SelectField, SessionMeta, StatusBadge } from './SupportUi';
import {
  BookingActionPayload,
  SERVICE_LABEL,
  SupportBooking,
  SupportSlot,
  formatDateTime,
  openBookingCv,
  toIsoFromLocal,
  todayInputValue,
} from '../../services/careerSupportService';

type Panel = null | 'reschedule' | 'reject' | 'complete' | 'assign';

const titleFor = (booking: SupportBooking) => {
  const service = SERVICE_LABEL[booking.kind];
  if (booking.viewerSide === 'requester') {
    return booking.provider === 'peer' ? `${service} with ${booking.recipient?.name || 'a student'}` : `${service} with the Career Centre`;
  }
  return `${service} for ${booking.requester.name}`;
};

const waitingLine = (booking: SupportBooking) => {
  if (booking.status === 'queued') return booking.viewerSide === 'staff' ? 'Waiting for you to offer a time' : 'In the Career Centre queue. Staff will offer you a time';
  if (booking.status === 'pending' || booking.status === 'rescheduled') {
    if (booking.actions.includes('accept')) return booking.status === 'rescheduled' ? 'A new time was proposed. Accept it or cancel' : 'Waiting for your answer';
    if (booking.awaiting === 'staff') return 'Waiting for the Career Centre to confirm';
    if (booking.awaiting === 'recipient') return `Waiting for ${booking.recipient?.name || 'the student'} to answer`;
    if (booking.awaiting === 'requester') return `Waiting for ${booking.requester.name} to accept the new time`;
  }
  return '';
};

export const BookingCard: React.FC<{
  booking: SupportBooking;
  onAct: (payload: BookingActionPayload) => Promise<void>;
  /** Staff only: open slots to offer when accepting a queued request or rescheduling. */
  slots?: SupportSlot[];
}> = ({ booking, onAct, slots }) => {
  const [panel, setPanel] = useState<Panel>(null);
  const [day, setDay] = useState(todayInputValue(1));
  const [time, setTime] = useState('');
  const [slotId, setSlotId] = useState('');
  const [note, setNote] = useState('');
  const [feedback, setFeedback] = useState('');
  const [busy, setBusy] = useState<string>('');
  const [error, setError] = useState('');

  const isStaff = booking.viewerSide === 'staff';
  const matchingSlots = (slots || []).filter((slot) => slot.remaining > 0 && (slot.service === 'both' || slot.service === booking.kind) && slot.id !== booking.slotId);
  const lastNote = [...booking.history].reverse().find((entry) => entry.note);
  const other = booking.viewerSide === 'requester' ? booking.recipient : booking.requester;
  const details = booking.details;

  const run = async (key: string, payload: BookingActionPayload) => {
    setBusy(key);
    setError('');
    try {
      await onAct(payload);
      setPanel(null);
      setNote('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong');
    } finally {
      setBusy('');
    }
  };

  const timePayload = (): Pick<BookingActionPayload, 'slotId' | 'proposedTime'> | null => {
    if (isStaff && slotId) return { slotId };
    if (day && time) return { proposedTime: toIsoFromLocal(day, time) };
    return null;
  };

  const chips = [
    details.purpose === 'upcoming_interview' ? [details.role, details.company].filter(Boolean).join(' at ') || 'Real interview' : 'Practice',
    details.interviewType && `${details.interviewType} interview`,
    details.focus,
    details.interviewDate && `Interview on ${new Date(details.interviewDate).toLocaleDateString()}`,
  ].filter(Boolean) as string[];

  return (
    <Card className="overflow-hidden">
      <div className="p-5">
        <div className="flex flex-wrap items-start gap-3">
          <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl text-white ${booking.kind === 'cv_review' ? 'bg-gradient-to-br from-blue-600 to-indigo-600' : 'bg-gradient-to-br from-emerald-500 to-teal-600'}`}>
            {booking.kind === 'cv_review' ? <FileText className="h-5 w-5" aria-hidden="true" /> : <MessagesSquare className="h-5 w-5" aria-hidden="true" />}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-bold text-slate-900">{titleFor(booking)}</h3>
              <StatusBadge status={booking.status} /><DemoTag show={booking.isDemo} className="" />
            </div>
            <div className="mt-1.5"><SessionMeta booking={booking} /></div>
            {waitingLine(booking) && <p className="mt-1.5 text-xs font-semibold text-amber-700">{waitingLine(booking)}</p>}
          </div>
          {other && booking.viewerSide !== 'requester' && (
            <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2">
              <Avatar person={other} size="sm" />
              <div className="text-xs">
                <p className="font-semibold text-slate-800">{other.name}</p>
                <p className="text-slate-500">{[other.programme, other.location].filter(Boolean).join(' · ')}</p>
                {other.email && <p className="text-slate-500">{other.email}</p>}
              </div>
            </div>
          )}
        </div>

        <div className="mt-4 flex flex-wrap gap-1.5">
          {chips.map((chip) => <span key={chip} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">{chip}</span>)}
          {booking.cvFileName && (
            <button
              type="button"
              onClick={() => void openBookingCv(booking.id).catch((err: Error) => setError(err.message))}
              className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-100"
            >
              <FileText className="h-3 w-3" aria-hidden="true" /> {booking.cvFileName}
            </button>
          )}
        </div>
        {details.notes && <p className="mt-3 rounded-xl bg-slate-50 px-3.5 py-2.5 text-sm leading-6 text-slate-700"><MessageSquareText className="mr-1.5 inline h-3.5 w-3.5 text-slate-400" aria-hidden="true" />{details.notes}</p>}
        {lastNote?.note && booking.status !== 'completed' && (
          <p className="mt-3 text-sm text-slate-600"><span className="font-semibold text-slate-800">{lastNote.by}:</span> {lastNote.note}</p>
        )}
        {booking.feedback && (
          <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-emerald-700"><Quote className="h-3.5 w-3.5" aria-hidden="true" />Feedback</p>
            <p className="mt-1.5 whitespace-pre-line text-sm leading-6 text-slate-800">{booking.feedback}</p>
          </div>
        )}

        <div className="mt-5 rounded-xl border border-slate-100 bg-white px-2 py-3"><RequestTimeline booking={booking} /></div>
      </div>

      {(booking.actions.length > 0 || panel) && (
        <div className="border-t border-slate-100 bg-slate-50/70 px-5 py-4">
          {panel === null && (
            <div className="flex flex-wrap justify-end gap-2">
              {booking.actions.includes('cancel') && <Button variant="ghost" size="sm" loading={busy === 'cancel'} onClick={() => void run('cancel', { action: 'cancel' })}>Cancel request</Button>}
              {booking.actions.includes('reject') && <Button variant="outline" size="sm" onClick={() => setPanel('reject')}><X className="h-3.5 w-3.5" aria-hidden="true" />Decline</Button>}
              {booking.actions.includes('reschedule') && <Button variant="secondary" size="sm" onClick={() => setPanel('reschedule')}><CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />{booking.status === 'queued' ? 'Offer a time' : 'Propose another time'}</Button>}
              {booking.actions.includes('complete') && <Button variant="soft" size="sm" onClick={() => setPanel('complete')}><Check className="h-3.5 w-3.5" aria-hidden="true" />Mark done</Button>}
              {booking.actions.includes('accept') && (
                booking.status === 'queued'
                  ? <Button size="sm" onClick={() => setPanel('assign')}><Check className="h-3.5 w-3.5" aria-hidden="true" />Book a slot</Button>
                  : <Button size="sm" loading={busy === 'accept'} onClick={() => void run('accept', { action: 'accept' })}><Check className="h-3.5 w-3.5" aria-hidden="true" />Accept{booking.scheduledAt ? ` ${formatDateTime(booking.scheduledAt)}` : ''}</Button>
              )}
            </div>
          )}

          {(panel === 'reschedule' || panel === 'assign') && (
            <div className="space-y-3">
              <p className="text-sm font-bold text-slate-900">{panel === 'assign' ? 'Book this student into a slot' : 'Propose another time'}</p>
              {isStaff && matchingSlots.length > 0 && (
                <SelectField
                  label="Open slot"
                  value={slotId}
                  onChange={setSlotId}
                  placeholder={panel === 'assign' ? 'Choose a slot' : 'Choose a slot, or set a time below'}
                  options={matchingSlots.map((slot) => ({ value: slot.id, label: `${formatDateTime(slot.startsAt)} · ${slot.durationMinutes} min · ${slot.location}` }))}
                />
              )}
              {isStaff && panel === 'assign' && matchingSlots.length === 0 && <p className="text-sm text-amber-700">No open slots match. Set a time below, or add slots in the Schedule tab.</p>}
              {!slotId && <DateTimeProposal day={day} time={time} onDayChange={setDay} onTimeChange={setTime} />}
              <textarea rows={2} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Add a short note (optional)" className="ui-field__control resize-y" />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setPanel(null)}>Back</Button>
                <Button
                  size="sm"
                  disabled={!timePayload()}
                  loading={busy === panel}
                  onClick={() => { const chosen = timePayload(); if (chosen) void run(panel, { action: panel === 'assign' ? 'accept' : 'reschedule', ...chosen, note }); }}
                >
                  {panel === 'assign' ? 'Confirm booking' : 'Send new time'}
                </Button>
              </div>
            </div>
          )}

          {panel === 'reject' && (
            <div className="space-y-3">
              <p className="text-sm font-bold text-slate-900">Decline this request</p>
              <textarea rows={2} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Let them know why (optional)" className="ui-field__control resize-y" />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setPanel(null)}>Back</Button>
                <Button variant="danger" size="sm" loading={busy === 'reject'} onClick={() => void run('reject', { action: 'reject', note })}>Decline</Button>
              </div>
            </div>
          )}

          {panel === 'complete' && (
            <div className="space-y-3">
              <p className="text-sm font-bold text-slate-900">Mark as done and leave feedback</p>
              <textarea rows={4} maxLength={3000} value={feedback} onChange={(event) => setFeedback(event.target.value)} placeholder="What went well, and what to work on next" className="ui-field__control resize-y" />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setPanel(null)}>Back</Button>
                <Button size="sm" loading={busy === 'complete'} onClick={() => void run('complete', { action: 'complete', feedback })}>Save and mark done</Button>
              </div>
            </div>
          )}
          {error && <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p>}
        </div>
      )}
      {error && booking.actions.length === 0 && !panel && <p role="alert" className="px-5 pb-4 text-sm text-rose-700">{error}</p>}
    </Card>
  );
};
