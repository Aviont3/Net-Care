import React from 'react';
import { Link, useLocation } from 'react-router-dom';

/**
 * Mobile-only bottom navigation bar for staff.
 * Shows the 5 most-used actions as a persistent bottom tab bar.
 * Only visible on screens < 768px (md breakpoint).
 */
export const MobileBottomNav: React.FC = () => {
  const location = useLocation();

  const isActive = (path: string) => location.pathname === path;

  const tabs = [
    {
      name: 'Home',
      path: '/dashboard',
      icon: (
        <svg className="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M4 11l8-7 8 7v9a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z" />
        </svg>
      ),
    },
    {
      name: 'Check In',
      path: '/attendance',
      icon: (
        <svg className="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4" />
          <path d="M9 12h11M16.5 8.5L20 12l-3.5 3.5" />
        </svg>
      ),
    },
    {
      name: 'Activity',
      path: '/activities',
      icon: (
        <svg className="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
      ),
      highlight: true,
    },
    {
      name: 'Calendar',
      path: '/calendar',
      icon: (
        <svg className="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3.5" y="5" width="17" height="15.5" rx="3" />
          <path d="M8 3v4M16 3v4M3.5 10h17" />
        </svg>
      ),
    },
    {
      name: 'Children',
      path: '/children',
      icon: (
        <svg className="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="9" cy="8" r="3.2" />
          <path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" />
          <circle cx="17" cy="9" r="2.5" />
          <path d="M16 14.2c2.8.2 5 2.6 5 5.8" />
        </svg>
      ),
    },
  ];

  return (
    <nav aria-label="Main" className="fixed bottom-0 left-0 right-0 z-30 bg-surface border-t-2 border-line md:hidden safe-area-bottom">
      <div className="flex items-end justify-around h-16 px-1.5 pb-1">
        {tabs.map((tab) => {
          const active = isActive(tab.path);

          if (tab.highlight) {
            return (
              <Link
                key={tab.path}
                to={tab.path}
                aria-current={active ? 'page' : undefined}
                className="relative -mt-6 flex flex-col items-center min-w-[56px]"
              >
                <div className={`w-14 h-14 rounded-full flex items-center justify-center border-4 border-white shadow-sticker transition-colors ${
                  active ? 'bg-peach text-peach-ink' : 'bg-peach text-peach-ink hover:bg-[#f07d3d]'
                }`}>
                  {tab.icon}
                </div>
                <span className={`block text-[11.5px] text-center mt-1 font-semibold ${active ? 'text-peach-deep' : 'text-faint'}`}>{tab.name}</span>
              </Link>
            );
          }

          return (
            <Link
              key={tab.path}
              to={tab.path}
              aria-current={active ? 'page' : undefined}
              className={`relative flex flex-col items-center justify-center flex-1 min-h-[44px] h-full transition-colors ${
                active ? 'text-peach-deep' : 'text-faint hover:text-ink'
              }`}
            >
              {tab.icon}
              <span className="text-[11.5px] mt-0.5 font-semibold">
                {tab.name}
              </span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
};
