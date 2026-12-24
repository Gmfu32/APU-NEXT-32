import React, { useRef, useState } from 'react';
import { ArrowRight, Bot, BriefcaseBusiness, Menu, UserRound, X } from 'lucide-react';
import { getCareerGuidancePageFromPath, useApp } from '../../context/AppContext';
import { authService } from '../../services/authService';
import { StudentPageId, UserRole } from '../../types';
import { ProgrammeSelector } from '../../components/common/ProgrammeSelector';

const portalLinks: { label: string; destination: StudentPageId }[] = [
  { label: 'Internship Opportunities', destination: 'opportunities' },
  { label: 'Career Guidance', destination: 'career-guidance' },
  { label: 'Contact / Support', destination: 'help-support' },
];

export const AuthPortal: React.FC = () => {
  const { loginAsUser, navigate } = useApp();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [staffCode, setStaffCode] = useState('');
  const [programmeId, setProgrammeId] = useState('');
  const [role, setRole] = useState<UserRole>('student');
  const [error, setError] = useState('');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [portalDestination, setPortalDestination] = useState<StudentPageId>(
    () => getCareerGuidancePageFromPath(window.location.pathname) || 'dashboard',
  );
  const portalRef = useRef<HTMLElement>(null);

  const openPortal = (nextMode: 'login' | 'register', destination: StudentPageId) => {
    setMode(nextMode);
    setPortalDestination(destination);
    setError('');
    setMobileMenuOpen(false);
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    requestAnimationFrame(() => {
      portalRef.current?.scrollIntoView({ behavior, block: 'start' });
      portalRef.current?.focus({ preventScroll: true });
    });
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    try {
      if (mode === 'register' && role === 'student' && !programmeId) {
        setError('Select your academic programme from the catalogue.');
        return;
      }
      const user = mode === 'login'
        ? await authService.signInWithEmail(email, password)
        : await authService.register({ name, email, password, role, staffCode, programmeId });
      loginAsUser(user);
      if (user.role === 'student') navigate(portalDestination);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not sign in.');
    }
  };

  const renderPortalLinks = (className: string) => portalLinks.map(({ label, destination }) => (
    <button
      key={destination}
      type="button"
      onClick={() => openPortal('login', destination)}
      className={className}
    >
      {label}
    </button>
  ));

  return (
    <div className="min-h-screen bg-white">
      <main id="home" className="landing-hero relative isolate flex flex-col overflow-hidden text-white">
        <div className="landing-hero__background pointer-events-none absolute inset-0 z-0" aria-hidden="true" />
        <div className="relative z-10 mx-auto w-full max-w-[1440px] px-4 sm:px-6 lg:px-10">
          <header className="flex items-center justify-between gap-5 py-5 sm:py-6">
            <a href="#home" className="flex min-w-0 items-center gap-3" aria-label="APU NEXT home">
              <span className="flex shrink-0 flex-col items-center">
                <img
                  src="/assets/brand/apu-globe.png"
                  alt=""
                  width={374}
                  height={308}
                  className="h-10 w-auto object-contain sm:h-12"
                />
                <span className="mt-1 block text-sm font-extrabold leading-none tracking-[0.18em] text-amber-500 sm:text-base">
                  APU NEXT
                </span>
              </span>
              <span className="min-w-0 border-l border-white/20 pl-3 text-[10px] font-medium tracking-wide text-blue-100 sm:text-xs">
                Student Career Platform
              </span>
            </a>

            <nav aria-label="Primary navigation" className="hidden items-center gap-5 xl:flex">
              <a href="#home" className="landing-nav-link">Home</a>
              <a href="#about" className="landing-nav-link">About APU NEXT</a>
              {renderPortalLinks('landing-nav-link')}
              <button
                type="button"
                onClick={() => openPortal('login', 'dashboard')}
                className="rounded-lg bg-white px-4 py-2.5 text-sm font-bold text-[#060F38] transition-colors hover:bg-blue-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                Login / Student Portal
              </button>
            </nav>

            <button
              type="button"
              onClick={() => setMobileMenuOpen((open) => !open)}
              className="grid h-11 w-11 shrink-0 place-items-center rounded-lg border border-white/35 text-white transition-colors hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white xl:hidden"
              aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileMenuOpen}
              aria-controls="landing-mobile-navigation"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </header>

          {mobileMenuOpen && (
            <nav
              id="landing-mobile-navigation"
              aria-label="Mobile primary navigation"
              className="grid gap-1 rounded-xl border border-white/15 bg-[#060F38]/95 p-3 shadow-xl backdrop-blur-md xl:hidden"
            >
              <a href="#home" onClick={() => setMobileMenuOpen(false)} className="landing-mobile-link">Home</a>
              <a href="#about" onClick={() => setMobileMenuOpen(false)} className="landing-mobile-link">About APU NEXT</a>
              {renderPortalLinks('landing-mobile-link')}
              <button
                type="button"
                onClick={() => openPortal('login', 'dashboard')}
                className="mt-1 min-h-11 rounded-lg bg-white px-3 text-left text-sm font-bold text-[#060F38]"
              >
                Login / Student Portal
              </button>
            </nav>
          )}
        </div>

        <div className="relative z-10 mx-auto flex w-full max-w-[1440px] flex-1 items-center px-4 py-12 sm:px-6 sm:py-16 lg:px-10">
          <div className="max-w-3xl">
            <p className="text-xs font-bold tracking-[0.2em] text-blue-100 sm:text-sm">
              YOUR CAREER. YOUR SUPPORT.
            </p>
            <h1 className="mt-4 max-w-[15ch] text-4xl font-extrabold leading-[1.08] tracking-tight text-white sm:text-5xl lg:text-7xl">
              Your Career Journey Starts Here.
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-7 text-blue-50 sm:mt-6 sm:text-lg sm:leading-8">
              Discover internship opportunities, strengthen your professional profile, and access AI-powered career guidance through one student career platform.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
              <button
                type="button"
                onClick={() => openPortal('register', 'opportunities')}
                className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-blue-600 px-6 py-3 text-sm font-bold text-white shadow-lg shadow-blue-950/20 transition-colors hover:bg-blue-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                Explore Opportunities <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => openPortal('login', 'dashboard')}
                className="inline-flex min-h-12 items-center justify-center rounded-lg border border-white/70 bg-white/5 px-6 py-3 text-sm font-bold text-white transition-colors hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                Student Portal
              </button>
            </div>
          </div>
        </div>
      </main>

      <section id="about" aria-labelledby="about-heading" className="scroll-mt-6 bg-white px-4 py-16 sm:px-6 sm:py-20 lg:px-10">
        <div className="mx-auto max-w-6xl">
          <div className="max-w-3xl">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-700">About APU NEXT</p>
            <h2 id="about-heading" className="mt-3 text-3xl font-bold tracking-tight text-[#060F38] sm:text-4xl">
              One place to move your career forward.
            </h2>
            <p className="mt-4 text-base leading-7 text-slate-600">
              APU NEXT brings internship opportunities, profile-building tools, and career guidance together in a dedicated student workspace.
            </p>
          </div>
          <div className="mt-10 grid gap-8 border-t border-slate-200 pt-8 md:grid-cols-3 md:gap-10">
            <article>
              <BriefcaseBusiness className="h-5 w-5 text-blue-700" aria-hidden="true" />
              <h3 className="mt-3 text-base font-bold text-[#060F38]">Internship opportunities</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">Explore roles and keep your application activity together.</p>
            </article>
            <article>
              <UserRound className="h-5 w-5 text-blue-700" aria-hidden="true" />
              <h3 className="mt-3 text-base font-bold text-[#060F38]">A stronger profile</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">Bring your skills, experience, and placement preferences into one profile.</p>
            </article>
            <article>
              <Bot className="h-5 w-5 text-blue-700" aria-hidden="true" />
              <h3 className="mt-3 text-base font-bold text-[#060F38]">Career guidance</h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">Access career resources and AI-powered support when you need it.</p>
            </article>
          </div>
        </div>
      </section>

      <section
        id="student-portal"
        ref={portalRef}
        tabIndex={-1}
        aria-labelledby="portal-heading"
        className="scroll-mt-6 bg-slate-50 px-4 py-14 focus:outline-none sm:px-6 sm:py-16 lg:px-10"
      >
        <div className="mx-auto grid max-w-6xl items-center gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(360px,440px)]">
          <div className="max-w-xl">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-700">Student portal</p>
            <h2 className="mt-3 text-3xl font-bold tracking-tight text-[#060F38] sm:text-4xl">
              Your next step starts here.
            </h2>
            <p className="mt-4 text-base leading-7 text-slate-600">
              Sign in to your APU NEXT workspace, or create an account to begin exploring career and internship support.
            </p>
          </div>

          <section className="w-full rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-7">
            <div className="mb-6 text-center">
              <img
                src="/assets/brand/apu-globe.png"
                alt=""
                width={374}
                height={308}
                className="mx-auto mb-3 h-14 w-auto object-contain"
              />
              <p className="mb-2 text-sm font-extrabold tracking-[.18em] text-amber-500">APU NEXT</p>
              <h2 id="portal-heading" className="text-2xl font-bold text-slate-900">
                {mode === 'login' ? 'Welcome back' : 'Create your account'}
              </h2>
              <p className="mt-2 text-sm text-slate-500">
                {mode === 'login' ? 'Sign in to your career workspace' : 'Join your student career workspace'}
              </p>
            </div>
            <div className="mb-5 grid grid-cols-2 rounded-lg bg-slate-100 p-1" role="group" aria-label="Account access">
              {(['login', 'register'] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  aria-pressed={mode === tab}
                  onClick={() => { setMode(tab); setError(''); }}
                  className={`rounded-md py-2 text-sm font-semibold ${mode === tab ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'}`}
                >
                  {tab === 'login' ? 'Sign in' : 'Sign up'}
                </button>
              ))}
            </div>
            {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
            <form onSubmit={submit} className="space-y-4">
              {mode === 'register' && (
                <>
                  <label className="block text-sm font-medium text-slate-700">
                    {role === 'employer' ? 'Company name' : 'Name'}
                    <input required autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5" />
                  </label>
                  <label className="block text-sm font-medium text-slate-700">
                    I am a
                    <select value={role} onChange={(event) => { const nextRole = event.target.value as UserRole; setRole(nextRole); if (nextRole !== 'student') setProgrammeId(''); }} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5">
                      <option value="student">Student</option>
                      <option value="admin">Career Centre staff</option>
                      <option value="employer">Employer / Company</option>
                    </select>
                  </label>
                  {role === 'student' && (
                    <label className="block text-sm font-medium text-slate-700">
                      Academic programme
                      <ProgrammeSelector value={programmeId} onChange={(id) => setProgrammeId(id)} required />
                      <span className="mt-1 block text-xs text-slate-500">Choose the closest matching programme from the APU catalogue.</span>
                    </label>
                  )}
                  {role === 'employer' && <p className="rounded-lg bg-blue-50 p-3 text-xs leading-5 text-blue-800">Company registrations are reviewed by the Career Centre. You can sign in after approval.</p>}
                  {role === 'admin' && (
                    <label className="block text-sm font-medium text-slate-700">
                      Career Centre invite code
                      <input required autoComplete="off" type="password" value={staffCode} onChange={(event) => setStaffCode(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5" />
                      <span className="mt-1 block text-xs text-slate-500">Ask the system administrator for the staff code.</span>
                    </label>
                  )}
                </>
              )}
              <label className="block text-sm font-medium text-slate-700">
                Email
                <input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5" />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Password
                <input required type="password" minLength={mode === 'register' ? 8 : undefined} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5" />
                {mode === 'register' && <span className="mt-1 block text-xs text-slate-500">Use at least 8 characters.</span>}
              </label>
              <button className="w-full rounded-lg bg-blue-600 px-4 py-3 text-sm font-bold text-white hover:bg-blue-700">
                {mode === 'login' ? 'Sign in' : 'Create account and continue'}
              </button>
            </form>
          </section>
        </div>
      </section>
    </div>
  );
};
