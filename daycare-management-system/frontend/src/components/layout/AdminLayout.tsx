import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { AdminSidebar } from './AdminSidebar';
import { MobileBottomNav } from './MobileBottomNav';
import { useAuth } from '@/context/AuthContext';
import { LegalLinks } from '@/components/legal/LegalLinks';
import { useUnreadMessages } from '@/hooks/useUnreadMessages';
import { PlanBanner } from './PlanBanner';

interface AdminLayoutProps {
  children: React.ReactNode;
}

export const AdminLayout: React.FC<AdminLayoutProps> = ({ children }) => {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { user } = useAuth();
  const unread = useUnreadMessages(user?.role === 'admin' || user?.role === 'staff');

  return (
    <div className="min-h-screen bg-canvas">
      <AdminSidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} unreadMessages={unread} />

      <header className="fixed top-0 right-0 left-0 lg:left-sidebar bg-canvas z-30">
        <div className="flex items-center justify-between h-14 lg:h-[72px] px-4 sm:px-6 lg:px-9">
          <button
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
            className="-ml-2 mr-2 p-2 min-h-[44px] min-w-[44px] lg:hidden text-ink hover:bg-peach-wash rounded-control"
          >
            <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <div className="flex-1 lg:flex-none">
            <p className="text-[17px] font-bold text-ink lg:hidden">Netta's Bounce Around</p>
          </div>

          <div className="flex items-center gap-3">
            <Link to="/messages" aria-label={unread ? `${unread} unread message${unread === 1 ? '' : 's'}` : 'Messages'}
              className="relative p-2 min-h-[44px] min-w-[44px] inline-flex items-center justify-center text-[#3B3544] hover:bg-peach-wash rounded-control">
              <svg aria-hidden className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
              </svg>
              {unread > 0 && <span aria-hidden className="absolute top-0.5 right-0.5 min-w-[18px] rounded-full bg-[#C2410C] px-1 text-center text-xs font-extrabold leading-[18px] text-white">{unread > 9 ? '9+' : unread}</span>}
            </Link>

            <div className="hidden lg:flex items-center gap-2">
              <div className="w-9 h-9 bg-sky rounded-full flex items-center justify-center">
                <span className="text-white font-bold text-[13px]">
                  {user?.first_name?.[0]}{user?.last_name?.[0]}
                </span>
              </div>
              <div className="hidden xl:block">
                <p className="text-sm font-bold text-ink leading-tight">
                  {user?.first_name} {user?.last_name}
                </p>
                <p className="text-xs text-muted capitalize">{user?.role}</p>
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="pt-14 lg:pt-[72px] lg:pl-sidebar min-h-screen">
        <div className="py-4 px-4 sm:px-6 lg:py-7 lg:px-9">
          <PlanBanner />
          {children}
        </div>
      </main>

      <MobileBottomNav />

      <footer className="lg:pl-sidebar pb-20 md:pb-0 bg-canvas">
        <div className="max-w-7xl mx-auto py-4 px-4 sm:px-6 lg:px-8">
          <p className="text-center text-sm text-faint">
            &copy; {new Date().getFullYear()} Netta's Bounce Around. All rights reserved.
          </p>
          <LegalLinks className="mt-2" />
        </div>
      </footer>
    </div>
  );
};
