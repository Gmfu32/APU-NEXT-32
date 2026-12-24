import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../../components/common/DemoTag';
import { Search } from 'lucide-react';
import { apiRequest } from '../../../services/apiClient';
import { DASHBOARD_OVERVIEW_KEY, getCachedPageData, setCachedPageData } from '../../../services/pageDataCache';
import { Button, StatePanel } from '../../../components/common/ui';
import { DashboardOverview, shortProgramme } from '../dashboard/model';
import { StudentPanel } from '../dashboard/StudentPanel';

const plural = (count: number, word: string) => `${count} ${count === 1 ? word : `${word}s`}`;

/** Every student in one list, filtered as you type. A row opens the student's summary. */
export const StudentsDirectoryPage: React.FC<{ onOpenStudent: (id: string) => void }> = ({ onOpenStudent }) => {
  // Shares the dashboard's last overview, so the list shows at once and refreshes behind it.
  const [data, setData] = useState<DashboardOverview | null>(() => getCachedPageData<{ overview: DashboardOverview }>(DASHBOARD_OVERVIEW_KEY)?.overview ?? null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(() => !getCachedPageData(DASHBOARD_OVERVIEW_KEY));
  const [query, setQuery] = useState('');
  const [openStudentId, setOpenStudentId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!getCachedPageData(DASHBOARD_OVERVIEW_KEY)) setLoading(true);
    try {
      const { data: overview } = await apiRequest<DashboardOverview>('/admin/dashboard/overview');
      setCachedPageData(DASHBOARD_OVERVIEW_KEY, { overview, at: new Date() });
      setData(overview);
      setError('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The student list could not load');
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const bookingCounts = useMemo(() => {
    const counts = new Map<string, { cv: number; mock: number }>();
    (data?.bookings || []).forEach((item) => {
      [item.studentId, item.recipientId].filter(Boolean).forEach((id) => {
        const entry = counts.get(id!) || { cv: 0, mock: 0 };
        if (item.kind === 'cv_review') entry.cv += 1; else entry.mock += 1;
        counts.set(id!, entry);
      });
    });
    return counts;
  }, [data]);

  const rows = useMemo(() => {
    if (!data) return [];
    const needle = query.trim().toLowerCase();
    return data.students
      .filter((student) => !needle || [student.name, student.email, student.id, student.programme, student.homeCountry, ...student.preferredLocations, ...student.skills]
        .some((value) => (value || '').toLowerCase().includes(needle)))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [data, query]);

  if (loading && !data) return <StatePanel kind="loading" title="Loading students" description="Fetching every student account and its matches." />;
  if (error && !data) return <StatePanel kind="error" title="The student list could not load" description={error} action={<Button onClick={() => void load()}>Try again</Button>} />;
  if (!data) return null;
  const openStudent = openStudentId ? data.students.find((item) => item.id === openStudentId) : null;

  return <section className="mx-auto max-w-6xl space-y-4">
    <header>
      <h1 className="text-2xl font-bold text-slate-900">Students</h1>
      <p className="mt-1 text-sm text-slate-500">{rows.length === data.students.length ? plural(data.students.length, 'student') : `${rows.length} of ${data.students.length} students`}. Click a student to see their profile.</p>
    </header>
    <div className="rounded-2xl border border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-5 py-4">
        <label className="relative block"><Search size={16} className="absolute left-3 top-3 text-slate-400" aria-hidden="true" /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name, email, programme, country, city or skill" aria-label="Search students" className="h-10 w-full rounded-lg border border-slate-300 pl-9 pr-3 text-sm outline-none focus:border-blue-500" /></label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="text-xs text-slate-500"><tr className="border-b border-slate-100"><th className="px-5 py-2.5 font-medium">Student</th><th className="px-3 py-2.5 font-medium">Programme</th><th className="px-3 py-2.5 font-medium">Home country</th><th className="px-3 py-2.5 text-right font-medium">Matches</th><th className="px-3 py-2.5 text-right font-medium">Applications</th><th className="px-3 py-2.5 text-right font-medium">CV reviews</th><th className="px-5 py-2.5 text-right font-medium">Mock interviews</th></tr></thead>
          <tbody>
            {rows.map((student) => {
              const counts = bookingCounts.get(student.id) || { cv: 0, mock: 0 };
              return <tr key={student.id} onClick={() => setOpenStudentId(student.id)} className="cursor-pointer border-b border-slate-100 last:border-0 hover:bg-slate-50">
                <td className="px-5 py-3"><button type="button" onClick={(event) => { event.stopPropagation(); setOpenStudentId(student.id); }} className="text-left"><span className="block font-medium text-slate-900">{student.name}<DemoTag show={student.isDemo} /></span><span className="block text-xs text-slate-500">{student.email}</span></button></td>
                <td className="px-3 py-3 text-slate-700">{shortProgramme(student.programme)}</td>
                <td className="px-3 py-3 text-slate-700">{student.homeCountry || <span className="text-slate-400">Not set</span>}</td>
                <td className="px-3 py-3 text-right tabular-nums text-slate-900">{student.matchCount}</td>
                <td className="px-3 py-3 text-right tabular-nums text-slate-900">{student.applicationCount}</td>
                <td className="px-3 py-3 text-right tabular-nums text-slate-900">{counts.cv}</td>
                <td className="px-5 py-3 text-right tabular-nums text-slate-900">{counts.mock}</td>
              </tr>;
            })}
            {rows.length === 0 && <tr><td colSpan={7} className="px-5 py-8 text-center text-sm text-slate-500">{query ? `No student matches "${query}".` : 'No students yet.'}</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
    {data.hasSampleData && <p className="pt-2 text-center text-xs text-slate-400">Sample data</p>}
    {openStudent && <StudentPanel student={openStudent} bookings={data.bookings} onClose={() => setOpenStudentId(null)} onOpenFull={() => { setOpenStudentId(null); onOpenStudent(openStudent.id); }} />}
  </section>;
};
