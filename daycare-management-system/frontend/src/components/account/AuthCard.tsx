import React from 'react';
import { LegalLinks } from '@/components/legal/LegalLinks';

/** Page frame for signing in, activating an account and resetting a password. */
export const AuthCard: React.FC<{ title: string; intro?: string; children: React.ReactNode }> = ({ title, intro, children }) => (
  <main className="min-h-screen bg-canvas flex items-center justify-center py-8 px-4">
    <div className="w-full max-w-md">
      <div className="mb-6 text-center">
        <p className="text-[25px] font-extrabold tracking-[-0.015em] text-ink">Netta's Bounce Around</p>
        <h1 className="mt-2 text-xl font-extrabold text-ink">{title}</h1>
        {intro && <p className="mt-2 text-muted">{intro}</p>}
      </div>
      <div className="ui-card p-6">{children}</div>
      <LegalLinks className="mt-6" />
    </div>
  </main>
);
