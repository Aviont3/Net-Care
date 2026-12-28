import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';

/**
 * Signs a person out after a stretch of no activity (#31), so a tablet left
 * on the counter does not stay open on children's records. A warning shows
 * one minute before. Activity in any tab counts (shared via localStorage).
 * Minutes come from VITE_IDLE_TIMEOUT_MINUTES (default 15). The kiosk is exempt.
 */
const MINUTES = Number(import.meta.env.VITE_IDLE_TIMEOUT_MINUTES) || 15;
const TIMEOUT_MS = MINUTES * 60_000;
const WARN_MS = 60_000;
const KEY = 'netcare:lastActivity';
const EVENTS = ['mousedown', 'keydown', 'touchstart', 'scroll', 'visibilitychange'] as const;
const EXEMPT = ['/kiosk', '/login', '/register', '/forgot-password', '/reset-password', '/pricing', '/start-trial', '/inquire'];

const lastActivity = () => Number(localStorage.getItem(KEY)) || Date.now();

export const IdleTimeout: React.FC = () => {
  const { isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const lastWrite = useRef(0);

  const active = isAuthenticated && !EXEMPT.some((p) => pathname.startsWith(p));

  const touch = useCallback(() => {
    const now = Date.now();
    if (now - lastWrite.current > 5_000) {
      lastWrite.current = now;
      localStorage.setItem(KEY, String(now));
    }
  }, []);

  useEffect(() => {
    if (!active) {
      setSecondsLeft(null);
      return;
    }
    lastWrite.current = 0;
    touch();
    EVENTS.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const timer = window.setInterval(() => {
      const idle = Date.now() - lastActivity();
      if (idle >= TIMEOUT_MS) {
        localStorage.removeItem(KEY);
        logout({ keepDevice: true });
        navigate('/login?reason=idle', { replace: true });
      } else if (idle >= TIMEOUT_MS - WARN_MS) {
        setSecondsLeft(Math.ceil((TIMEOUT_MS - idle) / 1000));
      } else {
        setSecondsLeft(null);
      }
    }, 1_000);
    return () => {
      EVENTS.forEach((e) => window.removeEventListener(e, touch));
      window.clearInterval(timer);
    };
  }, [active, touch, logout, navigate]);

  if (secondsLeft === null) return null;

  return (
    <div role="alertdialog" aria-live="assertive"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
        <h2 className="text-lg font-semibold text-gray-900">Still there?</h2>
        <p className="mt-2 text-sm text-gray-600">
          For children's privacy you'll be signed out in <span className="font-semibold tabular-nums">{secondsLeft}</span> seconds.
        </p>
        <button type="button" autoFocus
          onClick={() => { lastWrite.current = 0; touch(); setSecondsLeft(null); }}
          className="mt-4 w-full rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">
          Stay signed in
        </button>
      </div>
    </div>
  );
};
