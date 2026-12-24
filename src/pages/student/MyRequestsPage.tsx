import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Filter, Inbox, Plus, Send } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Button, StatePanel } from '../../components/common/ui';
import { BookingCard } from '../../components/careerSupport/BookingCard';
import { EmptyState, Segmented, SelectField } from '../../components/careerSupport/SupportUi';
import { BookingActionPayload, SupportBooking, careerSupportApi } from '../../services/careerSupportService';

type Tab = 'sent' | 'received';
type View = 'all' | 'action' | 'upcoming' | 'past';

const VIEW_OPTIONS = [
  { value: 'all', label: 'All requests' },
  { value: 'action', label: 'Needs your answer' },
  { value: 'upcoming', label: 'Open and upcoming' },
  { value: 'past', label: 'Done, declined or cancelled' },
];

const inView = (booking: SupportBooking, view: View) => {
  if (view === 'action') return booking.actions.includes('accept') || booking.actions.includes('complete');
  if (view === 'upcoming') return ['queued', 'pending', 'rescheduled', 'accepted'].includes(booking.status);
  if (view === 'past') return ['completed', 'rejected', 'cancelled'].includes(booking.status);
  return true;
};

export const MyRequestsPage: React.FC = () => {
  const { navigate, showToast } = useApp();
  const [tab, setTab] = useState<Tab>('sent');
  const [view, setView] = useState<View>('all');
  const [data, setData] = useState<{ sent: SupportBooking[]; received: SupportBooking[] } | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(() => {
    setError('');
    careerSupportApi.myBookings()
      .then((result) => {
        setData(result);
        setTab((current) => (current === 'sent' && result.sent.length === 0 && result.received.length > 0 ? 'received' : current));
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(load, [load]);

  const replace = (updated: SupportBooking) => setData((current) => current && ({
    sent: current.sent.map((item) => (item.id === updated.id ? updated : item)),
    received: current.received.map((item) => (item.id === updated.id ? updated : item)),
  }));

  const act = async (booking: SupportBooking, payload: BookingActionPayload) => {
    const updated = await careerSupportApi.act(booking.id, payload);
    replace(updated);
    showToast({ accept: 'Confirmed.', reschedule: 'New time sent.', reject: 'Request declined.', cancel: 'Request cancelled.', complete: 'Marked as done.' }[payload.action]);
  };

  const list = useMemo(() => (data ? data[tab].filter((item) => inView(item, view)) : []), [data, tab, view]);

  if (error) return <div className="mx-auto max-w-4xl py-8"><StatePanel kind="error" title="Your requests could not load" description={error} action={<Button onClick={load}>Try again</Button>} /></div>;
  if (!data) return <div className="mx-auto max-w-4xl py-8"><StatePanel kind="loading" title="Loading your requests" description="Fetching CV reviews and mock interviews." /></div>;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[.16em] text-blue-700">Career Guidance</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">My Requests</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Requests you sent to the Career Centre or other students, and mock interview requests other students sent you.</p>
        </div>
        <Button onClick={() => navigate('career-guidance-support')}><Plus className="h-4 w-4" aria-hidden="true" />New request</Button>
      </header>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <Segmented<Tab>
          label="Request direction"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'sent', label: 'Sent', count: data.sent.length },
            { value: 'received', label: 'Received', count: data.received.length },
          ]}
        />
        <SelectField label="Show" value={view} onChange={(value) => setView(value as View)} options={VIEW_OPTIONS} icon={<Filter className="h-4 w-4" />} className="w-60" />
      </div>

      <div role="tabpanel" className="space-y-4">
        {list.map((booking) => <BookingCard key={booking.id} booking={booking} onAct={(payload) => act(booking, payload)} />)}
        {list.length === 0 && (
          data[tab].length > 0 ? (
            <EmptyState icon={<Filter className="h-6 w-6" aria-hidden="true" />} title="Nothing in this view" description="Try another filter to see the rest of your requests." action={<Button variant="secondary" onClick={() => setView('all')}>Show all</Button>} />
          ) : tab === 'sent' ? (
            <EmptyState
              icon={<Send className="h-6 w-6" aria-hidden="true" />}
              title="You haven't sent any requests yet"
              description="Book a CV review with the Career Centre, or a mock interview with staff or another student."
              action={<Button onClick={() => navigate('career-guidance-support')}>Go to Career Support</Button>}
            />
          ) : (
            <EmptyState
              icon={<Inbox className="h-6 w-6" aria-hidden="true" />}
              title="No requests from other students yet"
              description="When a student asks you to run a mock interview, it shows up here so you can accept, decline or propose another time."
            />
          )
        )}
      </div>
    </div>
  );
};

export default MyRequestsPage;
