import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ExternalLink, Search } from 'lucide-react';
import { useApp } from '../../../context/AppContext';
import { apiRequest } from '../../../services/apiClient';
import { ADMIN_EMPLOYERS_KEY, getCachedPageData, setCachedPageData } from '../../../services/pageDataCache';
import { Button, StatePanel } from '../../../components/common/ui';
import { DemoTag } from '../../../components/common/DemoTag';
import { Opportunity } from '../../../types';

type CompanyStatus = 'Pending' | 'Approved' | 'Rejected';
type CompanyRecord = {
  id: string; companyName: string; email: string; isDemo?: boolean; approvalStatus: CompanyStatus; createdAt: string;
  profile: { companyName?: string; employerCount?: number; location?: string; website?: string; description?: string };
  listings: Opportunity[];
};

const FILTERS: Array<'All' | CompanyStatus> = ['All', 'Pending', 'Approved', 'Rejected'];
const tone = (status?: string) => status === 'Approved' ? 'bg-emerald-50 text-emerald-700' : status === 'Rejected' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800';
const plural = (count: number, word: string, many = `${word}s`) => `${count} ${count === 1 ? word : many}`;

/**
 * Every company in one place: approve or reject a company's sign-up, filter by status,
 * search, and review each company's listings. This page replaces the older Company
 * Approvals page, so it keeps everything that page had.
 */
