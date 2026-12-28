import React from 'react';
import { Link } from 'react-router-dom';
import { LegalLinks } from '@/components/legal/LegalLinks';
import {
  CARD_FEE_NOTE,
  FOUNDING_OFFER,
  PLANS,
  TRIAL_DAYS,
  YEARLY_MONTHS_CHARGED,
  type Plan,
} from '@/config/pricing';

const dollars = (n: number) => `$${Number.isInteger(n) ? n : n.toFixed(2)}`;

const PlanCard: React.FC<{ plan: Plan }> = ({ plan }) => {
  const founding = FOUNDING_OFFER.enabled && FOUNDING_OFFER.plan === plan.id;
  return (
    <div className={`relative flex flex-col rounded-2xl border bg-white p-6 shadow-sm ${plan.highlight ? 'border-primary-600 ring-1 ring-primary-600' : 'border-gray-200'}`}>
      {plan.highlight && (
        <span className="absolute -top-3 left-6 rounded-full bg-primary-600 px-3 py-0.5 text-xs font-semibold text-white">Most popular</span>
      )}
      <h2 className="text-xl font-bold text-gray-900">{plan.name}</h2>
      <p className="mt-1 text-sm text-gray-600">{plan.audience}</p>

      <div className="mt-5">
        {plan.monthly === null ? (
          <p className="text-3xl font-bold text-gray-900">Let's talk</p>
        ) : (
          <>
            <p>
              <span className="text-4xl font-bold text-gray-900">{dollars(plan.monthly)}</span>
              <span className="text-gray-600"> / month</span>
            </p>
            <p className="mt-1 text-sm text-gray-600">
              {plan.includedChildren !== null && `Up to ${plan.includedChildren} children`}
              {plan.perExtraChild !== null && `, then ${dollars(plan.perExtraChild)} per child`}
            </p>
            <p className="mt-1 text-sm text-gray-500">
              or {dollars(plan.monthly * YEARLY_MONTHS_CHARGED)} / year ({12 - YEARLY_MONTHS_CHARGED} months free)
            </p>
          </>
        )}
      </div>

      {founding && (
        <p className="mt-4 rounded-lg bg-green-50 px-3 py-2 text-sm text-green-800">
          Founding provider rate: <strong>{dollars(FOUNDING_OFFER.monthly)}/month for life</strong> for the first{' '}
          {FOUNDING_OFFER.spots} providers.
        </p>
      )}

      <ul className="mt-5 flex-1 space-y-2 text-sm text-gray-700">
        {plan.features.map(f => (
          <li key={f} className="flex gap-2">
            <span className="text-primary-600" aria-hidden>✓</span>
            <span>{f}</span>
          </li>
        ))}
      </ul>

      <Link to={plan.monthly === null ? '/start-trial?plan=multisite' : `/start-trial?plan=${plan.id}`}
        className={`mt-6 block rounded-lg px-4 py-2.5 text-center text-sm font-semibold ${plan.highlight ? 'bg-primary-600 text-white hover:bg-primary-700' : 'border border-primary-600 text-primary-700 hover:bg-primary-50'}`}>
        {plan.monthly === null ? 'Contact us' : `Start ${TRIAL_DAYS}-day free trial`}
      </Link>
    </div>
  );
};

const FAQ = [
  { q: 'Is there a contract?', a: 'No. Plans are month-to-month. Pay yearly to get months free.' },
  { q: 'What does the free trial include?', a: `Everything, for ${TRIAL_DAYS} days. It's the full product, not a cut-down free tier.` },
  { q: 'What about card fees?', a: CARD_FEE_NOTE },
  { q: 'How do I cancel?', a: 'Any time, with no cancellation fee. Download all of your records from Settings first with one click. Your data is yours.' },
  { q: 'Do you help with the CACFP food program?', a: 'Yes. Every plan checks each meal against USDA rules, tells you when your monthly claim is ready, estimates your reimbursement and exports to Illinois WINS.' },
  { q: 'Can I bring my families over from another app?', a: 'Yes. Upload a CSV export from brightwheel, Procare or a spreadsheet and review every row before it is imported.' },
];

export const PricingPage: React.FC = () => (
  <div className="min-h-screen bg-gray-50">
    <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
      <span className="text-lg font-bold text-gray-900">Net Care</span>
      <Link to="/login" className="text-sm font-medium text-primary-600 hover:text-primary-700">Sign in</Link>
    </header>

    <main className="mx-auto max-w-6xl px-6 pb-16">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="text-4xl font-bold tracking-tight text-gray-900">Simple prices, on the website</h1>
        <p className="mt-4 text-lg text-gray-600">
          The childcare app that files your food claim. Every feature is in every plan, with no demo call needed to see a price.
        </p>
      </div>

      <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
        {PLANS.map(p => <PlanCard key={p.id} plan={p} />)}
      </div>

      <section className="mx-auto mt-16 max-w-3xl">
        <h2 className="text-2xl font-bold text-gray-900">Questions</h2>
        <dl className="mt-6 divide-y divide-gray-200">
          {FAQ.map(item => (
            <div key={item.q} className="py-4">
              <dt className="font-medium text-gray-900">{item.q}</dt>
              <dd className="mt-1 text-sm text-gray-600">{item.a}</dd>
            </div>
          ))}
        </dl>
      </section>
    </main>
    <footer className="border-t border-gray-200 bg-white py-6">
      <LegalLinks />
    </footer>
  </div>
);
