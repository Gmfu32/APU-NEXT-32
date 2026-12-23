import React, { useState } from 'react';
import { CheckCircle2, HelpCircle, Settings } from 'lucide-react';
import { AppProvider, useApp } from './context/AppContext';
import { TopHeader } from './components/layout/TopHeader';
import { AuthPortal } from './pages/auth/AuthPortal';
import { StudentDashboard } from './pages/student/StudentDashboard';
import { MyProfilePage } from './pages/student/MyProfilePage';
import { OpportunitiesPage } from './pages/student/OpportunitiesPage';
import { CareerFairPage } from './pages/student/CareerFairPage';
import { ScholarshipsPage } from './pages/student/ScholarshipsPage';
import { StudentPackagePage } from './pages/student/StudentPackagePage';
import { InterviewPracticePage } from './pages/student/InterviewPracticePage';
import { CareerGuidancePage } from './pages/student/CareerGuidancePage';
import { CareerRequestsPage, CareerSupportPage } from './pages/student/CareerGuidancePages';
import { InternshipReportsPage } from './pages/student/InternshipReportsPage';
import { MentorBookingPage } from './pages/student/MentorBookingPage';
import { WorkshopsPage } from './pages/student/WorkshopsPage';
import { ResourcesPage } from './pages/student/ResourcesPage';
import { CommunitiesPage } from './pages/student/CommunitiesPage';
import { AlumniNetworkPage } from './pages/student/AlumniNetworkPage';
import { ReferralsPage } from './pages/student/ReferralsPage';
import { PeerMentoringPage } from './pages/student/PeerMentoringPage';
import { InternshipManagementPage } from './pages/student/InternshipManagementPage';
import { AiAssistantPage } from './pages/student/AiAssistantPage';
import { NotificationsPage } from './pages/student/NotificationsPage';
import { HelpSupportPage, SettingsPage } from './pages/student/AccountPages';
import { EmployerPortal } from './pages/employer/EmployerPortal';
import { AdminPortal } from './pages/admin/AdminPortal';
import { FloatingAssistant } from './components/common/FloatingAssistant';
import { AdminPageId, EmployerPageId } from './types';

