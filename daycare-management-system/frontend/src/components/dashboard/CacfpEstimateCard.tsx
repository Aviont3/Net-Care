import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { cacfpService, type ClaimReadiness } from '@/services/cacfpService';
import { MealBowl } from '@/components/illustrations';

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
  let prevTone = 'text-muted';
  if (previous) {
    const name = monthName(previous.claim_year, previous.claim_month);
    if (prevFiled) {
      prevLine = `${name} claim ${previous.claim_status}.`;
      prevTone = 'text-success';
    } else if (previous.failing > 0) {
      prevLine = `${name} claim: ${previous.failing} item${previous.failing === 1 ? '' : 's'} to fix before filing.`;
      prevTone = 'text-danger';
    } else {
      prevLine = `${name} claim is ready to file (${money(previous.estimated_reimbursement)}).`;
      prevTone = 'text-success';
    }
  }

  return (
    <div className="ui-card relative overflow-hidden p-4 lg:px-6 lg:py-5">
      <div className="relative z-10 flex flex-col gap-3 lg:flex-row lg:items-center lg:gap-10">
        <div>
          <p className="text-[12.5px] lg:text-[14.5px] font-bold text-[#4B4556]">
            Estimated CACFP reimbursement{current ? `, ${monthName(current.claim_year, current.claim_month)} so far` : ''}
          </p>
          <p className="mt-1 text-[28px] lg:text-[36px] font-extrabold tracking-[-0.02em] leading-tight text-ink">{current ? money(current.estimated_reimbursement) : '...'}</p>
          {current && <p className="mt-1 text-sm text-muted">{current.claimable_meals} claimable meals</p>}
        </div>
        <div className="lg:ml-auto lg:mr-[180px] flex flex-row lg:flex-col justify-between lg:items-end gap-2">
          {prevLine && <p className={`text-sm font-bold ${prevTone}`}>{prevLine}</p>}
          <Link to="/cacfp" className="ui-link text-sm">
            Open CACFP claims →
          </Link>
        </div>
      </div>
      <div className="pointer-events-none absolute right-0 top-0 bottom-0 hidden lg:block w-[190px]" aria-hidden="true">
        <MealBowl />
      </div>
    </div>
  );
};
