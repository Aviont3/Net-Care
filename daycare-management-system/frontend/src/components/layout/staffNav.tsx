import React from 'react';

export type StaffRole = 'admin' | 'staff' | 'parent';

export interface StaffNavItem {
  name: string;
  path: string;
  icon: React.ReactNode;
  roles: StaffRole[];
  badge?: number;
}

export interface StaffNavGroup {
  id: string;
  label: string;
  items: StaffNavItem[];
}

const iconClass = 'w-[19px] h-[19px] shrink-0';

const Icon: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);

/** Staff sidebar groups. Add a new destination to the matching group; see docs/UI_GUIDE.md. */
export function staffNavGroups(unreadMessages: number): StaffNavGroup[] {
  return [
    {
      id: 'daily',
      label: 'Daily',
      items: [
        {
          name: 'Dashboard',
          path: '/dashboard',
          roles: ['admin', 'staff', 'parent'],
          icon: (
            <Icon>
              <rect x="3" y="3" width="7.5" height="7.5" rx="2" />
              <rect x="13.5" y="3" width="7.5" height="7.5" rx="2" />
              <rect x="3" y="13.5" width="7.5" height="7.5" rx="2" />
              <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2" />
            </Icon>
          ),
        },
        {
          name: 'Children',
          path: '/children',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <circle cx="9" cy="8" r="3.2" />
              <path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" />
              <circle cx="17" cy="9" r="2.5" />
              <path d="M16 14.2c2.8.2 5 2.6 5 5.8" />
            </Icon>
          ),
        },
        {
          name: 'Attendance',
          path: '/attendance',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <rect x="4" y="4" width="16" height="17" rx="3" />
              <path d="M8 2.5v3M16 2.5v3M8.5 13l2.5 2.5 4.5-5" />
            </Icon>
          ),
        },
        {
          name: 'Check-In Kiosk',
          path: '/kiosk',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <rect x="6" y="3" width="12" height="18" rx="3" />
              <path d="M10 7h4M10 11h4M10 15h1M13 15h1" />
            </Icon>
          ),
        },
        {
          name: 'Calendar',
          path: '/calendar',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <rect x="3.5" y="5" width="17" height="15.5" rx="3" />
              <path d="M8 3v4M16 3v4M3.5 10h17" />
            </Icon>
          ),
        },
      ],
    },
    {
      id: 'families',
      label: 'Families & communication',
      items: [
        {
          name: 'Messages',
          path: '/messages',
          roles: ['admin', 'staff'],
          badge: unreadMessages,
          icon: (
            <Icon>
              <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H9l-5 4z" />
            </Icon>
          ),
        },
        {
          name: 'Parent Alerts',
          path: '/alerts',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M4 10v4h3l6 4V6l-6 4z" />
              <path d="M17 9a4 4 0 0 1 0 6" />
            </Icon>
          ),
        },
        {
          name: 'Activities',
          path: '/activities',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M12 3.5l2.6 5.3 5.9.9-4.2 4.1 1 5.8L12 16.9l-5.3 2.7 1-5.8L3.5 9.7l5.9-.9z" />
            </Icon>
          ),
        },
        {
          name: 'Parents',
          path: '/parents',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <circle cx="12" cy="8" r="3.5" />
              <path d="M5 20.5c0-3.9 3.1-7 7-7s7 3.1 7 7" />
            </Icon>
          ),
        },
      ],
    },
    {
      id: 'health',
      label: 'Health & safety',
      items: [
        {
          name: 'Medications',
          path: '/medications',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <rect x="3" y="8.5" width="18" height="7" rx="3.5" transform="rotate(-40 12 12)" />
              <path d="M9.7 9.3l4.6 5.4" />
            </Icon>
          ),
        },
        {
          name: 'Incidents',
          path: '/incidents',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M12 4l9 16H3z" />
              <path d="M12 10v4M12 17h.01" />
            </Icon>
          ),
        },
        {
          name: 'Compliance',
          path: '/compliance',
          roles: ['admin'],
          icon: (
            <Icon>
              <path d="M12 3l7.5 3v5.5c0 4.6-3.1 8.3-7.5 9.5-4.4-1.2-7.5-4.9-7.5-9.5V6z" />
              <path d="M9 12l2 2 4-4" />
            </Icon>
          ),
        },
      ],
    },
    {
      id: 'enrollment',
      label: 'Enrollment',
      items: [
        {
          name: 'Enrollment',
          path: '/enrollment',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M8 4h8v3H8z" />
              <rect x="5" y="5.5" width="14" height="15" rx="2.5" />
              <path d="M9 12h6M9 16h4" />
            </Icon>
          ),
        },
        {
          name: 'Waitlist',
          path: '/waitlist',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <circle cx="12" cy="12" r="8.5" />
              <path d="M12 7.5V12l3 2" />
            </Icon>
          ),
        },
        {
          name: 'Enrollment Settings',
          path: '/enrollment-settings',
          roles: ['admin'],
          icon: (
            <Icon>
              <path d="M4 7h9M17 7h3M4 17h3M11 17h9" />
              <circle cx="15" cy="7" r="2" />
              <circle cx="9" cy="17" r="2" />
            </Icon>
          ),
        },
      ],
    },
    {
      id: 'admin',
      label: 'Admin & finance',
      items: [
        {
          name: 'CACFP Claims',
          path: '/cacfp',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M6 3v8a2 2 0 0 0 4 0V3M8 11v10" />
              <path d="M16.5 3c-1.5 1.5-2 4-2 6.5 0 1.5 1 2.5 2 2.5v9" />
            </Icon>
          ),
        },
        {
          name: 'Billing',
          path: '/billing',
          roles: ['admin'],
          icon: (
            <Icon>
              <rect x="3" y="6" width="18" height="12.5" rx="2.5" />
              <path d="M3 10h18M7 15h3" />
            </Icon>
          ),
        },
        {
          name: 'Reports',
          path: '/reports',
          roles: ['admin', 'staff'],
          icon: (
            <Icon>
              <path d="M4 20h16" />
              <rect x="6" y="11" width="3" height="7" rx="1" />
              <rect x="10.5" y="6" width="3" height="12" rx="1" />
              <rect x="15" y="9" width="3" height="9" rx="1" />
            </Icon>
          ),
        },
        {
          name: 'Settings',
          path: '/settings',
          roles: ['admin'],
          icon: (
            <Icon>
              <circle cx="12" cy="12" r="3" />
              <path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7" />
            </Icon>
          ),
        },
      ],
    },
  ];
}