const WorkspaceContent: React.FC = () => {
  const { role, activePage, showAuthModal, toastMessage, navigate } = useApp();
  const [assistantOpen, setAssistantOpen] = useState(false);
  const settingsPage = role === 'admin' ? 'adm-settings' : role === 'employer' ? 'emp-settings' : 'settings';
  const helpSupportPage = role === 'admin' ? 'adm-help-support' : role === 'employer' ? 'emp-help-support' : 'help-support';

  if (showAuthModal) {
    return (
      <>
        <AuthPortal />
        {toastMessage && (
          <div className="fixed bottom-5 right-5 z-50 bg-[#0D1526] text-white px-4 py-2.5 rounded-xl shadow-lg border border-white/10 text-xs font-semibold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>{toastMessage}</span>
          </div>
        )}
      </>
    );
  }

  const renderPage = () => {
    if (activePage === 'settings' || activePage === 'adm-settings' || activePage === 'emp-settings') return <SettingsPage />;
    if (activePage === 'help-support' || activePage === 'adm-help-support' || activePage === 'emp-help-support') return <HelpSupportPage />;
    if (role === 'employer' && activePage.startsWith('emp-')) {
      return <EmployerPortal page={activePage as EmployerPageId} />;
    }

    if (role === 'admin' && activePage.startsWith('adm-')) {
      return <AdminPortal page={activePage as AdminPageId} />;
    }

    switch (activePage) {
      case 'dashboard':
        return <StudentDashboard />;
      case 'profile':
        return <MyProfilePage />;
      case 'opportunities':
        return <OpportunitiesPage initialTab="for-you" />;
      case 'my-applications':
        return <OpportunitiesPage initialTab="applications" />;
      case 'career-fair':
        return <CareerFairPage />;
      case 'scholarships':
        return <ScholarshipsPage />;
      case 'student-package':
        return <StudentPackagePage />;
      case 'interview-practice':
        return <InterviewPracticePage />;
      case 'career-guidance':
        return <CareerGuidancePage />;
      case 'career-guidance-support':
        return <CareerSupportPage />;
      case 'career-guidance-requests':
        return <CareerRequestsPage />;
      case 'internship-reports':
        return <InternshipReportsPage />;
      case 'mentor-booking':
        return <MentorBookingPage />;
      case 'workshops':
        return <WorkshopsPage />;
      case 'resources':
        return <ResourcesPage />;
      case 'communities':
        return <CommunitiesPage />;
      case 'alumni-network':
        return <AlumniNetworkPage />;
      case 'referrals':
        return <ReferralsPage />;
      case 'peer-mentoring':
        return <PeerMentoringPage />;
      case 'my-internship':
        return <InternshipManagementPage subView="overview" />;
      case 'internship-documents':
        return <InternshipManagementPage subView="documents" />;
      case 'internship-progress':
        return <InternshipManagementPage subView="progress" />;
      case 'ai-assistant':
        return <AiAssistantPage />;
      case 'notifications':
        return <NotificationsPage />;
      default:
        return <StudentDashboard />;
    }
  };

  return (
    <div className="workspace-shell min-h-screen overflow-x-clip text-slate-900">
      <TopHeader
        assistantOpen={assistantOpen}
        onToggleAssistant={() => setAssistantOpen((open) => !open)}
      />

      <div className="workspace-body flex min-h-[calc(100vh-65px)] min-w-0 items-stretch">
        <div className="workspace-content-column flex min-w-0 flex-1 flex-col">
          <main className="workspace-main flex-1 px-4 py-6 sm:px-6 lg:px-8">
            <div key={activePage} className="portal-page-transition mx-auto w-full max-w-[1360px]">
              {renderPage()}
            </div>
          </main>

          <footer className="workspace-footer border-t border-white/10 bg-[#060F38] px-4 py-3 text-slate-300 sm:px-6 lg:px-8">
            <div className="mx-auto flex w-full max-w-[1360px] flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-white">About APU NEXT</p>
                <p className="mt-0.5 text-[11px] leading-4">Career and internship support for the APU community.</p>
              </div>
              <nav aria-label="Application footer" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs">
                <button
                  type="button"
                  onClick={() => navigate(settingsPage)}
                  aria-current={activePage === settingsPage ? 'page' : undefined}
                  className="inline-flex min-h-8 items-center gap-1.5 text-slate-200 transition-colors hover:text-white hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                >
                  <Settings className="h-4 w-4" aria-hidden="true" />
                  Settings
                </button>
                <button
                  type="button"
                  onClick={() => navigate(helpSupportPage)}
                  aria-current={activePage === helpSupportPage ? 'page' : undefined}
                  className="inline-flex min-h-8 items-center gap-1.5 text-slate-200 transition-colors hover:text-white hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                >
                  <HelpCircle className="h-4 w-4" aria-hidden="true" />
                  Help &amp; Support
                </button>
                <a href="https://www.apu.edu.my/privacy-policy" target="_blank" rel="noopener noreferrer" className="text-slate-200 transition-colors hover:text-white hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">
                  Privacy Policy
                </a>
                <a href="https://www.apu.edu.my/terms-of-use" target="_blank" rel="noopener noreferrer" className="text-slate-200 transition-colors hover:text-white hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">
                  Terms of Service
                </a>
              </nav>
            </div>
          </footer>
        </div>

        <FloatingAssistant
          open={assistantOpen}
          onClose={() => setAssistantOpen(false)}
        />
      </div>

      {toastMessage && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-5 right-5 z-50 bg-[#0D1526] text-white px-4 py-2.5 rounded-xl shadow-lg border border-white/10 text-xs font-semibold flex items-center gap-2"
        >
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{toastMessage}</span>
        </div>
      )}
    </div>
  );
};

export function App() {
  return (
    <AppProvider>
      <WorkspaceContent />
    </AppProvider>
  );
}

export default App;
