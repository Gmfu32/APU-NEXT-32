import React, { useEffect, useRef, useState } from 'react';
import {
  Bell,
  BookOpen,
  Bot,
  Briefcase,
  Building2,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  ClipboardList,
  Compass,
  Globe2,
  Home,
  LogOut,
  Menu,
  ShieldCheck,
  User,
  Users,
  X,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { AdminPageId, AnyPageId, EmployerPageId, StudentPageId } from '../../types';

interface PortalNavItem {
  id: AnyPageId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const STUDENT_NAV_ITEMS: PortalNavItem[] = [
  { id: 'dashboard' as StudentPageId, label: 'Dashboard', icon: Home },
  { id: 'profile' as StudentPageId, label: 'My Profile', icon: User },
  { id: 'opportunities' as StudentPageId, label: 'Internship Opportunities', icon: Briefcase },
  { id: 'career-guidance' as StudentPageId, label: 'Career Guidance', icon: Compass },
  { id: 'internship-reports' as StudentPageId, label: 'Internship Reports', icon: ClipboardCheck },
];

const ADMIN_NAV_ITEMS: PortalNavItem[] = [
  { id: 'adm-dashboard' as AdminPageId, label: 'Dashboard', icon: Home },
  { id: 'adm-students' as AdminPageId, label: 'Students', icon: Users },
  { id: 'adm-companies' as AdminPageId, label: 'Companies', icon: Building2 },
  { id: 'adm-company-approvals' as AdminPageId, label: 'Company Approvals', icon: ShieldCheck },
  { id: 'adm-opportunities-discovery' as AdminPageId, label: 'Internship Discovery', icon: Globe2 },
  { id: 'adm-opportunity-approvals' as AdminPageId, label: 'Opportunity Matching', icon: CheckCircle2 },
  { id: 'adm-career-requests' as AdminPageId, label: 'Requests', icon: ClipboardList },
  { id: 'adm-learning-resources' as AdminPageId, label: 'Learning Resources', icon: BookOpen },
  { id: 'adm-internship-monitoring' as AdminPageId, label: 'Internship Reports', icon: ClipboardCheck },
];

const EMPLOYER_NAV_ITEMS: PortalNavItem[] = [
  { id: 'emp-dashboard' as EmployerPageId, label: 'Dashboard', icon: Home },
  { id: 'emp-profile' as EmployerPageId, label: 'Company Profile', icon: User },
  { id: 'emp-post-opportunity' as EmployerPageId, label: 'Post a Listing', icon: Briefcase },
  { id: 'emp-manage-opportunities' as EmployerPageId, label: 'My Listings', icon: Building2 },
  { id: 'emp-applications' as EmployerPageId, label: 'Applicants', icon: Users },
];

const CAREER_GUIDANCE_OPTIONS: {
  page: StudentPageId;
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { page: 'career-guidance', label: 'Learn', href: '/career-guidance/learn', icon: BookOpen },
  { page: 'career-guidance-support', label: 'Career Support', href: '/career-guidance/support', icon: Users },
  { page: 'career-guidance-requests', label: 'My Requests', href: '/career-guidance/requests', icon: ClipboardList },
];

const CAREER_GUIDANCE_PAGE_IDS = CAREER_GUIDANCE_OPTIONS.map(({ page }) => page);

interface TopHeaderProps {
  assistantOpen: boolean;
  onToggleAssistant: () => void;
}

export const TopHeader: React.FC<TopHeaderProps> = ({ assistantOpen, onToggleAssistant }) => {
  const {
    user,
    role,
    activePage,
    logoutToAuthScreen,
    navigate,
    notifications,
  } = useApp();

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [careerGuidanceOpen, setCareerGuidanceOpen] = useState(false);
  const careerGuidanceContainers = useRef<Array<HTMLDivElement | null>>([]);
  const careerGuidanceTriggers = useRef<Array<HTMLButtonElement | null>>([]);
  const mobileNavTrigger = useRef<HTMLButtonElement | null>(null);

  const navItems = role === 'admin'
    ? ADMIN_NAV_ITEMS
    : role === 'employer'
      ? EMPLOYER_NAV_ITEMS
      : STUDENT_NAV_ITEMS;
  const dashboardPage: AnyPageId = role === 'admin'
    ? 'adm-dashboard'
    : role === 'employer'
      ? 'emp-dashboard'
      : 'dashboard';
  const navLabel = role === 'admin'
    ? 'Career Centre navigation'
    : role === 'employer'
      ? 'Employer navigation'
      : 'Student navigation';
  const unreadNotifications = notifications.filter((notification) => !notification.read).length;

  useEffect(() => {
    if (!careerGuidanceOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Node && careerGuidanceContainers.current.some((container) => container?.contains(target))) return;
      setCareerGuidanceOpen(false);
    };
    const handleFocusIn = (event: FocusEvent) => {
      const target = event.target;
      if (target instanceof Node && careerGuidanceContainers.current.some((container) => container?.contains(target))) return;
      setCareerGuidanceOpen(false);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setCareerGuidanceOpen(false);
      careerGuidanceTriggers.current
        .find((trigger) => trigger && trigger.getClientRects().length > 0)
        ?.focus();
    };
    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('focusin', handleFocusIn);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('focusin', handleFocusIn);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [careerGuidanceOpen]);

  const selectPage = (page: AnyPageId) => {
    navigate(page);
    setMobileNavOpen(false);
    setCareerGuidanceOpen(false);
  };

  const selectCareerGuidancePage = (
    event: React.MouseEvent<HTMLAnchorElement>,
    page: StudentPageId,
    mobile: boolean,
  ) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(page);
    setMobileNavOpen(false);
    setCareerGuidanceOpen(false);
    if (mobile) mobileNavTrigger.current?.focus();
    else careerGuidanceTriggers.current[0]?.focus();
  };

  const renderNavItems = (mobile = false) => navItems.map(({ icon: Icon, id, label }) => {
    const isCareerGuidance = role === 'student' && id === 'career-guidance';
    const active = activePage === id
      || (id === 'opportunities' && activePage === 'my-applications')
      || (isCareerGuidance && CAREER_GUIDANCE_PAGE_IDS.some((page) => page === activePage));
    const itemClassName = mobile
      ? `flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-semibold transition-colors duration-150 ${
        active || (isCareerGuidance && careerGuidanceOpen)
          ? 'bg-blue-50 text-blue-800'
          : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
      }`
      : `relative inline-flex min-h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-1.5 text-[12px] font-semibold transition-colors duration-150 2xl:px-2 ${
        active || (isCareerGuidance && careerGuidanceOpen)
          ? 'bg-blue-50 text-blue-800 after:absolute after:inset-x-3 after:-bottom-[12px] after:h-0.5 after:rounded-full after:bg-blue-600'
          : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
      }`;

    if (isCareerGuidance) {
      const refIndex = mobile ? 1 : 0;
      const menuId = `career-guidance-dropdown-${mobile ? 'mobile' : 'desktop'}`;
      return (
        <div
          key={id}
          ref={(element) => { careerGuidanceContainers.current[refIndex] = element; }}
          className={`relative ${mobile ? 'w-full' : ''}`}
        >
          <button
            ref={(element) => { careerGuidanceTriggers.current[refIndex] = element; }}
            type="button"
            onClick={() => setCareerGuidanceOpen((open) => !open)}
            aria-current={activePage === id || CAREER_GUIDANCE_PAGE_IDS.some((page) => page === activePage) ? 'page' : undefined}
            aria-expanded={careerGuidanceOpen}
            aria-controls={menuId}
            className={itemClassName}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
            <ChevronDown className={`h-3.5 w-3.5 shrink-0 transition-transform ${careerGuidanceOpen ? 'rotate-180' : ''}`} aria-hidden="true" />
          </button>
          {careerGuidanceOpen && (
            <div
              id={menuId}
              role="group"
              aria-label="Career Guidance pages"
              className={`absolute top-full z-50 mt-2 rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl ${
                mobile ? 'left-0 w-[min(18rem,calc(100vw-1rem))]' : 'left-1/2 w-56 -translate-x-1/2'
              }`}
            >
              {CAREER_GUIDANCE_OPTIONS.map(({ page, label: optionLabel, href, icon: OptionIcon }) => {
                const optionActive = activePage === page;
                return (
                  <a
                    key={page}
                    href={href}
                    onClick={(event) => selectCareerGuidancePage(event, page, mobile)}
                    aria-current={optionActive ? 'page' : undefined}
                    className={`flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-semibold transition-colors ${
                      optionActive ? 'bg-blue-50 text-blue-800' : 'text-slate-700 hover:bg-slate-50 hover:text-slate-900'
                    }`}
                  >
                    <OptionIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{optionLabel}</span>
                  </a>
                );
              })}
            </div>
          )}
        </div>
      );
    }

    return (
      <button
        key={id}
        type="button"
        onClick={() => selectPage(id)}
        aria-current={active ? 'page' : undefined}
        className={itemClassName}
      >
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{label}</span>
      </button>
    );
  });

  const desktopNavVisibility = 'hidden xl:flex';
  const compactNavVisibility = 'xl:hidden';

  return (
    <header className="portal-navigation sticky top-0 z-40 w-full border-b border-slate-200 bg-white/95 shadow-sm backdrop-blur-md">
      <div className="relative mx-auto max-w-[1600px] px-2 sm:px-4 lg:px-6">
        <div className="flex h-16 items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={() => selectPage(dashboardPage)}
            aria-label={`Go to ${role === 'admin' ? 'Career Centre' : role === 'employer' ? 'Employer' : 'Student'} dashboard`}
            className="portal-navigation__brand flex min-w-0 shrink-0 items-center gap-2 rounded-lg text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 sm:gap-2.5"
          >
            <img
              src="/assets/aistudio/Apu_Logo_9c651e3c.jpg"
              alt=""
              className="portal-navigation__logo h-9 w-9 shrink-0 rounded-full bg-[#0D1526] object-cover"
            />
            <span className="min-w-0">
              <span className="portal-navigation__brand-name block whitespace-nowrap text-sm font-extrabold leading-tight tracking-wide text-[#0D1526] sm:text-base">APU NEXT</span>
              <span className="mt-0.5 hidden whitespace-nowrap text-[10px] font-medium leading-tight text-slate-500 sm:block">Your Career. Our Support.</span>
            </span>
          </button>

          <nav
            aria-label={navLabel}
            className={`min-w-0 flex-1 items-center justify-center gap-0 ${desktopNavVisibility}`}
          >
            {renderNavItems()}
          </nav>

          <div className="portal-navigation__tools ml-auto flex shrink-0 items-center gap-0.5 sm:gap-1">
            {role === 'student' && (
              <>
                <button
                  type="button"
                  onClick={onToggleAssistant}
                  className={`portal-navigation__icon-button grid h-9 w-9 place-items-center rounded-lg transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 ${
                    assistantOpen ? 'bg-blue-50 text-blue-800' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                  aria-label={assistantOpen ? 'Close APU NEXT assistant' : 'Open APU NEXT assistant'}
                  aria-expanded={assistantOpen}
                >
                  <Bot className="h-5 w-5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => selectPage('notifications')}
                  className="portal-navigation__icon-button relative grid h-9 w-9 place-items-center rounded-lg text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600"
                  aria-label="Open notifications"
                >
                  <Bell className="h-5 w-5" aria-hidden="true" />
                  {unreadNotifications > 0 && (
                    <span className="absolute right-1 top-1 grid min-h-4 min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[9px] font-bold leading-none text-white">
                      {unreadNotifications}
                    </span>
                  )}
                </button>
              </>
            )}

            <button
              type="button"
              onClick={() => {
                setMobileNavOpen((open) => !open);
                setCareerGuidanceOpen(false);
              }}
              ref={mobileNavTrigger}
              className={`portal-navigation__icon-button grid h-9 w-9 place-items-center rounded-lg border border-slate-200 text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 ${compactNavVisibility}`}
              aria-label={mobileNavOpen ? 'Close portal navigation' : 'Open portal navigation'}
              aria-expanded={mobileNavOpen}
              aria-controls="portal-mobile-navigation"
            >
              {mobileNavOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setAccountOpen((open) => !open)}
                aria-label={`Account menu for ${user.name}`}
                aria-expanded={accountOpen}
                className="portal-navigation__account-button flex h-9 items-center gap-1 rounded-lg px-1 transition-colors hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 sm:gap-2 sm:px-2"
              >
                <span className="portal-navigation__account-avatar grid h-8 w-8 shrink-0 place-items-center rounded-full bg-blue-100 text-xs font-bold text-[#0D1526]">
                  {user.initials}
                </span>
                <span className="hidden max-w-28 text-left md:block">
                  <span className="block truncate text-xs font-bold leading-tight text-slate-900">{user.name}</span>
                  <span className="mt-0.5 block truncate text-[10px] leading-tight text-slate-500">{user.subtitle}</span>
                </span>
                <ChevronDown className="hidden h-3.5 w-3.5 shrink-0 text-slate-500 sm:block" aria-hidden="true" />
              </button>

              {accountOpen && (
                <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-slate-200 bg-white py-2 shadow-xl">
                  <div className="border-b border-slate-100 px-4 py-2">
                    <p className="truncate text-xs font-bold text-slate-900">{user.name}</p>
                    <p className="truncate text-[11px] text-slate-500">{user.email}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setAccountOpen(false);
                      logoutToAuthScreen();
                    }}
                    className="flex min-h-10 w-full items-center gap-2 px-4 text-left text-xs font-medium text-red-600 transition-colors hover:bg-red-50"
                  >
                    <LogOut className="h-4 w-4" aria-hidden="true" />
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        <nav
          id="portal-mobile-navigation"
          aria-label={navLabel}
          aria-hidden={!mobileNavOpen}
          inert={!mobileNavOpen}
          className={`${mobileNavOpen ? 'block' : 'hidden'} border-t border-slate-100 py-2 ${compactNavVisibility}`}
        >
          <div className="grid gap-1 sm:grid-cols-2">
            {renderNavItems(true)}
          </div>
        </nav>
      </div>
    </header>
  );
};
