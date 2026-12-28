import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { AuthCard } from '@/components/account/AuthCard';
import { accountService } from '@/services/accountService';
import { errorText } from '@/utils/errors';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<'sent' | 'email-off' | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setError('');
    try {
      const { email_enabled } = await accountService.forgotPassword(email.trim());
      setResult(email_enabled ? 'sent' : 'email-off');
    } catch (err) {
      setError(errorText(err, 'Could not send the link. Please try again.'));
    } finally {
      setSending(false);
    }
  };

  const back = <Link to="/login" className="btn btn-primary mt-6 block w-full text-center">Back to sign in</Link>;

  if (result === 'sent') {
    return (
      <AuthCard title="Check your email">
        <p className="text-gray-700">
          If <strong className="break-all">{email.trim()}</strong> has an account, a link to choose a new password is on its way. It works for 30 minutes.
        </p>
        <p className="mt-3 text-gray-700">Nothing after a few minutes? Check your spam folder, or ask your center's admin for a link.</p>
        {back}
      </AuthCard>
    );
  }
  if (result === 'email-off') {
    return (
      <AuthCard title="Ask your center for a link">
        <p className="text-gray-700">This center doesn't send reset emails yet. Your center's admin can create a password link for you in Net Care.</p>
        {back}
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Forgot your password?" intro="Enter your email and we'll send you a link to choose a new one.">
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label htmlFor="email" className="mb-2 block text-sm font-medium text-gray-700">Email</label>
          <input id="email" type="email" autoComplete="email" required className="input" value={email} onChange={e => setEmail(e.target.value)} />
        </div>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button type="submit" disabled={sending} className="btn btn-primary w-full disabled:opacity-50">{sending ? 'Sending…' : 'Send link'}</button>
      </form>
      <p className="mt-4 text-center text-sm"><Link to="/login" className="font-medium text-primary-600 hover:underline">Back to sign in</Link></p>
    </AuthCard>
  );
};
