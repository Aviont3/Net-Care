import React from 'react';
import { LegalLinks } from '@/components/legal/LegalLinks';

/** Page frame for signing in, activating an account and resetting a password. */
export const AuthCard: React.FC<{ title: string; intro?: string; children: React.ReactNode }> = ({ title, intro, children }) => (
  <main className="min-h-screen bg-gradient-to-br from-primary-50 to-secondary-50 flex items-center justify-center py-8 px-4">
    <div className="w-full max-w-md">
      <div className="mb-6 text-center">
        <p className="text-2xl font-bold text-primary-900 sm:text-3xl">Netta's Bounce Around</p>
        <h1 className="mt-2 text-xl font-semibold text-gray-900">{title}</h1>
        {intro && <p className="mt-2 text-gray-600">{intro}</p>}
      </div>
      <div className="card">{children}</div>
      <LegalLinks className="mt-6" />
    </div>
  </main>
);
