import React from 'react';
import { ChevronDown, ExternalLink, MapPin } from 'lucide-react';

export interface DiscoveryDetail {
  label: string;
  value?: string | null;
}

interface DiscoveryResultCardProps {
  title: string;
  company: string;
  location: string;
  skills?: string[];
  deadline?: string | null;
  source: string;
  sourceDomain?: string;
  originalUrl?: string;
  description?: string;
  linkVerified?: boolean | null;
  possibleDuplicate?: boolean;
  mayNotBeInternship?: boolean;
  alreadyImported?: boolean;
  importing?: boolean;
  pageType?: string | null;
  postedDate?: string | null;
  freshnessBadge?: 'Fresh' | 'Older' | null;
  relevanceScore?: number | null;
  confidence?: number | null;
  warning?: string | null;
  isExpired?: boolean;
  isInternship?: boolean;
  importDisabled?: boolean;
  addAnyway?: boolean;
  onImport: () => void;
  details: DiscoveryDetail[];
}

const validHttpUrl = (value: string) => /^https?:\/\//i.test(value);

export const DiscoveryResultCard: React.FC<DiscoveryResultCardProps> = ({
  alreadyImported = false,
  addAnyway = false,
  company,
  confidence,
  deadline,
  description,
  details,
  importing = false,
  importDisabled = false,
  isExpired = false,
  isInternship = true,
  linkVerified = null,
  location,
  mayNotBeInternship = false,
  onImport,
  originalUrl,
  possibleDuplicate = false,
  pageType,
  postedDate,
  freshnessBadge,
  relevanceScore,
  warning,
  skills = [],
  source,
  sourceDomain,
  title,
}) => (
  <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-slate-300 sm:p-5">
    <div className="flex items-start gap-3">
      <div aria-hidden="true" className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-blue-50 text-sm font-extrabold uppercase text-blue-700">
        {company.trim().charAt(0) || '?'}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-bold leading-snug text-slate-900 sm:text-lg">{title || 'Title not provided'}</h3>
          <span className="rounded-full bg-blue-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-blue-800">{source}</span>
        </div>
        <p className="mt-1 text-sm font-semibold text-slate-700">{company || 'Company not identified'}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1"><MapPin size={13} aria-hidden="true" />{location || 'Location not identified'}</span>
          {deadline && <span><span className="font-semibold text-slate-600">Deadline:</span> {deadline}</span>}
          {postedDate && <span><span className="font-semibold text-slate-600">Posted:</span> {postedDate}</span>}
          {sourceDomain && <span><span className="font-semibold text-slate-600">Source:</span> {sourceDomain}</span>}
        </div>
      </div>
    </div>
    {description && <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600">{description}</p>}
    {skills.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5" aria-label="Skills">
      {skills.map((skill) => <span key={skill} className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-700">{skill}</span>)}
    </div>}
    <div className="mt-3 flex flex-wrap gap-1.5">
      {linkVerified === true && <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-800">Link checked</span>}
      {linkVerified === false && <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-amber-800">Link unverified</span>}
      {possibleDuplicate && <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-amber-800">Possible duplicate</span>}
      {mayNotBeInternship && <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-amber-800">May not be an internship</span>}
      {isExpired && <span className="rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-bold text-red-800">Expired or closed</span>}
      {!isInternship && <span className="rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-bold text-red-800">Not an internship</span>}
      {freshnessBadge && <span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${freshnessBadge === 'Fresh' ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'}`}>{freshnessBadge}</span>}
      {pageType && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-bold text-slate-700">{pageType.replaceAll('_', ' ')}</span>}
      {typeof relevanceScore === 'number' && <span className="rounded-full bg-blue-50 px-2.5 py-1 text-[11px] font-bold text-blue-800">Relevance {Math.round(relevanceScore * 100)}%</span>}
    </div>
    {(warning || typeof confidence === 'number') && <p className="mt-2 text-xs text-amber-800">{warning || `Confidence ${Math.round((confidence || 0) * 100)}%`}</p>}
    <details className="group mt-4 border-t border-slate-100 pt-3">
      <summary className="cursor-pointer list-none text-xs font-bold text-blue-700 marker:hidden">Details <ChevronDown size={14} aria-hidden="true" className="ml-1 inline-block align-middle transition group-open:rotate-180" /></summary>
      <dl className="mt-3 grid gap-x-5 gap-y-3 sm:grid-cols-2">
        {details.filter((detail) => detail.value).map((detail) => <div key={detail.label} className="min-w-0">
          <dt className="text-[10px] font-bold uppercase tracking-wide text-slate-400">{detail.label}</dt>
          <dd className="mt-0.5 whitespace-pre-wrap break-words text-xs leading-5 text-slate-700">{detail.value}</dd>
        </div>)}
        {originalUrl && validHttpUrl(originalUrl) && <div className="min-w-0">
          <dt className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Original page</dt>
          <dd className="mt-0.5 break-all text-xs leading-5"><a href={originalUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-blue-700 hover:underline">Open source page <ExternalLink size={12} /></a></dd>
        </div>}
      </dl>
    </details>
    <div className="mt-4 flex flex-wrap justify-end gap-2">
      {originalUrl && validHttpUrl(originalUrl) && <a href={originalUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50">Original page <ExternalLink size={13} /></a>}
      <button type="button" onClick={onImport} disabled={importing || alreadyImported || importDisabled} className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-bold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">
        {alreadyImported ? 'Already imported' : importing ? 'Importing…' : addAnyway ? 'Add anyway' : 'Import for Review'}
      </button>
    </div>
  </article>
);
