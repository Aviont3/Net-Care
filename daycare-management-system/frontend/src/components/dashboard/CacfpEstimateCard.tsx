import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { cacfpService, type ClaimReadiness } from '@/services/cacfpService';

const money = (v: number) =>
  `$${v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const monthName = (y: number, m: number) =>
  new Date(y, m - 1, 1).toLocaleDateString('en-US', { month: 'long' });

/**
 * Dashboard card: this month's estimated CACFP reimbursement so far, and
 * whether last month's claim is ready to file.
 */
export const CacfpEstimateCard: React.FC = () => {
  const [current, setCurrent] = useState<ClaimReadiness | null>(null);
  const [previous, setPrevious] = useState<ClaimReadiness | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const now = new Date();
    const last = new Date(now.getFullYear(), now.getMonth() - 1, 1);
    Promise.all([
      cacfpService.readiness(now.getFullYear(), now.getMonth() + 1),
      cacfpService.readiness(last.getFullYear(), last.getMonth() + 1),
    ])
      .then(([cur, prev]) => { setCurrent(cur); setPrevious(prev); })
      .catch(() => setFailed(true));
  }, []);

  if (failed) return null;

  const prevFiled = previous?.claim_status === 'submitted' || previous?.claim_status === 'approved';
  let prevLine = '';
  let prevTone = 'text-gray-600';
  if (previous) {
    const name = monthName(previous.claim_year, previous.claim_month);
    if (prevFiled) {
      prevLine = `${name} claim ${previous.claim_status}.`;
      prevTone = 'text-green-700';
    } else if (previous.failing > 0) {
      prevLine = `${name} claim: ${previous.failing} item${previous.failing === 1 ? '' : 's'} to fix before filing.`;
      prevTone = 'text-red-700';
    } else {
      prevLine = `${name} claim is ready to file (${money(previous.estimated_reimbursement)}).`;
      prevTone = 'text-green-700';
    }
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <p className="text-sm font-medium text-gray-600">
        Estimated CACFP reimbursement{current ? `, ${monthName(current.claim_year, current.claim_month)} so far` : ''}
      </p>
      <p className="mt-2 text-3xl font-bold text-gray-900">{current ? money(current.estimated_reimbursement) : '...'}</p>
      {current && <p className="mt-1 text-sm text-gray-500">{current.claimable_meals} claimable meals</p>}
      {prevLine && <p className={`mt-3 text-sm font-medium ${prevTone}`}>{prevLine}</p>}
      <Link to="/cacfp" className="mt-3 inline-block text-sm font-medium text-primary-600 hover:text-primary-700">
        Open CACFP claims →
      </Link>
    </div>
  );
};
