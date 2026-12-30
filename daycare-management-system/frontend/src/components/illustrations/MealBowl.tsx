import React from 'react';

/** Flat CACFP bowl. Decorative only; hide on small screens. */
export const MealBowl: React.FC<{ className?: string }> = ({ className }) => (
  <svg
    className={className}
    viewBox="0 0 190 130"
    width="100%"
    height="100%"
    preserveAspectRatio="xMaxYMid meet"
    aria-hidden="true"
  >
    <circle cx="140" cy="62" r="44" fill="#D5E8F8" />
    <path d="M104 66 h74 a37 37 0 0 1 -74 0z" fill="#FF8A4C" />
    <circle cx="124" cy="56" r="9" fill="#E4572E" />
    <circle cx="143" cy="52" r="9" fill="#7FB069" />
    <circle cx="160" cy="57" r="8" fill="#F2C14E" />
    <rect x="100" y="62" width="82" height="6" rx="3" fill="#E06A30" />
  </svg>
);
