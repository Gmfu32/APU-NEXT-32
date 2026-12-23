import React from 'react';

interface CareerGuidancePlaceholderProps {
  title: string;
  description: string;
  sectionDescription: string;
}

const CareerGuidancePlaceholder: React.FC<CareerGuidancePlaceholderProps> = ({
  title,
  description,
  sectionDescription,
}) => (
  <div className="mx-auto max-w-5xl space-y-6">
    <header>
      <p className="text-xs font-bold uppercase tracking-[.16em] text-blue-700">Career Guidance</p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">{title}</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">{description}</p>
    </header>
    <section
      aria-label={title}
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <p className="text-sm leading-6 text-slate-600">{sectionDescription}</p>
    </section>
  </div>
);

export const CareerSupportPage: React.FC = () => (
  <CareerGuidancePlaceholder
    title="Career Support"
    description="Career Centre and peer support information will be available here."
    sectionDescription="The Career Support page is ready for its future content."
  />
);

export const CareerRequestsPage: React.FC = () => (
  <CareerGuidancePlaceholder
    title="My Requests"
    description="A place to review your career guidance requests."
    sectionDescription="Your submitted requests will be shown here in a future update."
  />
);
