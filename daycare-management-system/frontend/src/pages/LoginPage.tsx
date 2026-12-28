import React, { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { AuthCard } from '@/components/account/AuthCard';
import { useAuth } from '@/context/AuthContext';
import { errorText } from '@/utils/errors';
import { kioskLock } from '@/services/kioskLock';

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const reason = new URLSearchParams(location.search).get('reason');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await login({ username: email.trim(), password });
      kioskLock.off(); // they just typed their password
      // Back to the page they wanted, filters and tabs included.
      const from = (location.state as { from?: { pathname: string; search?: string } } | null)?.from;
      navigate(from ? from.pathname + (from.search ?? '') : '/dashboard', { replace: true });
    } catch (err) {
      setError(errorText(err, 'Could not sign in. Please try again.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthCard title="Sign in">
      <form className="space-y-5" onSubmit={handleSubmit}>
        {(reason === 'idle' || reason === 'expired') && !error && (
          <p className="rounded-md bg-blue-50 p-4 text-sm text-blue-800">
            {reason === 'idle'
              ? "You were signed out after a while with no activity, to keep children's records private."
              : 'Your session ended. Please sign in again.'}
          </p>
        )}
        {error && <p role="alert" className="rounded-md bg-red-50 p-4 text-sm font-medium text-red-800">{error}</p>}
        <div>
          <label htmlFor="username" className="mb-2 block text-sm font-medium text-gray-700">Email Address</label>
          <input id="username" name="username" type="email" autoComplete="username" required className="input"
            value={email} onChange={e => { setEmail(e.target.value); setError(''); }} />
        </div>
        <div>
          <div className="mb-2 flex items-center justify-between">
            <label htmlFor="password" className="text-sm font-medium text-gray-700">Password</label>
            <Link to="/forgot-password" className="text-sm font-medium text-primary-600 hover:underline">Forgot password?</Link>
          </div>
          <input id="password" name="password" type="password" autoComplete="current-password" required className="input"
            value={password} onChange={e => { setPassword(e.target.value); setError(''); }} />
        </div>
        <button type="submit" disabled={loading} className="btn btn-primary w-full disabled:cursor-not-allowed disabled:opacity-50">
          {loading ? 'Signing in…' : 'Sign in'}
        </button>
        <p className="text-center text-sm text-gray-600">
          No account yet? <Link to="/register" className="font-medium text-primary-600 hover:underline">How to get one</Link>
        </p>
      </form>
    </AuthCard>
  );
};
