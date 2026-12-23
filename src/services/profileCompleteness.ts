import { StudentProfile } from '../types';

export function getProfileCompleteness(profile: StudentProfile): number {
  let score = 0;
  if (profile.name && profile.email) score += 20;
  if (profile.bio.length > 30) score += 15;
  if (profile.skills.length >= 4) score += 15;
  if (profile.projects.length >= 1) score += 15;
  if (profile.certifications.length >= 1) score += 10;
  if (profile.workExperience.length >= 1) score += 10;
  if (profile.cvFileName) score += 15;
  return Math.min(100, score);
}
