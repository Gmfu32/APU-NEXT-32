import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../../components/common/DemoTag';
import { Search } from 'lucide-react';
import { useApp } from '../../../context/AppContext';
import { apiRequest } from '../../../services/apiClient';
import { Button, StatePanel } from '../../../components/common/ui';
import { Opportunity } from '../../../types';

type CompanyRecord = {
  id: string; companyName: string; email: string; isDemo?: boolean; approvalStatus: 'Pending' | 'Approved' | 'Rejected'; createdAt: string;
  profile: { companyName?: string; employerCount?: number; location?: string; website?: string; description?: string };
  listings: Opportunity[];
};

const tone = (status?: string) => status === 'Approved' ? 'bg-emerald-50 text-emerald-700' : status === 'Rejected' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800';
const plural = (count: number, word: string) => `${count} ${count === 1 ? word : `${word}s`}`;

/** Every company and its listings in one list, filtered as you type. */
export const CompaniesDirectoryPage: React.FC<{ onOpenCompany: (id: string) => void; onOpenVacancy: (id: string) => void }> = ({ onOpenCompany, onOpenVacancy }) => {
  const { showToast } = useApp();
  const [companies, setCompanies] = useState<CompanyRecord[] | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await apiRequest<CompanyRecord[]>('/admin/employers');
      setCompanies(data);
      setError('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The company list could not load');
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const decideListing = async (id: string, decision: 'approve' | 'reject') => {
    try {
      const { data } = await apiRequest<{ opportunity: Opportunity; matches: Array<{ studentId: string }> }>(`/admin/opportunities/${encodeURIComponent(id)}/decision`, { method: 'PUT', body: JSON.stringify({ decision }) });
      setCompanies((current) => (current || []).map((company) => ({ ...company, listings: company.listings.map((listing) => listing.id === id ? data.opportunity : listing) })));
      showToast(decision === 'approve' ? `Approved listing. ${data.matches.length} student profile(s) met the match threshold.` : 'Employer listing rejected.');
    } catch (reason) { showToast(`Could not review listing: ${reason instanceof Error ? reason.message : 'API error'}`); }
  };

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (companies || [])
      .filter((company) => !needle || [company.companyName, company.email, company.profile.location || '', company.approvalStatus, ...company.listings.map((listing) => listing.title)]
        .some((value) => value.toLowerCase().includes(needle)))
      .sort((a, b) => a.companyName.localeCompare(b.companyName));
  }, [companies, query]);

  if (loading && !companies) return <StatePanel kind="loading" title="Loading companies" description="Fetching every company account and its listings." />;
  if (error && !companies) return <StatePanel kind="error" title="The company list could not load" description={error} action={<Button onClick={() => void load()}>Try again</Button>} />;
  if (!companies) return null;
  const listingCount = companies.reduce((sum, company) => sum + company.listings.length, 0);

  return <section className="mx-auto max-w-5xl space-y-4">
    <header>
      <h1 className="text-2xl font-bold text-slate-900">Companies</h1>
      <p className="mt-1 text-sm text-slate-500">{rows.length === companies.length ? `${companies.length} ${companies.length === 1 ? 'company' : 'companies'}` : `${rows.length} of ${companies.length} companies`}, {plural(listingCount, 'listing')} in all. Click a company or a listing to see its details.</p>
    </header>
    <label className="relative block"><Search size={16} className="absolute left-3 top-3 text-slate-400" aria-hidden="true" /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by company, email, city, status or listing title" aria-label="Search companies" className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm outline-none focus:border-blue-500" /></label>
    <div className="space-y-3">
      {rows.map((company) => <article key={company.id} className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2"><button type="button" onClick={() => onOpenCompany(company.id)} className="font-semibold text-slate-900 hover:text-blue-700 hover:underline">{company.companyName}</button><DemoTag show={company.isDemo} /><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${tone(company.approvalStatus)}`}>{company.approvalStatus}</span></div>
            <p className="mt-1 text-sm text-slate-500">{company.email} · {company.profile.location || 'Location not set'}{company.profile.employerCount ? ` · ${company.profile.employerCount} employees` : ''}</p>
          </div>
          <span className="text-sm tabular-nums text-slate-500">{plural(company.listings.length, 'listing')}</span>
        </div>
        {company.listings.length > 0 && <ul className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-100">
          {company.listings.map((listing) => <li key={listing.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5">
            <div className="min-w-0"><button type="button" onClick={() => onOpenVacancy(listing.id)} className="text-left text-sm font-medium text-slate-900 hover:text-blue-700 hover:underline">{listing.title}</button><DemoTag show={listing.isDemoListing} /><p className="text-xs text-slate-500">{listing.location}</p></div>
            <div className="flex items-center gap-2">
              <span className={`rounded-full px-2 py-1 text-[10px] font-semibold ${tone(listing.approvalStatus)}`}>{listing.approvalStatus || 'Pending Review'}</span>
              {listing.approvalStatus === 'Pending Review' && <><button type="button" onClick={() => void decideListing(listing.id, 'reject')} className="rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-semibold text-red-700">Reject</button><button type="button" onClick={() => void decideListing(listing.id, 'approve')} className="rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-semibold text-white">Approve</button></>}
            </div>
          </li>)}
        </ul>}
      </article>)}
      {rows.length === 0 && <p className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">{query ? `No company matches "${query}".` : 'No company accounts registered yet.'}</p>}
    </div>
  </section>;
};
