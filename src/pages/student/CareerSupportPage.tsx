import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CalendarCheck2,
  CheckCircle2,
  ClipboardList,
  FileText,
  GraduationCap,
  Inbox,
  ListOrdered,
  Mail,
  MapPin,
  MessagesSquare,
  Sparkles,
  UserRound,
  Users,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Button, Card, StatePanel, TextField } from '../../components/common/ui';
import {
  Avatar,
  DateTimeProposal,
  EmptyState,
  PeerPicker,
  SelectField,
  SessionMeta,
  SlotPicker,
} from '../../components/careerSupport/SupportUi';
import {
  INTERVIEW_TYPES,
  PURPOSE_OPTIONS,
  SERVICE_LABEL,
  SupportBooking,
  SupportKind,
  SupportPerson,
  SupportProvider,
  SupportSlot,
  InterviewPurpose,
  careerSupportApi,
  formatDateTime,
  toIsoFromLocal,
  todayInputValue,
} from '../../services/careerSupportService';

const AVAILABILITY_OPTIONS = [
  'Weekday mornings',
  'Weekday afternoons',
  'Weekday evenings',
  'Any weekday',
].map((value) => ({ value, label: value }));

const CV_FOCUS_OPTIONS = [
  'Overall structure and layout',
  'Tailoring it to a specific job',
  'Projects and skills section',
  'Wording and achievements',
].map((value) => ({ value, label: value }));

interface FlowState {
  kind: SupportKind;
  provider: SupportProvider;
  slot: SupportSlot | null;
  joinQueue: boolean;
  availability: string;
  availabilityNote: string;
  peer: SupportPerson | null;
  day: string;
  time: string;
  purpose: InterviewPurpose | '';
  company: string;
  role: string;
  interviewDate: string;
  interviewType: string;
  focus: string;
  notes: string;
  shareCv: 'yes' | 'no';
}

const newFlow = (kind: SupportKind): FlowState => ({
  kind,
  provider: 'staff',
  slot: null,
  joinQueue: false,
  availability: '',
  availabilityNote: '',
  peer: null,
  day: todayInputValue(2),
  time: '',
  purpose: '',
  company: '',
  role: '',
  interviewDate: '',
  interviewType: '',
  focus: '',
  notes: '',
  shareCv: 'yes',
});

const ServiceCard: React.FC<{
  icon: React.ReactNode;
  accent: string;
  title: string;
  description: string;
  points: string[];
  cta: string;
  onStart: () => void;
}> = ({ accent, cta, description, icon, onStart, points, title }) => (
  <Card className="group relative flex flex-col overflow-hidden p-6 transition hover:-translate-y-0.5 hover:shadow-lg">
    <div className={`absolute inset-x-0 top-0 h-1 ${accent}`} aria-hidden="true" />
    <span className={`grid h-12 w-12 place-items-center rounded-2xl text-white shadow-md ${accent}`}>{icon}</span>
    <h2 className="mt-5 text-xl font-bold tracking-tight text-slate-900">{title}</h2>
    <p className="mt-1.5 text-sm leading-6 text-slate-600">{description}</p>
    <ul className="mt-4 space-y-2 text-sm text-slate-700">
      {points.map((point) => (
        <li key={point} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" aria-hidden="true" />{point}</li>
      ))}
    </ul>
    <div className="mt-6 flex-1" />
    <Button size="lg" onClick={onStart} className="w-full justify-center">
      {cta}
      <ArrowRight className="h-4 w-4" aria-hidden="true" />
    </Button>
  </Card>
);

