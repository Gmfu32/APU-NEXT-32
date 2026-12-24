import React, { useEffect } from 'react';
import { DemoTag } from '../../../components/common/DemoTag';
import { createPortal } from 'react-dom';
import { ArrowUpRight, FileText, MapPin, MessagesSquare, X } from 'lucide-react';
import { DashboardBooking, DashboardStudent, shortProgramme } from './model';

const stageTone: Record<string, string> = {
  Waiting: 'bg-amber-50 text-amber-800',
  Confirmed: 'bg-blue-50 text-blue-800',
  Done: 'bg-emerald-50 text-emerald-800',
  Closed: 'bg-slate-100 text-slate-600',
};

const when = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'No time yet';

const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase();

export const StudentPanel: React.FC<{ student: DashboardStudent; bookings: DashboardBooking[]; onClose: () => void; onOpenFull: () => void }> = ({ student, bookings, onClose, onOpenFull }) => {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const mine = bookings.filter((item) => item.studentId === student.id || item.recipientId === student.id).sort((a, b) => (b.createdAt || '').localeCompare(a.createdAt || ''));
  const cv = mine.filter((item) => item.kind === 'cv_review');
  const mock = mine.filter((item) => item.kind === 'mock_interview');

  return createPortal(<div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-labelledby="student-panel-title">
    <button type="button" aria-label="Close student profile" onClick={onClose} className="absolute inset-0 bg-slate-900/30" />
    <aside className="relative flex h-full w-full max-w-md flex-col overflow-y-auto bg-white shadow-xl">
      <header className="sticky top-0 z-10 flex items-start gap-3 border-b border-slate-200 bg-white px-5 py-4">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-slate-900 text-sm font-semibold text-white">{initials(student.name) || '?'}</span>
        <div className="min-w-0 flex-1">
          <h2 id="student-panel-title" className="truncate text-lg font-bold text-slate-900">{student.name}<DemoTag show={student.isDemo} /></h2>
          <p className="truncate text-sm text-slate-500">{student.email}</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close" className="grid h-8 w-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
      </header>

      <div className="space-y-6 px-5 py-5">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
          <div className="col-span-2"><dt className="text-slate-500">Programme</dt><dd className="font-medium text-slate-900">{shortProgramme(student.programme)}</dd></div>
          <div><dt className="text-slate-500">Year</dt><dd className="font-medium text-slate-900">{student.yearOfStudy || 'Not set'}</dd></div>
          <div><dt className="text-slate-500">Home country</dt><dd className="font-medium text-slate-900">{student.homeCountry || 'Not set'}</dd></div>
          <div><dt className="text-slate-500">CV on profile</dt><dd className="font-medium text-slate-900">{student.hasCv ? 'Yes' : 'Not uploaded'}</dd></div>
          <div><dt className="text-slate-500">Applications</dt><dd className="font-medium tabular-nums text-slate-900">{student.applicationCount}</dd></div>
          {student.preferredLocations.length > 0 && <div className="col-span-2"><dt className="text-slate-500">Wants to work in</dt><dd className="mt-1 flex flex-wrap gap-1.5">{student.preferredLocations.map((place) => <span key={place} className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-700"><MapPin size={11} />{place}</span>)}</dd></div>}
          {student.skills.length > 0 && <div className="col-span-2"><dt className="text-slate-500">Skills</dt><dd className="mt-1 flex flex-wrap gap-1.5">{student.skills.map((skill) => <span key={skill} className="rounded-md border border-slate-200 px-2 py-0.5 text-xs text-slate-700">{skill}</span>)}</dd></div>}
        </dl>

        <section>
          <div className="flex items-baseline justify-between"><h3 className="font-semibold text-slate-900">Opportunities that match</h3><span className="text-sm tabular-nums text-slate-500">{student.matchCount}</span></div>
          {!student.openToMatches && <p className="mt-1 text-xs text-amber-700">This student has turned matching off.</p>}
          <ul className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
            {student.matches.map((match) => <li key={match.opportunityId} className="flex items-center gap-3 px-3 py-2.5">
              <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium text-slate-900">{match.title}</p><p className="truncate text-xs text-slate-500">{match.company}{match.response ? ` · ${match.response}` : ''}</p></div>
              <span className="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-semibold tabular-nums text-blue-800">{match.score}</span>
            </li>)}
            {student.matches.length === 0 && <li className="px-3 py-3 text-sm text-slate-500">No listing scores 80 or higher for this student yet.</li>}
          </ul>
        </section>

        {[{ title: 'CV reviews', icon: FileText, items: cv }, { title: 'Mock interviews', icon: MessagesSquare, items: mock }].map(({ title, icon: Icon, items }) => <section key={title}>
          <div className="flex items-baseline justify-between"><h3 className="flex items-center gap-2 font-semibold text-slate-900"><Icon size={16} className="text-slate-400" />{title}</h3><span className="text-sm tabular-nums text-slate-500">{items.length}</span></div>
          <ul className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
            {items.map((item) => <li key={item.id} className="flex items-center gap-3 px-3 py-2.5">
              <div className="min-w-0 flex-1"><p className="text-sm text-slate-900">{when(item.scheduledAt)}</p><p className="text-xs text-slate-500">{item.provider === 'peer' ? (item.recipientId === student.id ? 'Asked by another student' : 'With another student') : 'With Career Centre staff'}{item.interviewType ? ` · ${item.interviewType}` : ''}</p></div>
              <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${stageTone[item.stage]}`}>{item.stage}</span><DemoTag show={item.isDemo} className="" />
            </li>)}
            {items.length === 0 && <li className="px-3 py-3 text-sm text-slate-500">No requests.</li>}
          </ul>
        </section>)}
      </div>

      <footer className="mt-auto border-t border-slate-200 px-5 py-4">
        <button type="button" onClick={onOpenFull} className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700 hover:text-blue-900">Open full profile<ArrowUpRight size={15} /></button>
      </footer>
    </aside>
  </div>, document.body);
};
