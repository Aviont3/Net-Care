import React, { useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import { AuthCard } from '@/components/account/AuthCard';
import { NewPasswordForm } from '@/components/account/NewPasswordForm';
import { useLinkToken } from '@/hooks/useLinkToken';
import { accountService } from '@/services/accountService';

/** Parents open their portal account here, with the invite link their center sends. */
export const RegisterPage: React.FC = () => {
  const code = useLinkToken();
  const [params] = useSearchParams();
  const [email, setEmail] = useState('');
  const plan = params.get('plan');

  if (email) {
    return (
      <AuthCard title="Your account is ready">
        <p className="text-gray-700">Sign in with <strong className="break-all">{email}</strong> and the password you just chose.</p>
        <Link to="/login" className="btn btn-primary mt-5 block w-full text-center">Sign in</Link>
      </AuthCard>
    );
  }

  if (!code && plan) {
    return <Navigate to={`/start-trial?plan=${encodeURIComponent(plan)}`} replace />;
  }

  if (!code) {
    return (
      <AuthCard title="Get an account">
        <div className="space-y-4 text-gray-700">
          <p><strong className="text-gray-900">Parents:</strong> ask your center for an invite link. It opens this page and lets you choose a password.</p>
          <p><strong className="text-gray-900">Staff:</strong> ask your center's admin to add you in Settings. They will send you a link.</p>
          <p><strong className="text-gray-900">Directors:</strong> to start Net Care for your program, <Link to="/start-trial" className="font-medium text-primary-600 hover:underline">request a trial</Link>.</p>
        </div>
        <Link to="/login" className="btn btn-primary mt-6 block w-full text-center">Back to sign in</Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Set up your parent account" intro="Choose a password to see your child's day, messages and bills.">
      <NewPasswordForm submitLabel="Create account"
        onSubmit={async password => setEmail((await accountService.activateParent(code, password)).email)} />
      <p className="mt-4 text-center text-sm text-gray-500">
        By creating an account you agree to the <Link to="/terms" className="underline">Terms of Service</Link> and{' '}
        <Link to="/privacy" className="underline">Privacy Policy</Link>.
      </p>
    </AuthCard>
  );
};
