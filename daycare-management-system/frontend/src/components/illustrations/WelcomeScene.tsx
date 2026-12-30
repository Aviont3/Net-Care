import React from 'react';

/** Flat welcome drawing: hills, sun, clouds. Decorative only. */
export const WelcomeScene: React.FC<{ className?: string }> = ({ className }) => (
  <svg
    className={className}
    viewBox="0 0 330 150"
    width="100%"
    height="100%"
    preserveAspectRatio="xMaxYMax meet"
    aria-hidden="true"
  >
    <path d="M0 150 C60 110 120 128 180 104 C230 84 280 100 330 78 L330 150 Z" fill="#F6B26B" />
    <path d="M120 150 C170 124 230 132 330 112 L330 150 Z" fill="#7FB069" />
    <circle cx="262" cy="52" r="30" fill="#FF8A4C" />
    <g stroke="#FF8A4C" strokeWidth="5" strokeLinecap="round">
      <path d="M262 8v8M262 88v8M218 52h8M298 52h8M231 21l6 6M287 77l6 6M231 83l6-6M287 27l6-6" />
    </g>
    <circle cx="252" cy="50" r="3" fill="#3A1A06" />
    <circle cx="272" cy="50" r="3" fill="#3A1A06" />
    <path d="M253 60c5 5 13 5 18 0" stroke="#3A1A06" strokeWidth="3" fill="none" strokeLinecap="round" />
    <ellipse cx="170" cy="40" rx="26" ry="12" fill="#fff" />
    <ellipse cx="186" cy="34" rx="16" ry="12" fill="#fff" />
    <path d="M150 78 q6 -7 12 0 q6 -7 12 0" stroke="#3E7CB1" strokeWidth="3" fill="none" strokeLinecap="round" />
  </svg>
);
