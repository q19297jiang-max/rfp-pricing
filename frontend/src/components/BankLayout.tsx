import { Outlet, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import worldlineLogo from '../../Worldline-Mint-Vertical.jpg';
import type { User } from '../types';

// Roles that can see Administration section (user management) — bank super-user only
const ADMIN_ROLES: Array<User['role']> = ['bank_admin'];

interface NavItem {
  path: string;
  label: string;
  icon: () => JSX.Element;
}

interface NavSection {
  heading: string;
  visibleTo: Array<User['role']> | 'all';
  items: NavItem[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    heading: 'Workspace',
    visibleTo: 'all',
    items: [
      {
        path: '/bank/dashboard',
        label: 'Dashboard',
        icon: () => (
          <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="3" y="3" width="7" height="7" /><rect x="14" y="3" width="7" height="7" />
            <rect x="14" y="14" width="7" height="7" /><rect x="3" y="14" width="7" height="7" />
          </svg>
        ),
      },
      {
        path: '/bank/projects',
        label: 'Projects',
        icon: () => (
          <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
          </svg>
        ),
      },
    ],
  },
  {
    heading: 'Administration',
    visibleTo: ADMIN_ROLES,
    items: [
      {
        path: '/bank/users',
        label: 'Users',
        icon: () => (
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />
          </svg>
        ),
      },
    ],
  },
];

export default function BankLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();

  const isActive = (path: string, exact = false): boolean => {
    if (exact) {
      return location.pathname === path || location.pathname === '/bank';
    }
    return location.pathname.startsWith(path);
  };

  const activeLinkClass = 'bg-primary-50 text-primary-700 font-medium ring-1 ring-primary-100';
  const inactiveLinkClass = 'text-gray-600 hover:bg-gray-50 hover:text-gray-900';

  // Filter sections based on current user's role
  const visibleSections = NAV_SECTIONS.filter(section => {
    if (section.visibleTo === 'all') return true;
    return user?.role && section.visibleTo.includes(user.role);
  });

  return (
    <div className="min-h-screen flex bg-gray-50">
      {/* ── Sidebar ─────────────────────────────────────────────────────────── */}
      <aside className="w-60 bg-white border-r border-gray-200 flex flex-col shadow-sm flex-shrink-0">

        {/* Logo */}
        <div className="p-5 border-b border-gray-200 bg-gradient-to-r from-white to-primary-50/40">
          <img src={worldlineLogo} alt="Worldline" className="h-14 w-auto" />
          <p className="text-xs font-semibold text-gray-500 mt-1">Bank · RFP Pricing Platform</p>
        </div>

        <nav className="flex-1 p-4 overflow-y-auto space-y-4">
          {visibleSections.map((section) => (
            <div key={section.heading}>
              {/* Section heading — only show for non-Workspace sections */}
              {section.heading !== 'Workspace' && (
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 px-3 pb-1">
                  {section.heading}
                </p>
              )}
              <div className="space-y-0.5">
                {section.items.map((item) => {
                  const active = isActive(item.path, item.path === '/bank/dashboard');
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all text-sm ${
                        active ? activeLinkClass : inactiveLinkClass
                      }`}
                    >
                      <span className="flex-shrink-0"><Icon /></span>
                      <span className="font-medium">{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* User footer */}
        <div className="p-4 border-t border-gray-200 bg-gray-50/70">
          <div className="flex items-center gap-3 mb-3">
            <div className="w-8 h-8 rounded-full bg-primary-100 flex items-center justify-center text-primary-600 font-semibold text-sm flex-shrink-0">
              {user?.username?.[0]?.toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 truncate">{user?.username}</p>
              <p className="text-xs text-gray-500 capitalize">{user?.role?.replace(/_/g, ' ')}</p>
            </div>
          </div>
          <button
            onClick={logout}
            className="w-full px-3 py-2 text-sm text-left text-gray-600 hover:bg-white hover:text-gray-900 rounded-md transition-colors border border-transparent hover:border-gray-200"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* ── Main content ─────────────────────────────────────────────────────── */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