export const CompaniesDirectoryPage: React.FC<{ onOpenCompany: (id: string) => void; onOpenVacancy: (id: string) => void }> = ({ onOpenCompany, onOpenVacancy }) => {
  const { showToast } = useApp();
  // Show the last loaded list at once when coming back, then refresh it behind the page.
  const [companies, setCompanies] = useState<CompanyRecord[] | null>(() => getCachedPageData<CompanyRecord[]>(ADMIN_EMPLOYERS_KEY));
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(() => !getCachedPageData(ADMIN_EMPLOYERS_KEY));
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<'All' | CompanyStatus>('All');

  const load = useCallback(async () => {
    if (!getCachedPageData(ADMIN_EMPLOYERS_KEY)) setLoading(true);
    try {
      const { data } = await apiRequest<CompanyRecord[]>('/admin/employers');
      setCachedPageData(ADMIN_EMPLOYERS_KEY, data);
      setCompanies(data);
      setError('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The company list could not load');
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  // Keep approvals and rejections made here in the saved copy too.
  useEffect(() => { if (companies) setCachedPageData(ADMIN_EMPLOYERS_KEY, companies); }, [companies]);

  const decideCompany = async (company: CompanyRecord, decision: 'approve' | 'reject') => {
    try {
      await apiRequest(`/admin/employers/${company.id}/decision`, { method: 'PUT', body: JSON.stringify({ decision }) });
      setCompanies((current) => (current || []).map((item) => item.id === company.id ? { ...item, approvalStatus: decision === 'approve' ? 'Approved' : 'Rejected' } : item));
      showToast(decision === 'approve' ? `${company.companyName} approved.` : `${company.companyName} rejected.`);
    } catch (reason) { showToast(`Could not update company approval: ${reason instanceof Error ? reason.message : 'API error'}`); }
  };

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
      .filter((company) => filter === 'All' || company.approvalStatus === filter)
      .filter((company) => !needle || [company.companyName, company.email, company.profile.location || '', company.approvalStatus, ...company.listings.map((listing) => listing.title)]
        .some((value) => value.toLowerCase().includes(needle)))
      // Companies waiting for a decision come first, then by name.
      .sort((a, b) => Number(b.approvalStatus === 'Pending') - Number(a.approvalStatus === 'Pending') || a.companyName.localeCompare(b.companyName));
  }, [companies, query, filter]);

  if (loading && !companies) return <StatePanel kind="loading" title="Loading companies" description="Fetching every company account and its listings." />;
  if (error && !companies) return <StatePanel kind="error" title="The company list could not load" description={error} action={<Button onClick={() => void load()}>Try again</Button>} />;
  if (!companies) return null;
  const listingCount = companies.reduce((sum, company) => sum + company.listings.length, 0);
  const pendingCount = companies.filter((company) => company.approvalStatus === 'Pending').length;
  const countFor = (status: 'All' | CompanyStatus) => status === 'All' ? companies.length : companies.filter((company) => company.approvalStatus === status).length;

  return <section className="mx-auto max-w-5xl space-y-4">
    <header>
      <h1 className="text-2xl font-bold text-slate-900">Companies</h1>
      <p className="mt-1 text-sm text-slate-500">{plural(companies.length, 'company', 'companies')}, {plural(listingCount, 'listing')} in all{pendingCount ? `, ${pendingCount} waiting for approval` : ''}. Approving a company lets it sign in; each listing still needs its own decision.</p>
    </header>
    <div className="flex flex-wrap items-center gap-2">
      {FILTERS.map((status) => <button key={status} type="button" onClick={() => setFilter(status)} aria-pressed={filter === status} className={`rounded-full px-3 py-1.5 text-xs font-bold ${filter === status ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{status} {countFor(status)}</button>)}
    </div>
    <label className="relative block"><Search size={16} className="absolute left-3 top-3 text-slate-400" aria-hidden="true" /><input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by company, email, city, status or listing title" aria-label="Search companies" className="h-10 w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm outline-none focus:border-blue-500" /></label>
    <p className="text-xs text-slate-500">{rows.length === companies.length ? 'Showing every company.' : `Showing ${rows.length} of ${companies.length} companies.`}</p>
    <div className="space-y-3">
      {rows.map((company) => <article key={company.id} className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2"><button type="button" onClick={() => onOpenCompany(company.id)} className="font-semibold text-slate-900 hover:text-blue-700 hover:underline">{company.companyName}</button><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${tone(company.approvalStatus)}`}>{company.approvalStatus}</span><DemoTag show={company.isDemo} className="" /></div>
            <p className="mt-1 text-sm text-slate-500">{company.email} · {company.profile.location || 'Location not set'}{company.profile.employerCount ? ` · ${company.profile.employerCount} employees` : ''} · Signed up {new Date(company.createdAt).toLocaleDateString()}</p>
            <p className="mt-2 text-sm text-slate-700">{company.profile.description || 'No company description provided.'}</p>
            {company.profile.website && <a href={company.profile.website} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-sm font-semibold text-blue-700 hover:underline">{company.profile.website}<ExternalLink size={13} /></a>}
          </div>
          <div className="flex shrink-0 flex-col items-end gap-2">
            {company.approvalStatus === 'Pending' && <div className="flex gap-2"><button type="button" onClick={() => void decideCompany(company, 'reject')} className="rounded-lg border border-red-200 px-3 py-2 text-xs font-bold text-red-700">Reject</button><button type="button" onClick={() => void decideCompany(company, 'approve')} className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white">Approve</button></div>}
            <span className="text-sm tabular-nums text-slate-500">{plural(company.listings.length, 'listing')}</span>
          </div>
        </div>
        {company.listings.length > 0 && <div className="mt-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Listings</p>
          <ul className="mt-1.5 divide-y divide-slate-100 rounded-xl border border-slate-100">
            {company.listings.map((listing) => <li key={listing.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5">
              <div className="min-w-0"><button type="button" onClick={() => onOpenVacancy(listing.id)} className="text-left text-sm font-medium text-slate-900 hover:text-blue-700 hover:underline">{listing.title}</button><p className="text-xs text-slate-500">{listing.location}{listing.internshipStartDate ? ` · ${listing.internshipStartDate}${listing.internshipEndDate ? ` to ${listing.internshipEndDate}` : ''}` : ''}</p></div>
              <div className="flex items-center gap-2">
                <span className={`rounded-full px-2 py-1 text-[10px] font-semibold ${tone(listing.approvalStatus)}`}>{listing.approvalStatus || 'Pending Review'}</span>
                <DemoTag show={listing.isDemoListing} className="" />
                {listing.approvalStatus === 'Pending Review' && <><button type="button" onClick={() => void decideListing(listing.id, 'reject')} className="rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-semibold text-red-700">Reject</button><button type="button" onClick={() => void decideListing(listing.id, 'approve')} className="rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-semibold text-white">Approve</button></>}
              </div>
            </li>)}
          </ul>
        </div>}
      </article>)}
      {rows.length === 0 && <p className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">{companies.length === 0 ? 'No company accounts registered yet.' : query ? `No company matches "${query}".` : `No ${filter.toLowerCase()} companies.`}</p>}
    </div>
  </section>;
};
