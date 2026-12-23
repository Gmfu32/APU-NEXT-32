export const DISCOVERY_PROGRAMS = [
  { label: 'Software Engineering', careerjetProgrammeId: 'software-engineering' },
  { label: 'Information Technology', careerjetProgrammeId: 'information-technology-cloud-computing' },
  { label: 'Artificial Intelligence', careerjetProgrammeId: 'computer-science-intelligent-systems' },
  { label: 'Data Science/Analytics', careerjetProgrammeId: 'data-analytics' },
] as const;

export const DISCOVERY_LOCATIONS = ['Singapore', 'Kuala Lumpur', 'Riyadh', 'Dubai'] as const;

export type DiscoveryProgram = (typeof DISCOVERY_PROGRAMS)[number]['label'];
export type DiscoveryLocation = (typeof DISCOVERY_LOCATIONS)[number];
