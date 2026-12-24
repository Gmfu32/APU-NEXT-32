import React from 'react';

/** An orange "Demo" badge for sample records from the demo seed, styled like the status badges it sits beside. */
export const DemoTag: React.FC<{ show?: boolean; onDark?: boolean; className?: string }> = ({ show = true, onDark = false, className = 'ml-1.5' }) => show
  ? <span title="Sample record from the demo seed" className={`${className} inline-block shrink-0 rounded-full px-2 py-0.5 align-middle text-[10px] font-bold ${onDark ? 'bg-orange-400/20 text-orange-200' : 'bg-orange-50 text-orange-700'}`}>Demo</span>
  : null;
