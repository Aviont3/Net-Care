import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { staffNavGroups } from './staffNav';

interface AdminSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  unreadMessages: number;
}

export const AdminSidebar: React.FC<AdminSidebarProps> = ({ isOpen, onClose, unreadMessages }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const isActive = (path: string) => {
    return location.pathname === path || location.pathname.startsWith(path + '/');
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const groups = staffNavGroups(unreadMessages)
    .map(group => ({
      ...group,
      items: group.items.filter(item => user && item.roles.includes(user.role as 'admin' | 'staff' | 'parent')),
    }))
    .filter(group => group.items.length > 0);

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 bg-ink/40 z-40 lg:hidden"
          onClick={onClose}
        />
      )}

      <div
        className={`
          fixed inset-y-0 left-0 w-sidebar bg-surface border-r-2 border-line
          transform transition-transform duration-300 ease-in-out z-50
          ${isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
        `}
      >
        <div className="flex flex-col h-full px-4 pt-6 pb-4">
          <div className="flex items-center justify-between px-2 pb-4">
            <Link to="/dashboard" className="flex items-center gap-3 min-w-0" onClick={() => onClose()}>
              <div className="w-11 h-11 bg-peach rounded-control flex items-center justify-center shrink-0">
                <span className="text-white font-extrabold text-[22px] leading-none">N</span>
              </div>
              <div className="min-w-0">
                <p className="font-extrabold text-xl leading-tight text-ink">Netta's</p>
                <p className="text-[12.5px] text-muted mt-0.5 truncate">Bounce Around Daycare</p>
              </div>
            </Link>
            <button
              onClick={onClose}
              aria-label="Close menu"
              className="lg:hidden p-2 min-h-[44px] min-w-[44px] text-ink hover:bg-canvas rounded-control"
            >
              <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <div className="flex items-center gap-2.5 px-3 py-2.5 mb-2.5 bg-[#FFF3E2] rounded-[18px]">
            <div className="w-9 h-9 bg-sky rounded-full flex items-center justify-center shrink-0">
              <span className="text-white font-bold text-[13px]">
                {user?.first_name?.[0]}{user?.last_name?.[0]}
              </span>
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-ink font-bold text-sm leading-tight truncate">
                {user?.first_name} {user?.last_name}
              </p>
              <p className="text-muted text-xs capitalize truncate">
                {user?.role}
              </p>
            </div>
          </div>

          <nav className="flex-1 min-h-0 overflow-y-auto" aria-label="Staff">
            {groups.map(group => (
              <div key={group.id} className="mb-2">
                <p className="px-3 pt-1 pb-0.5 text-[11.5px] font-bold uppercase tracking-[0.09em] text-[#7A7185]">
                  {group.label}
                </p>
                <ul>
                  {group.items.map(item => {
                    const active = isActive(item.path);
                    return (
                      <li key={item.path}>
                        <Link
                          to={item.path}
                          onClick={() => onClose()}
                          aria-current={active ? 'page' : undefined}
                          className={`
                            flex items-center gap-3 px-3 py-1.5 my-px rounded-control
                            text-[14.5px] font-semibold transition-colors duration-200
                            focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-action
                            ${active
                              ? 'bg-peach-wash text-peach-active'
                              : 'text-[#3B3544] hover:bg-canvas'}
                          `}
                        >
                          <span className={active ? 'text-peach-deep' : 'text-faint'}>{item.icon}</span>
                          <span className="flex-1">{item.name}</span>
                          {!!item.badge && (
                            <span
                              className="ml-auto min-w-[22px] h-5 px-1.5 rounded-full bg-action text-white text-xs font-extrabold inline-flex items-center justify-center"
                              aria-label={`${item.badge} unread`}
                            >
                              {item.badge}
                            </span>
                          )}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>

          <button
            onClick={handleLogout}
            className="flex items-center gap-3 w-full px-3 py-2 mt-1.5 rounded-control
              text-[14.5px] font-semibold text-[#3B3544] hover:bg-canvas
              transition-colors duration-200
              focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-action"
          >
            <svg className="w-[19px] h-[19px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4" />
              <path d="M10 8l-4 4 4 4M6 12h10" />
            </svg>
            <span>Logout</span>
          </button>
        </div>
      </div>
    </>
  );
};
