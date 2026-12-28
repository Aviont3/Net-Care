import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { LegalLinks } from '@/components/legal/LegalLinks';
import { PLANS, TRIAL_DAYS, type Plan } from '@/config/pricing';
import api from '@/services/api';
import { errorText } from '@/utils/errors';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const field = 'mt-1 w-full min-w-0 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-2 focus:ring-primary-500';

function planFromQuery(id: string | null): Plan {
  return PLANS.find(p => p.id === id) ?? PLANS[0];
}

/** Public trial / contact request. Provider accounts are set up by the Net Care team. */
export const StartTrialPage: React.FC = () => {
  const [params] = useSearchParams();
  const initial = planFromQuery(params.get('plan'));
  const contact = params.get('plan') === 'multisite' || initial.monthly === null;

  const [planId, setPlanId] = useState<Plan['id']>(initial.id);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [program, setProgram] = useState('');
  const [phone, setPhone] = useState('');
  const [message, setMessage] = useState('');
  const [website, setWebsite] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !program.trim()) {
      setError('Please enter your name and the name of your program.');
      return;
    }
    if (!EMAIL_RE.test(email.trim())) {
      setError('Please enter a valid email address so we can reach you.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      const { data } = await api.post<{ message: string }>('/api/v1/public/trial-requests', {
        name: name.trim(),
        email: email.trim(),
        program_name: program.trim(),
        plan: planId,
        phone: phone.trim() || undefined,
        message: message.trim() || undefined,
        website,
      });
      setDone(data.message);
    } catch (err) {
      setError(errorText(err, 'Could not send your request. Please try again.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Link to="/pricing" className="text-lg font-bold text-gray-900">Net Care</Link>
        <Link to="/login" className="text-sm font-medium text-primary-600 hover:text-primary-700">Sign in</Link>
      </header>

      <main className="mx-auto max-w-xl px-6 pb-16">
        {done ? (
          <div className="rounded-2xl border border-gray-200 bg-white p-6 text-center shadow-sm md:p-8">
            <h1 className="text-2xl font-bold text-gray-900">Thank you!</h1>
            <p className="mt-3 text-gray-700">{done}</p>
            <p className="mt-6 text-sm text-gray-600">
              Already have an account? <Link to="/login" className="font-medium text-primary-600 hover:underline">Sign in</Link>
            </p>
          </div>
        ) : (
          <form onSubmit={submit} className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm md:p-8">
            <h1 className="text-2xl font-bold text-gray-900">
              {contact ? 'Talk to us about Multi-site' : `Start your ${TRIAL_DAYS}-day free trial`}
            </h1>
            <p className="mt-2 text-sm text-gray-600">
              Parent and staff accounts open from an invite link. To start Net Care for your program, send a trial request and we will set you up. No card needed.
            </p>

            {error && <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

            <label className="mt-5 block text-sm font-medium text-gray-700">
              Plan
              <select className={field} value={planId} onChange={e => setPlanId(e.target.value as Plan['id'])}>
                {PLANS.map(p => <option key={p.id} value={p.id}>{p.name}{p.monthly === null ? '' : ` · $${p.monthly}/month`}</option>)}
              </select>
            </label>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Your name
              <input required maxLength={100} className={field} value={name} onChange={e => setName(e.target.value)} autoComplete="name" />
            </label>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Work email
              <input required type="email" maxLength={255} className={field} value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" />
            </label>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Program name
              <input required maxLength={150} className={field} value={program} onChange={e => setProgram(e.target.value)} />
            </label>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Phone <span className="font-normal text-gray-500">(optional)</span>
              <input type="tel" maxLength={20} className={field} value={phone} onChange={e => setPhone(e.target.value)} autoComplete="tel" />
            </label>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Anything we should know? <span className="font-normal text-gray-500">(optional)</span>
              <textarea maxLength={2000} rows={3} className={field} value={message} onChange={e => setMessage(e.target.value)} />
            </label>

            <div aria-hidden="true" style={{ position: 'absolute', left: '-10000px', width: 1, height: 1, overflow: 'hidden' }}>
              <label>Website<input tabIndex={-1} autoComplete="off" value={website} onChange={e => setWebsite(e.target.value)} name="website" /></label>
            </div>

            <button type="submit" disabled={submitting} className="mt-6 w-full rounded-lg bg-primary-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-700 disabled:opacity-60">
              {submitting ? 'Sending…' : contact ? 'Send inquiry' : 'Request trial'}
            </button>
            <p className="mt-4 text-center text-sm text-gray-600">
              Already using Net Care? <Link to="/login" className="font-medium text-primary-600 hover:underline">Sign in</Link>
            </p>
          </form>
        )}
      </main>

      <footer className="border-t border-gray-200 bg-white py-6">
        <LegalLinks />
      </footer>
    </div>
  );
};
