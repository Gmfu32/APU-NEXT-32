import React, { useEffect, useState } from 'react';
import { COUNTRY_NAMES } from '../../constants/countries';
import {
  Award,
  Briefcase,
  CheckCircle2,
  Edit3,
  FileText,
  FolderGit2,
  GraduationCap,
  Mail,
  Plus,
  Save,
  Trash2,
  Upload,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { DemoAvatar } from '../../components/common/DemoAvatar';
import { Modal } from '../../components/common/Modal';
import { API_CONFIG, apiRequest } from '../../services/apiClient';
import { StudentEducation, StudentExperience, StudentProfile } from '../../types';
import { ProgrammeSelector } from '../../components/common/ProgrammeSelector';
import { Badge, Button, Card, PageHeader, StatePanel, TextField } from '../../components/common/ui';
import { getProfileCompleteness } from '../../services/profileCompleteness';

const profileDateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

const formatProfileDate = (value?: string) => {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return '';
  const parsed = new Date(`${value}T00:00:00`);
  return Number.isNaN(parsed.getTime()) ? '' : profileDateFormatter.format(parsed);
};

const formatPlacementPeriod = (start?: string, end?: string) => {
  const formattedStart = formatProfileDate(start);
  const formattedEnd = formatProfileDate(end);
  if (formattedStart && formattedEnd) return `${formattedStart} – ${formattedEnd}`;
  if (formattedStart) return `From ${formattedStart}`;
  if (formattedEnd) return `Until ${formattedEnd}`;
  return '';
};

const isCurrentPeriod = (period?: string) => /\b(?:present|current)\b/i.test(period || '');

const formatEntryPeriod = (start?: string, end?: string, current = false, legacy = '') => {
  const isCurrent = current || (!start && !end && isCurrentPeriod(legacy));
  const formattedStart = formatProfileDate(start);
  const formattedEnd = formatProfileDate(end);
  if (formattedStart && formattedEnd) return `${formattedStart} – ${formattedEnd}`;
  if (formattedStart && isCurrent) return `${formattedStart} – Present`;
  if (formattedStart) return isCurrent ? `${formattedStart} – Present` : `From ${formattedStart}`;
  if (formattedEnd) return `Until ${formattedEnd}`;
  return legacy || (isCurrent ? 'Currently active' : '');
};

const ProfileDetail: React.FC<{ label: string; value?: string }> = ({ label, value }) => (
  value?.trim()
    ? <p className="text-xs leading-relaxed text-slate-600"><span className="font-semibold text-slate-700">{label}:</span> {value}</p>
    : null
);

export const MyProfilePage: React.FC = () => {
  const {
    refreshWorkspaceData,
    studentProfile,
    updateStudentProfile,
    showToast,
    workspaceDataError,
    workspaceDataStatus,
  } = useApp();

  const [editing, setEditing] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMethodOpen, setProfileMethodOpen] = useState(false);
  const [reviewNotice, setReviewNotice] = useState('');
  const [isParsingResume, setIsParsingResume] = useState(false);
  const [draft, setDraft] = useState(studentProfile);
  const [newSkill, setNewSkill] = useState('');
  const [newLocation, setNewLocation] = useState('');
  const [cvFileUrl, setCvFileUrl] = useState<string | null>(null);
  const cvInputRef = React.useRef<HTMLInputElement>(null);

  // Add project modal
  const [projectModalOpen, setProjectModalOpen] = useState(false);
  const [projTitle, setProjTitle] = useState('');
  const [projRole, setProjRole] = useState('');
  const [projStack, setProjStack] = useState('');
  const [projSummary, setProjSummary] = useState('');

  useEffect(() => {
    if (!editing) setDraft(studentProfile);
  }, [studentProfile, editing]);

  const completeness = getProfileCompleteness(studentProfile);
  const profileForSummary = editing ? draft : studentProfile;
  const placementPeriod = formatPlacementPeriod(
    profileForSummary.internshipStartDate,
    profileForSummary.internshipEndDate,
  ) || profileForSummary.internshipPlacementPeriod || '';

  const handleSave = async () => {
    if (!draft.programmeId) { showToast('Choose your academic programme from the catalogue before saving.'); return; }
    if (draft.internshipStartDate && draft.internshipEndDate && draft.internshipStartDate > draft.internshipEndDate) { showToast('Placement end date must be after start date'); return; }
    if (draft.education.some((item) => item.startDate && item.endDate && item.startDate > item.endDate)) {
      showToast('An education end date cannot be before its start date');
      return;
    }
    if (draft.workExperience.some((item) => item.startDate && item.endDate && item.startDate > item.endDate)) {
      showToast('A work experience end date cannot be before its start date');
      return;
    }
    setSavingProfile(true);
    const confirmedProfile: StudentProfile = {
      ...draft,
      education: draft.education.map((item) => ({
        ...item,
        currentlyStudying: item.currentlyStudying ?? isCurrentPeriod(item.period),
        endDate: item.endDate || '',
      })),
      workExperience: draft.workExperience.map((item) => ({
        ...item,
        currentlyWorking: item.currentlyWorking ?? isCurrentPeriod(item.period),
        endDate: item.endDate || '',
      })),
    };
    try { await updateStudentProfile(confirmedProfile); setEditing(false); }
    catch { /* Context displays the API error; keep edits open for retry. */ }
    finally { setSavingProfile(false); }
  };

  const updateEducation = (id: string, changes: Partial<StudentEducation>) => {
    setDraft((current) => ({
      ...current,
      education: current.education.map((item) => item.id === id ? { ...item, ...changes } : item),
    }));
  };

  const updateExperience = (id: string, changes: Partial<StudentExperience>) => {
    setDraft((current) => ({
      ...current,
      workExperience: current.workExperience.map((item) => item.id === id ? { ...item, ...changes } : item),
    }));
  };

  const addEducation = () => {
    const education: StudentEducation = {
      id: `edu-${crypto.randomUUID()}`,
      institution: '',
      qualification: '',
      period: '',
      grade: '',
      programme: '',
      location: '',
      startDate: '',
      endDate: '',
      currentlyStudying: false,
      description: '',
    };
    setDraft((current) => ({ ...current, education: [...current.education, education] }));
  };

  const addExperience = () => {
    const experience: StudentExperience = {
      id: `exp-${crypto.randomUUID()}`,
      role: '',
      organization: '',
      period: '',
      summary: '',
      employmentType: '',
      location: '',
      workArrangement: '',
      startDate: '',
      endDate: '',
      currentlyWorking: false,
    };
    setDraft((current) => ({ ...current, workExperience: [...current.workExperience, experience] }));
  };

  const handleResumeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) { showToast('CV must be 5 MB or smaller'); return; }
    setIsParsingResume(true);
    try {
      const form = new FormData(); form.append('file', file);
      const result = await apiRequest<{ fileName: string; proposedProfile: Partial<StudentProfile>; requiresStudentConfirmation: boolean; notes: string[] }>(`/students/${encodeURIComponent(studentProfile.studentId)}/cv/parse`, { method: 'POST', body: form });
      const parsed = result.data.proposedProfile;
      if (cvFileUrl) URL.revokeObjectURL(cvFileUrl);
      setCvFileUrl(URL.createObjectURL(file));
      const updated: StudentProfile = {
        ...studentProfile, ...parsed,
        studentId: studentProfile.studentId, email: studentProfile.email,
        cvFileName: file.name, cvUpdatedDate: new Date().toLocaleDateString(),
        internshipStartDate: parsed.internshipStartDate || studentProfile.internshipStartDate || '',
        internshipEndDate: parsed.internshipEndDate || studentProfile.internshipEndDate || '',
        internshipPlacementPeriod: parsed.internshipPlacementPeriod || studentProfile.internshipPlacementPeriod || '',
        skills: parsed.skills?.length ? parsed.skills : studentProfile.skills,
        education: parsed.education?.length ? parsed.education : studentProfile.education,
        workExperience: parsed.workExperience?.length ? parsed.workExperience : studentProfile.workExperience,
        projects: parsed.projects?.length ? parsed.projects as StudentProfile['projects'] : studentProfile.projects,
        certifications: parsed.certifications?.length ? parsed.certifications as StudentProfile['certifications'] : studentProfile.certifications,
      };
      setDraft(updated);
      setEditing(true);
      setProfileMethodOpen(false);
      setReviewNotice(`${result.data.notes?.[0] || 'Review the extracted resume details before saving.'} Nothing has been saved yet.`);
      showToast('Resume parsed. Review every section and save when it looks right.');
    } catch (error) {
      showToast(`Resume could not be parsed: ${error instanceof Error ? error.message : 'check that it is a text-based PDF or DOCX'}`);
    } finally {
      setIsParsingResume(false);
      e.target.value = '';
    }
  };

  const handleAddSkill = () => {
    const clean = newSkill.trim();
    if (!clean) return;
    if (!draft.skills.includes(clean)) {
      setDraft({ ...draft, skills: [...draft.skills, clean] });
    }
    setNewSkill('');
  };

  const handleAddLocation = () => {
    const clean = newLocation.trim().replace(/\s+/g, ' ');
    if (!clean) return;
    if (!draft.preferredLocations.some((place) => place.toLowerCase() === clean.toLowerCase())) {
      setDraft({ ...draft, preferredLocations: [...draft.preferredLocations, clean] });
    }
    setNewLocation('');
  };

  const handleAddProject = (e: React.FormEvent) => {
    e.preventDefault();
    if (!projTitle.trim() || !projSummary.trim()) return;
    const nextProj = {
      id: `prj-${Date.now()}`,
      title: projTitle.trim(),
      role: projRole.trim() || 'Student Developer',
      techStack: projStack
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      summary: projSummary.trim(),
    };
    const updated = { ...draft, projects: [nextProj, ...draft.projects] };
    setDraft(updated);
    if (!editing) void updateStudentProfile(updated);
    setProjTitle('');
    setProjRole('');
    setProjStack('');
    setProjSummary('');
    setProjectModalOpen(false);
  };

  if (workspaceDataStatus !== 'ready') {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <StatePanel
          kind={workspaceDataStatus === 'error' ? 'error' : 'loading'}
          title={workspaceDataStatus === 'error' ? 'Your profile could not load' : 'Loading your profile'}
          description={workspaceDataStatus === 'error'
            ? workspaceDataError || 'Check your connection and try again.'
            : 'Fetching your saved profile and CV details.'}
          action={workspaceDataStatus === 'error'
            ? <Button onClick={refreshWorkspaceData}>Try again</Button>
            : undefined}
        />
      </div>
    );
  }

  return (
    <div className="profile-page-container space-y-6">
      <PageHeader
        eyebrow="Student workspace"
        title="My profile"
        description="Keep your experience, skills, and placement preferences up to date to improve match relevance."
      />
      <Card className="flex flex-col justify-between gap-6 p-5 sm:flex-row sm:items-center sm:p-6">
        <div className="flex items-start sm:items-center gap-4">
          <DemoAvatar seed="AI" name={studentProfile.name} size="xl" />
          <div>
            <h2 className="text-xl font-bold text-slate-900 sm:text-2xl">{profileForSummary.name || 'Your student profile'}</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              {[profileForSummary.degree, profileForSummary.major].filter(Boolean).join(' · ') || 'Add your academic programme and specialisation'}
            </p>
            <div className="mt-2 space-y-1.5">
              <p className="inline-flex items-center gap-1 text-xs text-slate-500">
                <Mail className="h-3.5 w-3.5 text-slate-400" />
                {profileForSummary.email}
              </p>
              {editing ? (
                <div className="grid gap-3 pt-1 sm:grid-cols-2">
                  <TextField
                    label="Placement start"
                    type="date"
                    value={draft.internshipStartDate || ''}
                    onChange={(event) => setDraft((current) => ({
                      ...current,
                      internshipStartDate: event.target.value,
                      internshipPlacementPeriod: '',
                    }))}
                  />
                  <TextField
                    label="Placement end"
                    type="date"
                    value={draft.internshipEndDate || ''}
                    onChange={(event) => setDraft((current) => ({
                      ...current,
                      internshipEndDate: event.target.value,
                      internshipPlacementPeriod: '',
                    }))}
                  />
                  {draft.internshipPlacementPeriod && (
                    <TextField
                      label="Placement period as stated in CV"
                      value={draft.internshipPlacementPeriod}
                      onChange={(event) => setDraft((current) => ({
                        ...current,
                        internshipPlacementPeriod: event.target.value,
                      }))}
                      className="sm:col-span-2"
                    />
                  )}
                </div>
              ) : placementPeriod ? (
                <p className="text-xs text-slate-500">
                  <span className="font-semibold text-slate-600">Internship placement period:</span>{' '}
                  <span className="font-semibold text-slate-900">{placementPeriod}</span>
                </p>
              ) : null}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-slate-500">
              <span>{profileForSummary.yearOfStudy}</span>
              <span aria-hidden="true">·</span>
              <span>{profileForSummary.graduationStatus}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-col items-stretch gap-4 sm:flex-row sm:items-center">
          <div className="sm:w-56">
            <div className="flex items-center justify-between text-xs mb-1.5">
              <span className="font-semibold text-slate-700">Profile Completeness</span>
              <Badge variant={completeness >= 80 ? 'success' : 'brand'}>{completeness}%</Badge>
            </div>
            <div
              className="h-2 overflow-hidden rounded-full bg-slate-100"
              role="progressbar"
              aria-label="Profile completeness"
              aria-valuenow={completeness}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="h-full bg-[#2563EB] rounded-full transition-all"
                style={{ width: `${completeness}%` }}
              />
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              {studentProfile.cvFileName
                ? 'CV attached · Your profile is ready to use for matching'
                : 'CV upload is optional — add anytime'}
            </p>
          </div>

          {editing ? (
            <div className="flex items-center gap-2">
              <Button
                type="button"
                onClick={() => {
                  setDraft(studentProfile);
                  setEditing(false);
                }}
                variant="outline"
                size="sm"
              >
                Cancel
              </Button>
              <Button
                type="button"
                onClick={handleSave}
                size="sm"
                loading={savingProfile}
              >
                <Save className="w-3.5 h-3.5" />
                <span>Save Changes</span>
              </Button>
            </div>
          ) : (
            <Button
              type="button"
              onClick={() => {
                setDraft(studentProfile);
                setProfileMethodOpen(true);
              }}
              variant="secondary"
              size="sm"
              className="self-start whitespace-nowrap sm:self-center"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Edit Profile</span>
            </Button>
          )}
        </div>
      </Card>

      {reviewNotice && editing && <div role="status" aria-live="polite" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><strong>Review extracted CV details.</strong> {reviewNotice}</div>}
      {isParsingResume && <div role="status" aria-live="polite" className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800">Reading your CV and preparing editable profile fields…</div>}
      {/* Editable Core Information & Career Preferences */}
      <div className="profile-page-layout grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="profile-page-main-column lg:col-span-2 space-y-6">
          {/* Summary & Academic Details */}
          <section className="bg-white rounded-xl border border-slate-200 p-6 space-y-4">
            <h2 className="text-base font-bold text-slate-900">Academic & Career Summary</h2>

            {editing ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <TextField
                    label="Full name"
                    autoComplete="name"
                    value={draft.name}
                    onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                  />
                  <TextField
                    label="University email"
                    type="email"
                    autoComplete="email"
                    value={draft.email}
                    onChange={(e) => setDraft({ ...draft, email: e.target.value })}
                  />
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Academic programme</label>
                    <ProgrammeSelector
                      value={draft.programmeId || ''}
                      onChange={(programmeId, programme) => setDraft({
                        ...draft,
                        programmeId,
                        ...(programme ? { degree: programme.name } : {}),
                      })}
                      required
                    />
                    <p className="mt-1 text-[11px] text-slate-500">The catalogue selection keeps your programme consistent across APU NEXT.</p>
                  </div>
                  <TextField
                    label="Specialisation / Major"
                    value={draft.major}
                    onChange={(e) => setDraft({ ...draft, major: e.target.value })}
                  />
                  <TextField
                    label="Year of study"
                    value={draft.yearOfStudy}
                    onChange={(e) => setDraft({ ...draft, yearOfStudy: e.target.value })}
                  />
                  <div>
                    <label htmlFor="home-country" className="block text-xs font-semibold text-slate-700 mb-1">Home country</label>
                    <select id="home-country" value={draft.homeCountry || ''} onChange={(e) => setDraft({ ...draft, homeCountry: e.target.value })} className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white">
                      <option value="">Prefer not to say</option>
                      {COUNTRY_NAMES.map((country) => <option key={country} value={country}>{country}</option>)}
                    </select>
                    <p className="mt-1 text-[11px] text-slate-500">Career Centre staff can see it on your profile. Their map shows only how many students come from each country.</p>
                  </div>
                  <div className="flex items-center gap-2 pt-6">
                    <input id="open-to-matches" type="checkbox" checked={draft.openToMatches !== false} onChange={(e) => setDraft({ ...draft, openToMatches: e.target.checked })} className="h-4 w-4 rounded border-slate-300 text-blue-600" />
                    <label htmlFor="open-to-matches" className="text-xs font-semibold text-slate-700">Include my profile in opportunity matching</label>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Preferred locations</label>
                    <div className="flex gap-2"><input type="text" list="apu-location-options" value={newLocation} onChange={(e) => setNewLocation(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handleAddLocation(); } }} placeholder="Type one location, e.g. Kuala Lumpur" className="min-w-0 flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300"/><datalist id="apu-location-options"><option value="Kuala Lumpur"/><option value="Petaling Jaya"/><option value="Cyberjaya"/><option value="Selangor"/><option value="Putrajaya"/><option value="Remote"/></datalist><button type="button" onClick={handleAddLocation} className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-bold text-white">Add</button></div>
                    <datalist id="apu-location-options">{['Kuala Lumpur', 'Singapore', 'Riyadh', 'Dubai', 'Doha', 'Jakarta', 'Remote'].map((place) => <option key={place} value={place} />)}</datalist>
                    <p className="mt-1 text-xs text-slate-500">Add each place separately. Choose a suggestion or type another location.</p>
                    {draft.preferredLocations.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{draft.preferredLocations.map((place) => <span key={place} className="inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800">{place}<button type="button" onClick={() => setDraft({ ...draft, preferredLocations: draft.preferredLocations.filter((item) => item !== place) })} aria-label={`Remove ${place}`} className="font-bold hover:text-red-700">×</button></span>)}</div>}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Personal Statement / Bio
                  </label>
                  <textarea
                    rows={3}
                    value={draft.bio}
                    onChange={(e) => setDraft({ ...draft, bio: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
                  />
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <p className="text-sm text-slate-700 leading-relaxed">{studentProfile.bio}</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-slate-100 text-xs">
                  {placementPeriod && <div>
                    <span className="text-slate-400 block">Internship placement period</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">{placementPeriod}</span>
                  </div>}
                  <div>
                    <span className="text-slate-400 block">Current CGPA</span>
                    <span className="font-mono tabular-nums font-semibold text-slate-900 mt-0.5 block">
                      {studentProfile.cgpa}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Preferred Locations</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {studentProfile.preferredLocations.join(' · ')}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Preferred Industries</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {studentProfile.preferredIndustries.join(' · ')}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Projects Section */}
          <section className="bg-white rounded-xl border border-slate-200 p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <FolderGit2 className="w-4 h-4 text-blue-600" />
                <h2 className="text-base font-bold text-slate-900">Academic & Personal Projects</h2>
              </div>
              <button
                type="button"
                onClick={() => setProjectModalOpen(true)}
                className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-blue-50 hover:text-blue-700 text-xs font-semibold text-slate-700 inline-flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Project</span>
              </button>
            </div>

            <div className="divide-y divide-slate-100">
              {(editing ? draft.projects : studentProfile.projects).length === 0 && (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center">
                  <p className="text-sm font-semibold text-slate-800">No projects added yet</p>
                  <p className="mt-1 text-xs text-slate-500">Add a capstone, personal, or open-source project to show practical experience.</p>
                  <Button size="sm" variant="outline" className="mt-3" onClick={() => setProjectModalOpen(true)}>
                    <Plus className="h-4 w-4" /> Add project
                  </Button>
                </div>
              )}
              {(editing ? draft.projects : studentProfile.projects).map((proj) => (
                <div key={proj.id} className="py-4 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      {editing ? <div className="grid gap-2 sm:grid-cols-2"><input aria-label="Project title" value={proj.title} onChange={e=>setDraft({...draft,projects:draft.projects.map(x=>x.id===proj.id?{...x,title:e.target.value}:x)})} className="rounded border px-2 py-1 text-xs"/><input aria-label="Project role" value={proj.role} onChange={e=>setDraft({...draft,projects:draft.projects.map(x=>x.id===proj.id?{...x,role:e.target.value}:x)})} className="rounded border px-2 py-1 text-xs"/><input aria-label="Project technology stack" value={proj.techStack.join(', ')} onChange={e=>setDraft({...draft,projects:draft.projects.map(x=>x.id===proj.id?{...x,techStack:e.target.value.split(',').map(v=>v.trim()).filter(Boolean)}:x)})} className="rounded border px-2 py-1 text-xs sm:col-span-2"/></div> : <><h3 className="text-sm font-bold text-slate-900">{proj.title}</h3><p className="text-xs text-slate-500 mt-0.5">{proj.role} · {proj.techStack.join(' / ')}</p></>}
                    </div>
                  </div>
                  {editing ? <textarea aria-label="Project summary" value={proj.summary} onChange={e=>setDraft({...draft,projects:draft.projects.map(x=>x.id===proj.id?{...x,summary:e.target.value}:x)})} className="mt-2 w-full rounded border px-2 py-1 text-xs" rows={2}/> : <p className="text-xs text-slate-600 mt-2 leading-relaxed">{proj.summary}</p>}
                </div>
              ))}
            </div>
          </section>

          {/* Education & Work Experience */}
          <div className="profile-entry-sections grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-white rounded-xl border border-slate-200 p-6">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <GraduationCap className="w-4 h-4 text-blue-600" />
                  <h2 className="text-sm font-bold text-slate-900">Education</h2>
                </div>
                {editing && <Button type="button" size="sm" variant="outline" onClick={addEducation}><Plus className="h-3.5 w-3.5" /> Add education</Button>}
              </div>
              {(editing ? draft.education : studentProfile.education).length === 0 && (
                <p className="text-sm text-slate-500">{editing ? 'Add an education entry to complete this section.' : 'No education details have been added to this profile yet.'}</p>
              )}
              {(editing ? draft.education : studentProfile.education).map((edu) => (
                <article key={edu.id} className="mb-3 rounded-lg border border-slate-100 bg-slate-50 p-3 last:mb-0">
                  {editing ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between">
                        <h3 className="text-xs font-bold text-slate-800">Education entry</h3>
                        <button type="button" onClick={() => setDraft((current) => ({ ...current, education: current.education.filter((item) => item.id !== edu.id) }))} aria-label={`Remove education entry at ${edu.institution || 'this institution'}`} className="rounded p-1 text-slate-400 hover:bg-white hover:text-red-600">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                      <div className="grid gap-3 lg:grid-cols-2">
                        <TextField label="Institution" value={edu.institution || ''} onChange={(event) => updateEducation(edu.id, { institution: event.target.value })} />
                        <TextField label="Qualification" value={edu.qualification || ''} onChange={(event) => updateEducation(edu.id, { qualification: event.target.value })} />
                        <TextField label="Programme / Major" value={edu.programme || ''} onChange={(event) => updateEducation(edu.id, { programme: event.target.value })} />
                        <TextField label="Location" value={edu.location || ''} onChange={(event) => updateEducation(edu.id, { location: event.target.value })} />
                        <TextField label="Start date" type="date" value={edu.startDate || ''} onChange={(event) => updateEducation(edu.id, { startDate: event.target.value, period: '' })} />
                        <TextField label="End date / Expected graduation" type="date" hint="Optional while studying" value={edu.endDate || ''} onChange={(event) => updateEducation(edu.id, { endDate: event.target.value, period: '' })} />
                        <TextField label="Grade (optional)" value={edu.grade || ''} onChange={(event) => updateEducation(edu.id, { grade: event.target.value })} />
                      </div>
                      <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                        <input
                          type="checkbox"
                          checked={edu.currentlyStudying ?? isCurrentPeriod(edu.period)}
                          onChange={(event) => updateEducation(edu.id, { currentlyStudying: event.target.checked, period: '' })}
                          className="h-4 w-4 rounded border-slate-300 text-blue-600"
                        />
                        Currently studying
                      </label>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700">Description</label>
                        <textarea aria-label="Education description" value={edu.description || ''} onChange={(event) => updateEducation(edu.id, { description: event.target.value })} rows={2} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-1">
                      <ProfileDetail label="Institution" value={edu.institution} />
                      <ProfileDetail label="Qualification" value={edu.qualification} />
                      <ProfileDetail label="Programme / Major" value={edu.programme} />
                      <ProfileDetail label="Location" value={edu.location} />
                      <ProfileDetail label="Dates" value={formatEntryPeriod(edu.startDate, edu.endDate, edu.currentlyStudying ?? isCurrentPeriod(edu.period), edu.period)} />
                      <ProfileDetail label="Grade" value={edu.grade} />
                      <ProfileDetail label="Description" value={edu.description} />
                    </div>
                  )}
                </article>
              ))}
            </section>

            <section className="bg-white rounded-xl border border-slate-200 p-6">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Briefcase className="w-4 h-4 text-blue-600" />
                  <h2 className="text-sm font-bold text-slate-900">Work & Campus Experience</h2>
                </div>
                {editing && <Button type="button" size="sm" variant="outline" onClick={addExperience}><Plus className="h-3.5 w-3.5" /> Add experience</Button>}
              </div>
              {(editing ? draft.workExperience : studentProfile.workExperience).length === 0 && (
                <p className="text-sm text-slate-500">{editing ? 'Add a work experience entry to complete this section.' : 'No work or campus experience has been added yet.'}</p>
              )}
              {(editing ? draft.workExperience : studentProfile.workExperience).map((exp) => (
                <article key={exp.id} className="mb-3 rounded-lg border border-slate-100 bg-slate-50 p-3 last:mb-0">
                  {editing ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between">
                        <h3 className="text-xs font-bold text-slate-800">Work experience entry</h3>
                        <button type="button" onClick={() => setDraft((current) => ({ ...current, workExperience: current.workExperience.filter((item) => item.id !== exp.id) }))} aria-label={`Remove work experience at ${exp.organization || 'this company'}`} className="rounded p-1 text-slate-400 hover:bg-white hover:text-red-600">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                      <div className="grid gap-3 lg:grid-cols-2">
                        <TextField label="Job title" value={exp.role || ''} onChange={(event) => updateExperience(exp.id, { role: event.target.value })} />
                        <TextField label="Company" value={exp.organization || ''} onChange={(event) => updateExperience(exp.id, { organization: event.target.value })} />
                        <TextField label="Employment type" value={exp.employmentType || ''} onChange={(event) => updateExperience(exp.id, { employmentType: event.target.value })} />
                        <TextField label="Location" value={exp.location || ''} onChange={(event) => updateExperience(exp.id, { location: event.target.value })} />
                        <div>
                          <label className="ui-field__label" htmlFor={`work-arrangement-${exp.id}`}>Work arrangement</label>
                          <select id={`work-arrangement-${exp.id}`} aria-label="Work arrangement" value={exp.workArrangement || ''} onChange={(event) => updateExperience(exp.id, { workArrangement: event.target.value })} className="ui-field__control">
                            <option value="">Select arrangement</option>
                            <option value="On-site">On-site</option>
                            <option value="Remote">Remote</option>
                            <option value="Hybrid">Hybrid</option>
                          </select>
                        </div>
                        <TextField label="Start date" type="date" value={exp.startDate || ''} onChange={(event) => updateExperience(exp.id, { startDate: event.target.value, period: '' })} />
                        <TextField label="End date" type="date" hint="Optional while working" value={exp.endDate || ''} onChange={(event) => updateExperience(exp.id, { endDate: event.target.value, period: '' })} />
                      </div>
                      <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                        <input
                          type="checkbox"
                          checked={exp.currentlyWorking ?? isCurrentPeriod(exp.period)}
                          onChange={(event) => updateExperience(exp.id, { currentlyWorking: event.target.checked, period: '' })}
                          className="h-4 w-4 rounded border-slate-300 text-blue-600"
                        />
                        Currently working
                      </label>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700">Description</label>
                        <textarea aria-label="Work experience description" value={exp.summary || ''} onChange={(event) => updateExperience(exp.id, { summary: event.target.value })} rows={3} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-1">
                      <ProfileDetail label="Job title" value={exp.role} />
                      <ProfileDetail label="Company" value={exp.organization} />
                      <ProfileDetail label="Employment type" value={exp.employmentType} />
                      <ProfileDetail label="Location" value={exp.location} />
                      <ProfileDetail label="Work arrangement" value={exp.workArrangement} />
                      <ProfileDetail label="Dates" value={formatEntryPeriod(exp.startDate, exp.endDate, exp.currentlyWorking ?? isCurrentPeriod(exp.period), exp.period)} />
                      <ProfileDetail label="Description" value={exp.summary} />
                    </div>
                  )}
                </article>
              ))}
            </section>
          </div>
        </div>

        {/* Right Column: Optional CV Upload, Skills, Interests, Certifications */}
        <div className="space-y-6">
          {/* Optional CV Upload Card */}
          <section className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <FileText className="w-4 h-4 text-blue-600" />
                <h2 className="text-sm font-bold text-slate-900">Resume / CV (Optional)</h2>
              </div>
            </div>
            <p className="text-xs text-slate-500 leading-relaxed mb-4">
              A text-based PDF or DOCX is read to suggest profile fields. Review them before saving. Scanned image-only CVs are not supported.
            </p>

            {studentProfile.cvFileName ? (
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2 mb-3">
                <div className="min-w-0">
                  <p className="text-xs font-bold text-slate-900 truncate flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span className="truncate">{studentProfile.cvFileName}</span>
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Updated {studentProfile.cvUpdatedDate} · The original CV is stored securely with your profile.
                  </p>
                  {cvFileUrl && <a href={cvFileUrl} target="_blank" rel="noreferrer" className="mt-2 inline-flex text-[11px] font-semibold text-blue-700 hover:underline">Open selected CV</a>}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (cvFileUrl) URL.revokeObjectURL(cvFileUrl);
                    setCvFileUrl(null);
                    const cleared = { ...studentProfile, cvFileName: null, cvUpdatedDate: null };
                    setDraft(cleared);
                    updateStudentProfile(cleared);
                    showToast('CV removed from profile');
                  }}
                  className="p-1.5 rounded text-slate-400 hover:text-red-600"
                  aria-label="Remove CV"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ) : null}

            <label className="w-full py-2.5 px-4 rounded-lg border border-dashed border-slate-300 hover:border-blue-500 hover:bg-blue-50/40 text-xs font-semibold text-slate-700 flex items-center justify-center gap-2 cursor-pointer transition-colors">
              <Upload className="w-4 h-4 text-blue-600" />
              <span>{studentProfile.cvFileName ? 'Replace CV (PDF / DOCX)' : 'Upload CV (PDF / DOCX)'}</span>
              <input
                type="file"
                accept=".pdf,.docx"
                ref={cvInputRef}
                onChange={handleResumeUpload}
                className="hidden"
              />
            </label>
          </section>

          {/* Skills */}
          <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            <div>
              <h2 className="text-sm font-bold text-slate-900 mb-2">Technical & Professional Skills</h2>
              <div className="flex flex-wrap gap-1.5">
                {(editing ? draft.skills : studentProfile.skills).map((skill) => (
                  <Badge key={skill} variant="neutral" className="rounded-md normal-case">
                    <span>{skill}</span>
                    {editing && (
                      <button
                        type="button"
                        onClick={() =>
                          setDraft({
                            ...draft,
                            skills: draft.skills.filter((s) => s !== skill),
                          })
                        }
                        className="text-slate-400 hover:text-red-600"
                      >
                        ×
                      </button>
                    )}
                  </Badge>
                ))}
              </div>
              {(editing ? draft.skills : studentProfile.skills).length === 0 && (
                <p className="text-xs text-slate-500">Add skills you can demonstrate in projects, coursework, or experience.</p>
              )}
              {editing && (
                <div className="mt-2.5 flex gap-2">
                  <input
                    type="text"
                    value={newSkill}
                    onChange={(e) => setNewSkill(e.target.value)}
                    placeholder="Add skill (e.g. Docker)"
                    className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-300"
                  />
                  <Button
                    type="button"
                    onClick={handleAddSkill}
                    size="sm"
                  >
                    Add
                  </Button>
                </div>
              )}
            </div>

          </section>

          {/* Certifications */}
          <section className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center gap-2 mb-3">
              <Award className="w-4 h-4 text-blue-600" />
              <h2 className="text-sm font-bold text-slate-900">Certifications</h2>
            </div>
            <div className="space-y-3">
              {(editing ? draft.certifications : studentProfile.certifications).length === 0 && (
                <p className="text-sm text-slate-500">No certifications added yet. Include relevant credentials when available.</p>
              )}
              {(editing ? draft.certifications : studentProfile.certifications).map((cert) => (
                <div key={cert.id} className="text-xs">
                  {editing ? <div className="grid gap-2 sm:grid-cols-3"><input aria-label="Certificate name" value={cert.name} onChange={e=>setDraft({...draft,certifications:draft.certifications.map(x=>x.id===cert.id?{...x,name:e.target.value}:x)})} className="rounded border px-2 py-1"/><input aria-label="Certificate issuer" value={cert.issuer} onChange={e=>setDraft({...draft,certifications:draft.certifications.map(x=>x.id===cert.id?{...x,issuer:e.target.value}:x)})} className="rounded border px-2 py-1"/><input aria-label="Certificate date" value={cert.date} onChange={e=>setDraft({...draft,certifications:draft.certifications.map(x=>x.id===cert.id?{...x,date:e.target.value}:x)})} className="rounded border px-2 py-1"/></div> : <><p className="font-bold text-slate-900">{cert.name}</p><p className="text-slate-500">{cert.issuer} · {cert.date}</p></>}
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>

      <Modal open={profileMethodOpen} onClose={() => setProfileMethodOpen(false)} title="Choose how to update your profile" subtitle="Start with your CV or enter details yourself.">
        <div className="grid gap-3 sm:grid-cols-2"><button type="button" onClick={() => { setDraft(studentProfile); setEditing(true); setProfileMethodOpen(false); setReviewNotice(''); }} className="rounded-xl border border-slate-200 p-5 text-left hover:border-blue-400 hover:bg-blue-50"><strong className="block text-sm text-slate-900">Edit saved profile</strong><span className="mt-1 block text-xs text-slate-600">Continue editing your saved CV details without uploading again.</span></button><button type="button" onClick={() => cvInputRef.current?.click()} className="rounded-xl border border-slate-200 p-5 text-left hover:border-blue-400 hover:bg-blue-50"><strong className="block text-sm text-slate-900">Replace CV and extract again</strong><span className="mt-1 block text-xs text-slate-600">Upload a newer CV, review the suggested fields, then save your changes.</span></button></div>
      </Modal>

      {/* Add Project Modal */}
      <Modal
        open={projectModalOpen}
        onClose={() => setProjectModalOpen(false)}
        title="Add Portfolio Project"
        subtitle="Showcase capstone, hackathon, or open-source engineering work."
      >
        <form onSubmit={handleAddProject} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Project Title *</label>
            <input
              type="text"
              required
              value={projTitle}
              onChange={(e) => setProjTitle(e.target.value)}
              placeholder="e.g. Smart Campus Crowd Occupancy Predictor"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Your Role</label>
              <input
                type="text"
                value={projRole}
                onChange={(e) => setProjRole(e.target.value)}
                placeholder="Backend & ML Lead"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Tech Stack (comma separated)
              </label>
              <input
                type="text"
                value={projStack}
                onChange={(e) => setProjStack(e.target.value)}
                placeholder="Python, FastAPI, React"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Project Summary & Measurable Outcome *
            </label>
            <textarea
              rows={3}
              required
              value={projSummary}
              onChange={(e) => setProjSummary(e.target.value)}
              placeholder="Describe what you built and the outcome..."
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setProjectModalOpen(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-[#2563EB] text-white text-xs font-semibold"
            >
              Save Project
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
