import React, { useEffect, useMemo, useState } from 'react';
import { DemoTag } from '../../components/common/DemoTag';
import { ArrowRight, BriefcaseBusiness, CalendarDays, ClipboardList, Sparkles, UserRound } from 'lucide-react';
import { Badge, Button, Card, StatePanel } from '../../components/common/ui';
import { useApp } from '../../context/AppContext';
import { getStrongMatches } from '../../services/matching';
import { getProfileCompleteness } from '../../services/profileCompleteness';

const DAY_IN_MS = 24 * 60 * 60 * 1000;

const startOfToday = () => {
  const date = new Date();
  date.setHours(0, 0, 0, 0);
  return date.getTime();
};

const calendarDayNumber = (timestamp: number) => {
  const date = new Date(timestamp);
  return Math.floor(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / DAY_IN_MS);
};

const calendarDaysBetween = (later: number, earlier: number) =>
  calendarDayNumber(later) - calendarDayNumber(earlier);

const parseLocalDate = (value?: string) => {
  if (!value) return null;
  const [year, month, day] = value.slice(0, 10).split('-').map(Number);
  if (!year || !month || !day) return null;
  const date = new Date(year, month - 1, day);
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;
  return date.getTime();
};

const formatPlacementDate = (timestamp: number) => new Date(timestamp).toLocaleDateString(undefined, {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

export const StudentDashboard: React.FC = () => {
  const [campusImageFailed, setCampusImageFailed] = useState(false);
  const [today, setToday] = useState(startOfToday);
  const {
    appliedOpportunityMap,
    matchResponses,
    opportunities,
    navigate,
    refreshWorkspaceData,
    studentProfile,
    workspaceDataError,
    workspaceDataStatus,
  } = useApp();
  const allStrongMatches = useMemo(() => getStrongMatches(studentProfile, opportunities), [studentProfile, opportunities]);
  const matches = useMemo(
    () => allStrongMatches.filter(({ opportunity }) => !matchResponses[opportunity.id] && !appliedOpportunityMap[opportunity.id]),
    [allStrongMatches, matchResponses, appliedOpportunityMap],
  );
  const completion = getProfileCompleteness(studentProfile);
  const applicationCount = Object.keys(appliedOpportunityMap).length;
  const placementStart = parseLocalDate(studentProfile.internshipStartDate);
  const placementEnd = parseLocalDate(studentProfile.internshipEndDate);
  const hasPlacementDates = placementStart !== null && placementEnd !== null;
  const invalidPlacementRange = hasPlacementDates && placementStart > placementEnd;
  const placementStatus = !hasPlacementDates
    ? 'missing'
    : invalidPlacementRange
      ? 'invalid'
      : today < placementStart
        ? 'upcoming'
        : today <= placementEnd
          ? today === placementStart ? 'starts-today' : 'active'
          : 'ended';
  const placementWindow = hasPlacementDates && !invalidPlacementRange
    ? `${new Date(placementStart).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })} – ${new Date(placementEnd).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })}`
    : 'Add valid placement dates';
  const daysUntilStart = placementStatus === 'upcoming' && placementStart !== null
    ? calendarDaysBetween(placementStart, today)
    : null;
  const daysUntilEnd = placementStatus === 'active' && placementEnd !== null
    ? calendarDaysBetween(placementEnd, today)
    : null;
  const daysSinceEnd = placementStatus === 'ended' && placementEnd !== null
    ? calendarDaysBetween(today, placementEnd)
    : null;
  const placementProgress = placementStatus === 'active' && placementStart !== null && placementEnd !== null
    ? placementStart === placementEnd
      ? 100
      : Math.min(100, Math.max(0, Math.round((calendarDaysBetween(today, placementStart) / calendarDaysBetween(placementEnd, placementStart)) * 100)))
    : 0;
  const matchingProfileGaps = [
    studentProfile.openToMatches === false ? 'turning on opportunity matching' : null,
    !studentProfile.degree.trim() && !studentProfile.major.trim() ? 'your programme or major' : null,
    !studentProfile.skills.length && !studentProfile.careerInterests.length ? 'relevant skills and career interests' : null,
    !studentProfile.preferredLocations.length ? 'preferred locations' : null,
    !hasPlacementDates || invalidPlacementRange ? 'valid placement availability dates' : null,
  ].filter((gap): gap is string => Boolean(gap));

  useEffect(() => {
    const now = new Date();
    const nextMidnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    const timer = window.setTimeout(
      () => setToday(startOfToday()),
      nextMidnight.getTime() - now.getTime() + 25,
    );
    return () => window.clearTimeout(timer);
  }, [today]);

  const placementBadge = placementStatus === 'active' || placementStatus === 'starts-today'
    ? { label: 'In progress', variant: 'success' as const }
    : placementStatus === 'upcoming'
      ? { label: 'Upcoming', variant: 'brand' as const }
      : placementStatus === 'ended'
        ? { label: 'Ended', variant: 'neutral' as const }
        : placementStatus === 'invalid'
          ? { label: 'Check dates', variant: 'danger' as const }
          : { label: 'Dates needed', variant: 'warning' as const };

  if (workspaceDataStatus !== 'ready') {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <StatePanel
          kind={workspaceDataStatus === 'error' ? 'error' : 'loading'}
          title={workspaceDataStatus === 'error' ? 'Your dashboard could not load' : 'Loading your dashboard'}
          description={workspaceDataStatus === 'error'
            ? workspaceDataError || 'Check your connection and try again.'
            : 'Fetching your profile, opportunities, matches, and application activity.'}
          action={workspaceDataStatus === 'error'
            ? <Button onClick={refreshWorkspaceData}>Try again</Button>
            : undefined}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-8">
      <section className="relative isolate overflow-hidden rounded-2xl bg-gradient-to-br from-[#0D1526] via-[#152c60] to-blue-700 p-6 text-white shadow-sm sm:p-8">
        {!campusImageFailed && (
          <img
            src="/assets/aistudio/Apu_campus_1e9018be.jpg"
            alt=""
            onError={() => setCampusImageFailed(true)}
            className="absolute inset-0 z-0 h-full w-full object-cover object-center"
          />
        )}
        <div className="absolute inset-0 z-10 bg-gradient-to-r from-[#0D1526]/95 via-[#10234b]/85 to-blue-800/65" />
        <div className="relative z-20">
          <p className="text-xs font-semibold uppercase tracking-wide text-blue-200">Student workspace</p>
          <h1 className="mt-2 text-2xl font-bold sm:text-3xl">
            {studentProfile.name ? `Welcome, ${studentProfile.name}` : 'Welcome to your career workspace'}
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-blue-100">
            Keep your profile ready, explore relevant internships, and follow your application progress from one place.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button
              onClick={() => navigate('profile')}
              variant="secondary"
              className="border-white bg-white text-blue-800 hover:bg-blue-50"
            >
              <UserRound className="h-4 w-4" />
              {completion < 100 ? 'Complete profile' : 'Review profile'}
            </Button>
            <Button onClick={() => navigate('opportunities')} variant="outline" className="border-white/40 bg-white/10 text-white hover:bg-white/20">
              Explore opportunities <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </section>

      <section aria-label="Career workspace overview" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-600">Profile readiness</p>
            <UserRound className="h-5 w-5 text-blue-600" aria-hidden="true" />
          </div>
          <p className="mt-3 text-3xl font-bold text-slate-900">
            {completion}<span className="text-base text-slate-400">%</span>
          </p>
          <div
            className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"
            role="progressbar"
            aria-label="Profile completeness"
            aria-valuenow={completion}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div className="h-full rounded-full bg-blue-600 transition-all" style={{ width: `${completion}%` }} />
          </div>
          <button type="button" onClick={() => navigate('profile')} className="mt-3 text-sm font-bold text-blue-700 hover:underline">
            {completion < 100 ? 'Add profile details' : 'Review your profile'}
          </button>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-600">New strong matches</p>
            <Sparkles className="h-5 w-5 text-amber-500" aria-hidden="true" />
          </div>
          <p className="mt-3 text-3xl font-bold text-slate-900">{matches.length}</p>
          <p className="mt-1 text-sm text-slate-500">Not yet passed or applied to</p>
          <button type="button" onClick={() => navigate('opportunities')} className="mt-3 text-sm font-bold text-blue-700 hover:underline">
            Review matches
          </button>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-600">Applications tracked</p>
            <ClipboardList className="h-5 w-5 text-indigo-600" aria-hidden="true" />
          </div>
          <p className="mt-3 text-3xl font-bold text-slate-900">{applicationCount}</p>
          <p className="mt-1 text-sm text-slate-500">Applications started or submitted in APU NEXT</p>
          <button type="button" onClick={() => navigate('my-applications')} className="mt-3 text-sm font-bold text-blue-700 hover:underline">
            View applications
          </button>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-600">Placement window</p>
            <CalendarDays className="h-5 w-5 text-blue-600" aria-hidden="true" />
          </div>
          <p className="mt-3 text-lg font-bold text-slate-900">{placementWindow}</p>
          <p className="mt-1 text-sm text-slate-500">Availability used to refine match relevance</p>
          <button type="button" onClick={() => navigate('profile')} className="mt-3 text-sm font-bold text-blue-700 hover:underline">
            Update dates
          </button>
        </Card>
      </section>

      <Card className="overflow-hidden p-0">
        <div className="p-5 sm:p-6">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CalendarDays className="h-4 w-4 text-blue-600" aria-hidden="true" />
              <p className="text-xs font-bold uppercase tracking-[.15em] text-blue-700">Placement timeline</p>
              <Badge variant={placementBadge.variant}>{placementBadge.label}</Badge>
            </div>
            <h2 className="mt-2 text-xl font-bold text-slate-900">
              {placementStatus === 'upcoming'
                ? `Your placement window opens in ${daysUntilStart} day${daysUntilStart === 1 ? '' : 's'}.`
                : placementStatus === 'starts-today'
                  ? 'Your placement starts today'
                  : placementStatus === 'active'
                    ? daysUntilEnd === 0 ? 'Your placement ends today' : 'Your placement is in progress'
                    : placementStatus === 'ended'
                      ? 'Your placement window has ended'
                      : placementStatus === 'invalid'
                        ? 'Check your placement dates'
                        : 'Add your placement dates'}
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {hasPlacementDates && !invalidPlacementRange
                ? `Opens ${formatPlacementDate(placementStart)} · Closes ${formatPlacementDate(placementEnd)}`
                : placementStatus === 'invalid'
                  ? 'The end date must be on or after the start date.'
                  : 'Add both dates to keep your availability and opportunity matches up to date.'}
            </p>
            {placementStatus === 'active' && (
              <div className="mt-4 max-w-xl">
                <div
                  className="h-2 overflow-hidden rounded-full bg-slate-100"
                  role="progressbar"
                  aria-label="Placement timeline progress"
                  aria-valuenow={placementProgress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuetext={`${placementProgress}% of the placement window elapsed`}
                >
                  <div className="h-full rounded-full bg-blue-600 transition-all" style={{ width: `${placementProgress}%` }} />
                </div>
                <p className="mt-1.5 text-xs text-slate-500">{placementProgress}% of the placement window elapsed</p>
              </div>
            )}
            {placementStatus === 'ended' && (
              <p className="mt-2 text-xs text-slate-500">
                Ended {daysSinceEnd} day{daysSinceEnd === 1 ? '' : 's'} ago. Update the dates if your placement has changed.
              </p>
            )}
            {(placementStatus === 'missing' || placementStatus === 'invalid' || placementStatus === 'ended') && (
              <Button variant="outline" size="sm" className="mt-4" onClick={() => navigate('profile')}>
                Update placement dates <ArrowRight className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>
      </Card>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(260px,0.8fr)]">
        <Card className="p-5 sm:p-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-[.15em] text-blue-700">Opportunity matching</p>
              <h2 className="mt-1 text-xl font-bold text-slate-900">Recommended for you</h2>
              <p className="mt-1 text-sm text-slate-500">See why each role was matched to your profile.</p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate('opportunities')}>
              Browse all <ArrowRight className="h-4 w-4" />
            </Button>
          </div>

          {matches.length > 0 ? (
            <div className="mt-4 divide-y divide-slate-100">
              {matches.slice(0, 3).map(({ opportunity, result }) => (
                <article key={opportunity.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <h3 className="font-bold text-slate-900">{opportunity.title}<DemoTag show={opportunity.isDemoListing} /></h3>
                    <p className="mt-1 text-sm text-slate-600">{opportunity.company} · {opportunity.location}</p>
                    <p className="mt-1 truncate text-xs text-slate-500">{result.reasons[0]}</p>
                  </div>
                  <Button
                    variant="soft"
                    size="sm"
                    className="self-start sm:self-center"
                    onClick={() => navigate('opportunities', opportunity.id)}
                  >
                    {result.score}% fit <ArrowRight className="h-4 w-4" />
                  </Button>
                </article>
              ))}
            </div>
          ) : (
            <div className="mt-5 rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-8 text-center">
              <BriefcaseBusiness className="mx-auto h-7 w-7 text-slate-400" aria-hidden="true" />
              <h3 className="mt-2 font-bold text-slate-800">
                {allStrongMatches.length ? 'No new matches to review' : 'No strong matches yet'}
              </h3>
              <p className="mx-auto mt-1 max-w-lg text-sm text-slate-600">
                {allStrongMatches.length
                  ? 'You have already responded to or applied to the strong matches currently available.'
                  : matchingProfileGaps.length
                    ? 'Your matching profile could use a few details. Adding them can help us compare your experience and availability with approved listings.'
                    : 'Your profile includes the main matching details, but no current approved listings meet the strong-match threshold. Check back as new roles are added.'}
              </p>
              {!allStrongMatches.length && matchingProfileGaps.length > 0 && (
                <ul className="mx-auto mt-3 max-w-lg list-inside list-disc text-left text-xs leading-5 text-slate-600">
                  {matchingProfileGaps.map((gap) => <li key={gap}>{gap}</li>)}
                </ul>
              )}
              <Button
                className="mt-4"
                size="sm"
                onClick={() => navigate(allStrongMatches.length || !matchingProfileGaps.length ? 'opportunities' : 'profile')}
              >
                {allStrongMatches.length || !matchingProfileGaps.length ? 'Explore opportunities' : 'Update my profile'}
              </Button>
            </div>
          )}
        </Card>

        <Card className="p-5 sm:p-6">
          <p className="text-xs font-bold uppercase tracking-[.15em] text-blue-700">Next steps</p>
          <h2 className="mt-1 text-xl font-bold text-slate-900">Keep your search moving</h2>
          <div className="mt-5 space-y-4">
            {[
              {
                icon: UserRound,
                title: completion === 100 ? 'Review your profile' : 'Complete your profile',
                description: completion === 100 ? 'Keep your experience and preferences current.' : 'Add skills, experience, and projects to improve match relevance.',
                action: 'Update profile',
                onClick: () => navigate('profile'),
              },
              {
                icon: Sparkles,
                title: 'Add relevant skills',
                description: 'List skills and career interests that fit the roles you want.',
                action: 'Edit skills',
                onClick: () => navigate('profile'),
              },
              {
                icon: BriefcaseBusiness,
                title: 'Review internship matches',
                description: 'Check the reasons behind each match and explore available roles.',
                action: 'Review matches',
                onClick: () => navigate('opportunities'),
              },
              {
                icon: CalendarDays,
                title: 'Update placement availability',
                description: 'Keep your placement start and end dates accurate.',
                action: 'Update dates',
                onClick: () => navigate('profile'),
              },
              {
                icon: ClipboardList,
                title: 'Track application activity',
                description: applicationCount
                  ? `${applicationCount} application${applicationCount === 1 ? '' : 's'} currently tracked.`
                  : 'Applications you start through APU NEXT will appear here.',
                action: 'View applications',
                onClick: () => navigate('my-applications'),
              },
            ].map(({ icon: Icon, title, description, action, onClick }) => (
              <div key={title} className="flex gap-3">
                <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-700">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900">{title}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{description}</p>
                  <button type="button" onClick={onClick} className="mt-1 text-xs font-bold text-blue-700 hover:underline">
                    {action}
                  </button>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-5 border-t border-slate-100 pt-4">
            <Badge variant="neutral">You control your profile and application choices</Badge>
          </div>
        </Card>
      </section>
    </div>
  );
};