const Stepper: React.FC<{ steps: string[]; current: number }> = ({ current, steps }) => (
  <ol className="flex items-center gap-2" aria-label="Booking steps">
    {steps.map((step, index) => (
      <li key={step} className="flex flex-1 items-center gap-2" aria-current={index === current ? 'step' : undefined}>
        <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${index < current ? 'bg-emerald-500 text-white' : index === current ? 'bg-blue-600 text-white ring-4 ring-blue-100' : 'bg-slate-100 text-slate-400'}`}>
          {index < current ? <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> : index + 1}
        </span>
        <span className={`hidden text-xs font-semibold sm:block ${index === current ? 'text-slate-900' : 'text-slate-400'}`}>{step}</span>
        {index < steps.length - 1 && <span className={`h-0.5 flex-1 rounded ${index < current ? 'bg-emerald-400' : 'bg-slate-200'}`} aria-hidden="true" />}
      </li>
    ))}
  </ol>
);

const ChoiceTile: React.FC<{ selected: boolean; onClick: () => void; icon: React.ReactNode; title: string; description: string }> = ({ description, icon, onClick, selected, title }) => (
  <button
    type="button"
    role="radio"
    aria-checked={selected}
    onClick={onClick}
    className={`flex items-start gap-3 rounded-2xl border p-4 text-left transition ${selected ? 'border-blue-600 bg-blue-50 ring-2 ring-blue-600/15' : 'border-slate-200 bg-white hover:border-blue-300'}`}
  >
    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${selected ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-500'}`}>{icon}</span>
    <span>
      <span className="block text-sm font-bold text-slate-900">{title}</span>
      <span className="mt-0.5 block text-xs leading-5 text-slate-500">{description}</span>
    </span>
  </button>
);

const SummaryRow: React.FC<{ icon: React.ReactNode; label: string; value: React.ReactNode }> = ({ icon, label, value }) => (
  <div className="flex items-start gap-3 py-2.5">
    <span className="mt-0.5 text-slate-400">{icon}</span>
    <span className="w-28 shrink-0 text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</span>
    <span className="min-w-0 flex-1 text-sm text-slate-800">{value}</span>
  </div>
);

export const CareerSupportPage: React.FC = () => {
  const { navigate, showToast, studentProfile, user } = useApp();
  const [flow, setFlow] = useState<FlowState | null>(null);
  const [step, setStep] = useState(0);
  const [slots, setSlots] = useState<SupportSlot[]>([]);
  const [slotsState, setSlotsState] = useState<'idle' | 'loading' | 'error'>('idle');
  const [slotsError, setSlotsError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [created, setCreated] = useState<SupportBooking | null>(null);
  const [mine, setMine] = useState<{ sent: SupportBooking[]; received: SupportBooking[] } | null>(null);

  const programme = studentProfile.degree || 'Not set';
  const location = studentProfile.preferredLocations?.[0] || '';
  const hasCv = Boolean(studentProfile.cvFileName);

  useEffect(() => {
    careerSupportApi.myBookings().then(setMine).catch(() => setMine(null));
  }, [created]);

  const nextSession = useMemo(() => {
    const now = Date.now();
    return [...(mine?.sent || []), ...(mine?.received || [])]
      .filter((item) => item.status === 'accepted' && item.scheduledAt && new Date(item.scheduledAt).getTime() > now)
      .sort((a, b) => String(a.scheduledAt).localeCompare(String(b.scheduledAt)))[0];
  }, [mine]);
  const waitingOnMe = (mine?.received || []).filter((item) => item.actions.includes('accept')).length
    + (mine?.sent || []).filter((item) => item.actions.includes('accept')).length;

  const loadSlots = (kind: SupportKind) => {
    setSlotsState('loading');
    careerSupportApi.openSlots(kind)
      .then((items) => { setSlots(items); setSlotsState('idle'); })
      .catch((error: Error) => { setSlotsError(error.message); setSlotsState('error'); });
  };

  const start = (kind: SupportKind) => {
    setFlow(newFlow(kind));
    setStep(0);
    setCreated(null);
    setSubmitError('');
    loadSlots(kind);
  };

  const update = (patch: Partial<FlowState>) => setFlow((current) => (current ? { ...current, ...patch } : current));

  if (!flow) {
    return (
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="overflow-hidden rounded-3xl bg-gradient-to-br from-[#060F38] via-[#0B1F6B] to-blue-700 p-7 text-white shadow-lg sm:p-9">
          <p className="text-xs font-bold uppercase tracking-[.18em] text-blue-200">Career Guidance</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">Career Support</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-blue-100">
            Get your CV reviewed by the Career Centre, or practise an interview with staff or another APU student. Pick a time that suits you and track everything in My Requests.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            {nextSession && (
              <div className="inline-flex items-center gap-2 rounded-xl bg-white/10 px-3.5 py-2 text-sm backdrop-blur">
                <CalendarCheck2 className="h-4 w-4 text-emerald-300" aria-hidden="true" />
                Next: {SERVICE_LABEL[nextSession.kind]} · {formatDateTime(String(nextSession.scheduledAt))}
              </div>
            )}
            <button
              type="button"
              onClick={() => navigate('career-guidance-requests')}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-3.5 py-2 text-sm font-semibold text-blue-900 transition hover:bg-blue-50"
            >
              <Inbox className="h-4 w-4" aria-hidden="true" />
              My Requests
              {waitingOnMe > 0 && <span className="rounded-full bg-rose-500 px-1.5 text-[11px] font-bold text-white">{waitingOnMe}</span>}
            </button>
          </div>
        </header>

        <div className="grid gap-5 md:grid-cols-2">
          <ServiceCard
            icon={<FileText className="h-6 w-6" aria-hidden="true" />}
            accent="bg-gradient-to-br from-blue-600 to-indigo-600"
            title="CV review"
            description="A Career Centre advisor goes through your CV with you and tells you what to fix before you apply."
            points={['Uses the CV saved on your profile', '30 minute session, in person or online', 'Written feedback in My Requests']}
            cta="Book a CV review"
            onStart={() => start('cv_review')}
          />
          <ServiceCard
            icon={<MessagesSquare className="h-6 w-6" aria-hidden="true" />}
            accent="bg-gradient-to-br from-emerald-500 to-teal-600"
            title="Mock interview"
            description="Practise with Career Centre staff, or ask a fellow student to interview you."
            points={['Behavioural, technical, situational or case', 'Book a staff slot or propose a time to a peer', 'Feedback after the session']}
            cta="Book a mock interview"
            onStart={() => start('mock_interview')}
          />
        </div>

        <Card className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-amber-50 text-amber-600"><Sparkles className="h-5 w-5" aria-hidden="true" /></span>
          <div className="flex-1">
            <p className="text-sm font-bold text-slate-900">No staff slot that suits you?</p>
            <p className="text-sm text-slate-500">Join the Career Centre queue with the times you are usually free. Staff will offer you a time.</p>
          </div>
        </Card>
      </div>
    );
  }

  const isCv = flow.kind === 'cv_review';
  const steps = isCv ? ['Your CV', 'Pick a time', 'Details', 'Confirm'] : ['Interviewer', 'Pick a time', 'About the interview', 'Confirm'];

  const stepValid = (() => {
    if (step === 0) return isCv ? hasCv : flow.provider === 'staff' || Boolean(flow.peer);
    if (step === 1) {
      if (flow.provider === 'peer') return Boolean(flow.day && flow.time && new Date(toIsoFromLocal(flow.day, flow.time)).getTime() > Date.now());
      return flow.joinQueue ? Boolean(flow.availability) : Boolean(flow.slot);
    }
    if (step === 2) {
      if (!flow.purpose) return false;
      if (flow.purpose === 'upcoming_interview' && !(flow.company.trim() || flow.role.trim())) return false;
      return isCv || Boolean(flow.interviewType);
    }
    return true;
  })();

  const submit = async () => {
    setSubmitting(true);
    setSubmitError('');
    try {
      const availability = [flow.availability, flow.availabilityNote.trim()].filter(Boolean).join(' · ');
      const booking = await careerSupportApi.createBooking({
        kind: flow.kind,
        provider: flow.provider,
        slotId: flow.provider === 'staff' && !flow.joinQueue ? flow.slot?.id : undefined,
        joinQueue: flow.provider === 'staff' && flow.joinQueue,
        availability: flow.joinQueue ? availability : '',
        peerId: flow.provider === 'peer' ? flow.peer?.id : undefined,
        proposedTime: flow.provider === 'peer' ? toIsoFromLocal(flow.day, flow.time) : undefined,
        details: {
          purpose: flow.purpose as InterviewPurpose,
          company: flow.company,
          role: flow.role,
          interviewDate: flow.interviewDate,
          interviewType: flow.interviewType,
          focus: flow.focus,
          notes: flow.notes,
          shareCv: isCv || (hasCv && flow.shareCv === 'yes'),
        },
      });
      setCreated(booking);
      showToast(booking.status === 'queued' ? 'You joined the Career Centre queue.' : 'Request sent.');
    } catch (error) {
      setSubmitError(error instanceof Error ? error.message : 'The request could not be sent');
    } finally {
      setSubmitting(false);
    }
  };

  if (created) {
    const who = created.provider === 'peer' ? created.recipient?.name : 'the Career Centre';
    return (
      <div className="mx-auto max-w-xl py-6">
        <Card className="p-8 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-emerald-50 text-emerald-600"><CheckCircle2 className="h-7 w-7" aria-hidden="true" /></span>
          <h1 className="mt-4 text-2xl font-bold text-slate-900">{created.status === 'queued' ? "You're in the queue" : 'Request sent'}</h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            {created.status === 'queued'
              ? 'The Career Centre will offer you a time based on when you are free. You will see it in My Requests.'
              : `Your ${SERVICE_LABEL[created.kind].toLowerCase()} request is with ${who}. You'll see their answer in My Requests.`}
          </p>
          {created.scheduledAt && <div className="mx-auto mt-4 inline-flex rounded-xl bg-slate-50 px-4 py-2"><SessionMeta booking={created} /></div>}
          <div className="mt-6 flex flex-col justify-center gap-2 sm:flex-row">
            <Button onClick={() => navigate('career-guidance-requests')}>View My Requests</Button>
            <Button variant="secondary" onClick={() => { setFlow(null); setCreated(null); }}>Back to Career Support</Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <button type="button" onClick={() => setFlow(null)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Career Support
      </button>
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-6 py-5">
          <p className="text-xs font-bold uppercase tracking-[.16em] text-blue-700">Book a {SERVICE_LABEL[flow.kind].toLowerCase()}</p>
          <h1 className="mt-1 text-xl font-bold text-slate-900">{steps[step]}</h1>
          <div className="mt-4"><Stepper steps={steps} current={step} /></div>
        </div>

        <div className="space-y-5 px-6 py-6">
          {step === 0 && isCv && (
            hasCv ? (
              <div role="radiogroup" aria-label="CV to review" className="space-y-3">
                <ChoiceTile
                  selected
                  onClick={() => undefined}
                  icon={<FileText className="h-5 w-5" aria-hidden="true" />}
                  title={studentProfile.cvFileName || 'My CV'}
                  description={`Saved on your profile${studentProfile.cvUpdatedDate ? ` · updated ${new Date(studentProfile.cvUpdatedDate).toLocaleDateString()}` : ''}`}
                />
                <p className="text-xs text-slate-500">
                  Want a different version reviewed? Upload it in{' '}
                  <button type="button" className="font-semibold text-blue-700 hover:underline" onClick={() => navigate('profile')}>My Profile</button> first.
                </p>
              </div>
            ) : (
              <EmptyState
                icon={<FileText className="h-6 w-6" aria-hidden="true" />}
                title="Add your CV first"
                description="CV reviews use the CV saved on your profile, so the advisor always sees your latest version."
                action={<Button onClick={() => navigate('profile')}>Upload CV in My Profile</Button>}
              />
            )
          )}

          {step === 0 && !isCv && (
            <>
              <div role="radiogroup" aria-label="Who interviews you" className="grid gap-3 sm:grid-cols-2">
                <ChoiceTile
                  selected={flow.provider === 'staff'}
                  onClick={() => update({ provider: 'staff', peer: null })}
                  icon={<Building2 className="h-5 w-5" aria-hidden="true" />}
                  title="Career Centre staff"
                  description="Book a slot the Career Centre has opened, or join its queue."
                />
                <ChoiceTile
                  selected={flow.provider === 'peer'}
                  onClick={() => update({ provider: 'peer', slot: null, joinQueue: false })}
                  icon={<Users className="h-5 w-5" aria-hidden="true" />}
                  title="A fellow student"
                  description="Search for a registered APU student and propose a time."
                />
              </div>
              {flow.provider === 'peer' && <PeerPicker selected={flow.peer} onSelect={(peer) => update({ peer })} />}
            </>
          )}

          {step === 1 && flow.provider === 'peer' && (
            <>
              <p className="text-sm text-slate-600">Propose a time to {flow.peer?.name}. They can accept it or suggest another one.</p>
              <DateTimeProposal day={flow.day} time={flow.time} onDayChange={(day) => update({ day })} onTimeChange={(time) => update({ time })} />
            </>
          )}

          {step === 1 && flow.provider === 'staff' && (
            <>
              {slotsState === 'loading' && <StatePanel kind="loading" title="Loading Career Centre times" description="Checking which slots are still open." />}
              {slotsState === 'error' && <StatePanel kind="error" title="Times could not load" description={slotsError} action={<Button onClick={() => loadSlots(flow.kind)}>Try again</Button>} />}
              {slotsState === 'idle' && !flow.joinQueue && (
                slots.length > 0
                  ? <SlotPicker slots={slots} selectedId={flow.slot?.id || ''} onSelect={(slot) => update({ slot })} />
                  : <EmptyState icon={<CalendarCheck2 className="h-6 w-6" aria-hidden="true" />} title="No open slots right now" description="The Career Centre hasn't opened new times yet. Join the queue and they'll offer you one." />
              )}
              <div className={`rounded-2xl border p-4 transition ${flow.joinQueue ? 'border-blue-600 bg-blue-50/60' : 'border-dashed border-slate-300'}`}>
                <label className="flex cursor-pointer items-start gap-3">
                  <input type="checkbox" className="mt-1 h-4 w-4 accent-blue-600" checked={flow.joinQueue} onChange={(event) => update({ joinQueue: event.target.checked, slot: null })} />
                  <span>
                    <span className="flex items-center gap-2 text-sm font-bold text-slate-900"><ListOrdered className="h-4 w-4 text-blue-600" aria-hidden="true" />None of these work, put me in the queue</span>
                    <span className="mt-0.5 block text-xs text-slate-500">Staff see the queue and offer you a time.</span>
                  </span>
                </label>
                {flow.joinQueue && (
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <SelectField label="When are you usually free?" required value={flow.availability} onChange={(availability) => update({ availability })} options={AVAILABILITY_OPTIONS} placeholder="Choose" />
                    <TextField label="Anything else" placeholder="e.g. not on Fridays" value={flow.availabilityNote} maxLength={120} onChange={(event) => update({ availabilityNote: event.target.value })} />
                  </div>
                )}
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <SelectField
                label={isCv ? 'What is the CV for?' : 'Why are you doing this mock interview?'}
                required
                value={flow.purpose}
                onChange={(purpose) => update({ purpose: purpose as InterviewPurpose })}
                options={isCv ? [{ value: 'upcoming_interview', label: 'A specific job or internship' }, { value: 'practice', label: 'Getting it ready in general' }] : PURPOSE_OPTIONS}
                placeholder="Choose one"
              />
              {flow.purpose === 'upcoming_interview' && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <TextField label="Company" placeholder="e.g. Grab" value={flow.company} maxLength={120} onChange={(event) => update({ company: event.target.value })} />
                  <TextField label="Role" placeholder="e.g. Data Analyst Intern" value={flow.role} maxLength={120} onChange={(event) => update({ role: event.target.value })} />
                  {!isCv && <TextField label="Interview date (if you know it)" type="date" min={todayInputValue(0)} value={flow.interviewDate} onChange={(event) => update({ interviewDate: event.target.value })} />}
                </div>
              )}
              {isCv ? (
                <SelectField label="What should the review focus on?" value={flow.focus} onChange={(focus) => update({ focus })} options={CV_FOCUS_OPTIONS} placeholder="Anything (optional)" />
              ) : (
                <>
                  <SelectField
                    label="Type of interview"
                    required
                    value={flow.interviewType}
                    onChange={(interviewType) => update({ interviewType })}
                    options={INTERVIEW_TYPES.map((item) => ({ value: item.value, label: item.value }))}
                    placeholder="Choose a type"
                    hint={INTERVIEW_TYPES.find((item) => item.value === flow.interviewType)?.hint}
                  />
                  <SelectField
                    label="Share your CV with the interviewer?"
                    value={hasCv ? flow.shareCv : 'no'}
                    onChange={(value) => update({ shareCv: value as 'yes' | 'no' })}
                    options={hasCv ? [{ value: 'yes', label: `Yes, share ${studentProfile.cvFileName}` }, { value: 'no', label: "No, don't share it" }] : [{ value: 'no', label: 'No CV on your profile yet' }]}
                  />
                </>
              )}
              <div className="ui-field">
                <label className="ui-field__label" htmlFor="support-notes">Notes for the {isCv || flow.provider === 'staff' ? 'advisor' : 'interviewer'}</label>
                <textarea
                  id="support-notes"
                  rows={3}
                  maxLength={1000}
                  value={flow.notes}
                  onChange={(event) => update({ notes: event.target.value })}
                  placeholder={isCv ? 'e.g. I am applying for data roles and not sure my projects stand out.' : 'e.g. Please ask me two SQL questions and one teamwork question.'}
                  className="ui-field__control resize-y"
                />
              </div>
            </>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <section className="rounded-2xl border border-slate-200 p-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-slate-900">About you</h2>
                  <button type="button" className="text-xs font-semibold text-blue-700 hover:underline" onClick={() => navigate('profile')}>Edit in My Profile</button>
                </div>
                <div className="mt-1 divide-y divide-slate-100">
                  <SummaryRow icon={<UserRound className="h-4 w-4" />} label="Name" value={user.name} />
                  <SummaryRow icon={<Mail className="h-4 w-4" />} label="Email" value={user.email} />
                  <SummaryRow icon={<GraduationCap className="h-4 w-4" />} label="Programme" value={programme} />
                  <SummaryRow icon={<MapPin className="h-4 w-4" />} label="Location" value={location || <span className="text-slate-400">Not set on your profile</span>} />
                </div>
              </section>
              <section className="rounded-2xl border border-slate-200 p-4">
                <h2 className="text-sm font-bold text-slate-900">Session</h2>
                <div className="mt-1 divide-y divide-slate-100">
                  <SummaryRow
                    icon={<Users className="h-4 w-4" />}
                    label="With"
                    value={flow.provider === 'peer' && flow.peer
                      ? <span className="inline-flex items-center gap-2"><Avatar person={flow.peer} size="sm" />{flow.peer.name}</span>
                      : flow.slot ? `${flow.slot.staffName}, Career Centre` : 'Career Centre staff'}
                  />
                  <SummaryRow
                    icon={<CalendarCheck2 className="h-4 w-4" />}
                    label="When"
                    value={flow.provider === 'peer'
                      ? `${formatDateTime(toIsoFromLocal(flow.day, flow.time))} (proposed)`
                      : flow.joinQueue ? `Queue · free ${[flow.availability, flow.availabilityNote.trim()].filter(Boolean).join(', ').toLowerCase()}`
                        : flow.slot ? `${formatDateTime(flow.slot.startsAt)} · ${flow.slot.durationMinutes} min · ${flow.slot.location}` : ''}
                  />
                  <SummaryRow
                    icon={<ClipboardList className="h-4 w-4" />}
                    label="Details"
                    value={[
                      flow.purpose === 'upcoming_interview' ? [flow.role, flow.company].filter(Boolean).join(' at ') : 'Practice',
                      flow.interviewType && `${flow.interviewType} interview`,
                      flow.focus,
                    ].filter(Boolean).join(' · ')}
                  />
                  <SummaryRow
                    icon={<FileText className="h-4 w-4" />}
                    label="CV"
                    value={isCv || (hasCv && flow.shareCv === 'yes') ? studentProfile.cvFileName : 'Not shared'}
                  />
                </div>
              </section>
              {submitError && <p role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{submitError}</p>}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-slate-100 bg-slate-50/60 px-6 py-4">
          <Button variant="ghost" onClick={() => (step === 0 ? setFlow(null) : setStep(step - 1))}>
            <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {step === 0 ? 'Cancel' : 'Back'}
          </Button>
          {step < steps.length - 1 ? (
            <Button disabled={!stepValid} onClick={() => setStep(step + 1)}>
              Continue <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          ) : (
            <Button loading={submitting} onClick={() => void submit()}>
              {flow.provider === 'staff' && flow.joinQueue ? 'Join the queue' : 'Send request'}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
};

export default CareerSupportPage;
