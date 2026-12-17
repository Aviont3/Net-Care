import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { planService, type PlanBanner as Banner } from '@/services/planService';

// One status call per few minutes, not one per page.
let cache: { at: number; banner: Banner | null } | null = null;
const TTL_MS = 5 * 60 * 1000;

export const clearPlanBannerCache = () => {
  cache = null;
};

/** Trial ending, trial over, or a failed payment: a line at the top of admin pages (#99). */
export const PlanBanner: React.FC = () => {
  const { user } = useAuth();
  const [banner, setBanner] = useState<Banner | null>(cache?.banner ?? null);
  const isAdmin = user?.role === 'admin';

  useEffect(() => {
    if (!isAdmin) return;
    if (cache && Date.now() - cache.at < TTL_MS) {
      setBanner(cache.banner);
      return;
    }
    let live = true;
    planService
      .status()
      .then((s) => {
        cache = { at: Date.now(), banner: s.enabled ? s.banner ?? null : null };
        if (live) setBanner(cache.banner);
      })
      .catch(() => {
        cache = { at: Date.now(), banner: null };
      });
    return () => {
      live = false;
    };
  }, [isAdmin]);

  if (!isAdmin || !banner) return null;
  const warn = banner.tone === 'warning';
  return (
    <div role="status"
      className={`mb-4 flex flex-col gap-2 rounded-lg border px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between ${
        warn ? 'border-amber-200 bg-amber-50 text-amber-900' : 'border-blue-200 bg-blue-50 text-blue-900'}`}>
      <span>{banner.text}</span>
      {window.location.pathname !== '/settings' && (
        <Link to="/settings" className="shrink-0 font-medium underline">Go to Settings</Link>
      )}
    </div>
  );
};
