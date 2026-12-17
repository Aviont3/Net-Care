import React from 'react';
import { Link } from 'react-router-dom';
import { LEGAL } from '@/config/legal';
import { LegalLinks } from './LegalLinks';

/** Shows a [placeholder] value highlighted so unfinished blanks are obvious. */
export const Blank: React.FC<{ value: string }> = ({ value }) =>
  /\[[^\]]+\]/.test(value)
    ? <mark className="rounded bg-amber-100 px-1 text-amber-900">{value}</mark>
    : <>{value}</>;

export const Section: React.FC<{ id: string; title: string; children: React.ReactNode }> = ({ id, title, children }) => (
  <section id={id} className="scroll-mt-6">
    <h2 className="mt-10 text-xl font-semibold text-gray-900">{title}</h2>
    <div className="mt-3 space-y-3 text-gray-700 leading-relaxed">{children}</div>
  </section>
);

export const LegalDocument: React.FC<{ title: string; intro: React.ReactNode; children: React.ReactNode }> = ({ title, intro, children }) => (
  <div className="min-h-screen bg-gray-50">
    <header className="border-b border-gray-200 bg-white">
      <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-4">
        <Link to="/pricing" className="flex items-center gap-2 font-semibold text-gray-900">
          <img src="/icons/favicon-32.png" alt="" className="h-7 w-7" />
          {LEGAL.companyName}
        </Link>
        <Link to="/login" className="text-sm font-medium text-primary-600 hover:text-primary-500">Sign in</Link>
      </div>
    </header>

    <main className="mx-auto max-w-3xl px-4 py-10">
      {LEGAL.draft && (
        <div role="note" className="mb-8 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>Draft for legal review.</strong> This document has not been reviewed by a lawyer yet and is not
          in effect. Highlighted text in brackets still needs to be filled in.
        </div>
      )}
      <h1 className="text-3xl font-bold text-gray-900">{title}</h1>
      <p className="mt-2 text-sm text-gray-500">
        Effective <Blank value={LEGAL.effectiveDate} /> · Last updated {LEGAL.lastUpdated}
      </p>
      <div className="mt-6 text-gray-700 leading-relaxed">{intro}</div>
      {children}
    </main>

    <footer className="border-t border-gray-200 bg-white py-6">
      <LegalLinks />
    </footer>
  </div>
);
