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
    <div className="min-h-screen bg-gray-50">
      {/* Sidebar */}
      <AdminSidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} unreadMessages={unread} />

      {/* Top Header - Fixed at top, spans full width on mobile, accounts for sidebar on desktop */}
      <header className="fixed top-0 right-0 left-0 lg:left-64 bg-white shadow-sm z-30">
        <div className="flex items-center justify-between h-16 px-4 sm:px-6 lg:px-8">
          {/* Mobile menu button */}
          <button
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
            className="-ml-2 mr-2 p-2 lg:hidden text-gray-600 hover:text-gray-900"
          >
            <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          {/* Title */}
          <div className="flex-1 lg:flex-none">
            <p className="text-lg font-semibold text-gray-900 lg:hidden">Netta's Bounce Around</p>
          </div>

          {/* Right side actions */}
          <div className="flex items-center space-x-4">
            <Link to="/messages" aria-label={unread ? `${unread} unread message${unread === 1 ? '' : 's'}` : 'Messages'}
              className="relative p-2 text-gray-500 hover:text-gray-700 rounded-full hover:bg-gray-100">
              <svg aria-hidden className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
              </svg>
              {unread > 0 && <span aria-hidden className="absolute top-0 right-0 min-w-[18px] rounded-full bg-red-600 px-1 text-center text-xs font-semibold leading-[18px] text-white">{unread > 9 ? '9+' : unread}</span>}
            </Link>

            {/* User badge - hidden on mobile since it's in sidebar */}
            <div className="hidden lg:flex items-center space-x-2">
              <div className="w-8 h-8 bg-primary-600 rounded-full flex items-center justify-center">
                <span className="text-white font-semibold text-sm">
                  {user?.first_name?.[0]}{user?.last_name?.[0]}
                </span>
              </div>
              <div className="hidden xl:block">
                <p className="text-sm font-medium text-gray-900">
                  {user?.first_name} {user?.last_name}
                </p>
                <p className="text-xs text-gray-500 capitalize">{user?.role}</p>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content Area - Padding for fixed header and sidebar */}
      <main className="pt-16 lg:pl-64 min-h-screen">
        <div className="py-6 px-4 sm:px-6 lg:px-8">
          <PlanBanner />
          {children}
        </div>
      </main>

      {/* Mobile Bottom Navigation */}
      <MobileBottomNav />

      {/* Footer */}
      <footer className="lg:pl-64 pb-20 md:pb-0 bg-white border-t border-gray-200">
        <div className="max-w-7xl mx-auto py-4 px-4 sm:px-6 lg:px-8">
          <p className="text-center text-sm text-gray-500">
            &copy; {new Date().getFullYear()} Netta's Bounce Around. All rights reserved.
          </p>
          <LegalLinks className="mt-2" />
        </div>
      </footer>
    </div>
  );
};
