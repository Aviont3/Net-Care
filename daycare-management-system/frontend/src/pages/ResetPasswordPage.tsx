import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { AuthCard } from '@/components/account/AuthCard';
import { NewPasswordForm } from '@/components/account/NewPasswordForm';
import { useLinkToken } from '@/hooks/useLinkToken';
import { accountService } from '@/services/accountService';
import { clearSession } from '@/services/session';

export const ResetPasswordPage: React.FC = () => {
  const token = useLinkToken();
  const [done, setDone] = useState(false);

  if (done) {
    return (
      <AuthCard title="Password saved">
        <p className="text-gray-700">You were signed out everywhere else. Sign in with your new password.</p>
        {/* A full page load, so nothing from an earlier session stays in memory. */}
        <a href="/login" className="btn btn-primary mt-5 block w-full text-center">Sign in</a>
      </AuthCard>
    );
  }
  if (!token) {
    return (
      <AuthCard title="Link not found">
        <p className="text-gray-700">Open the full link from your email or message, or ask for a new one.</p>
        <Link to="/forgot-password" className="btn btn-primary mt-5 block w-full text-center">Get a new link</Link>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Choose a password">
      <NewPasswordForm submitLabel="Save password" onSubmit={async password => {
        await accountService.resetPassword(token, password);
        clearSession();
        setDone(true);
      }} />
      <p className="mt-4 text-center text-sm">
        <Link to="/forgot-password" className="font-medium text-primary-600 hover:underline">Get a new link</Link>
      </p>
    </AuthCard>
  );
};
