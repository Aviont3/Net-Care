import React from 'react';
import { Link } from 'react-router-dom';

/** Terms / Privacy links for footers and sign-up. */
export const LegalLinks: React.FC<{ className?: string }> = ({ className = '' }) => (
  <nav aria-label="Legal" className={`flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm text-gray-500 ${className}`}>
    <Link to="/terms" className="hover:text-gray-700 hover:underline">Terms of Service</Link>
    <Link to="/privacy" className="hover:text-gray-700 hover:underline">Privacy Policy</Link>
    <Link to="/pricing" className="hover:text-gray-700 hover:underline">Pricing</Link>
  </nav>
);
