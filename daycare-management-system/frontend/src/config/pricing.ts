/**
 * Net Care published prices: the single place to change them.
 *
 * Starting point agreed in issue #78 (2026-12-15) and still to be validated
 * with local providers. Edit the numbers here and the public pricing page
 * (/pricing) updates everywhere: plan cards, yearly price and FAQ.
 */

export interface Plan {
  id: 'home' | 'center' | 'multisite';
  name: string;
  audience: string;
  /** Monthly price in dollars, or null for "contact us". */
  monthly: number | null;
  /** Children included in the monthly price (null = no limit stated). */
  includedChildren: number | null;
  /** Price per extra child per month above includedChildren (null = none). */
  perExtraChild: number | null;
  features: string[];
  highlight?: boolean;
}

/** Months charged for a yearly plan (12 - months free). */
export const YEARLY_MONTHS_CHARGED = 10;

export const TRIAL_DAYS = 30;

export const FOUNDING_OFFER = {
  enabled: true,
  spots: 25,
  monthly: 19,
  plan: 'home' as Plan['id'],
};

const EVERYTHING = [
  'Check-in and check-out, including QR codes',
  'Daily activity logs, photos and AI-written daily reports',
  'CACFP meal tracking, claim-ready checklist and WINS export',
  'Illinois licensing records and visit-ready report',
  'Incidents, medications and immunization tracking',
  'Parent portal and installable phone app',
  'Tuition billing and invoices',
  'Full data export any time',
];

export const PLANS: Plan[] = [
  {
    id: 'home',
    name: 'Home',
    audience: 'Licensed day care homes and group homes',
    monthly: 29,
    includedChildren: 16,
    perExtraChild: null,
    features: EVERYTHING,
    highlight: true,
  },
  {
    id: 'center',
    name: 'Center',
    audience: 'Single-site child care centers',
    monthly: 79,
    includedChildren: 40,
    perExtraChild: 1.5,
    features: ['Everything in Home', 'Unlimited staff accounts', 'Phone support during business hours'],
  },
  {
    id: 'multisite',
    name: 'Multi-site',
    audience: 'Two or more locations',
    monthly: null,
    includedChildren: null,
    perExtraChild: null,
    features: ['Everything in Center', 'Multi-center dashboard', 'Hands-on onboarding help'],
  },
];

export const CARD_FEE_NOTE =
  'Card processing fees are shown to parents before they pay and passed through at cost. You choose whether parents or your program covers them. Bank (ACH) payments cost less.';
