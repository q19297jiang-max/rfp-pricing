import { Outlet, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import worldlineLogo from '../../Worldline-Mint-Vertical.jpg';

export default function VendorLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();

  const navItems = [
    { path: '/vendor/dashboard', label: 'Dashboard', icon: 'LayoutDashboard' },
    { path: '/vendor/invitations', label: 'RFP Invitations', icon: 'Mail' },
    { path: '/vendor/projects', label: 'My Projects', icon: 'Folder' },
  ];

  // Platform Tools — only visible to vendor super-user (admin role)
  const platformToolItems = [
    { path: '/vendor/catalog', label: 'Pricing Catalog', icon: 'Database' },
    { path: '/vendor/margin-rules', label: 'Margin Rules', icon: 'Settings' },
    { path: '/vendor/finance-intelligence', label: 'Finance Intelligence', icon: 'BarChart' },
    { path: '/vendor/benchmarks', label: 'Benchmarks', icon: 'TrendingUp' },
  ];

  const showPlatformTools = user?.role === 'admin';

  const icons: Record<string, () => JSX.Element> = {
    LayoutDashboard: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="7" height="7"></rect>
        <rect x="14" y="3" width="7" height="7"></rect>
        <rect x="14" y="14" width="7" height="7"></rect>
        <rect x="3" y="14" width="7" height="7"></rect>
      </svg>
    ),
    Mail: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path>
        <polyline points="22,6 12,13 2,6"></polyline>
      </svg>
    ),
    Folder: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
      </svg>
    ),
    Database: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <ellipse cx="12" cy="5" rx="9" ry="3" /><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" /><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
      </svg>
    ),
    Settings: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </svg>
    ),
    BarChart: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <line x1="12" y1="20" x2="12" y2="10" /><line x1="18" y1="20" x2="18" y2="4" /><line x1="6" y1="20" x2="6" y2="16" />
      </svg>
    ),
    TrendingUp: () => (
      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <polyline points="23 6 13.5 15.5 8.5 10.5 1 18" /><polyline points="17 6 23 6 23 12" />
      </svg>
    ),
  };

  const isActive = (path: string) => {
    if (path === '/vendor/dashboard') return location.pathname === '/vendor/dashboard' || location.pathname === '/vendor';
    return location.pathname.startsWith(path);
  };

  const activeLinkClass = 'bg-indigo-50 text-indigo-700 font-medium ring-1 ring-indigo-100';
  const inactiveLinkClass = 'text-gray-600 hover:bg-gray-50 hover:text-gray-900';

  return (
    <div className="min-h-screen flex bg-gray-50">
      {/* Sidebar */}
      <aside className="w-64 bg-white border-r border-gray-200 flex flex-col shadow-sm">
        <div className="p-6 border-b border-gray-200 bg-gradient-to-r from-white to-indigo-50/40">
          <img src={worldlineLogo} alt="Worldline" className="h-14 w-auto" />
          <p className="text-xs font-semibold text-gray-500 mt-1">Vendor · RFP Bidding Portal</p>
        </div>
        <nav className="flex-1 p-4 overflow-y-auto space-y-4">

          {/* Workspace — all vendor users */}
          <div className="space-y-0.5">
            {navItems.map((item) => {
              const Icon = icons[item.icon];
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all text-sm ${
                    isActive(item.path) ? activeLinkClass : inactiveLinkClass
                  }`}
                >
                  <span className="flex-shrink-0"><Icon /></span>
                  <span className="font-medium">{item.label}</span>
                </Link>
              );
            })}
          </div>

          {/* Platform Tools — vendor super-user (admin) only */}
          {showPlatformTools && (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 px-3 pb-1">
                Platform Tools
              </p>
              <div className="space-y-0.5">
                {platformToolItems.map((item) => {
                  const Icon = icons[item.icon];
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all text-sm ${
                        isActive(item.path) ? activeLinkClass : inactiveLinkClass
                      }`}
                    >
                      <span className="flex-shrink-0"><Icon /></span>
                      <span className="font-medium">{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          )}

          {/* AI Pricing hint */}
          <div className="p-3 bg-indigo-50 rounded-lg border border-indigo-100">
            <p className="text-xs font-semibold text-indigo-700 mb-1">AI Pricing Assistant</p>
            <p className="text-xs text-indigo-600">Open a project and use the Chat tab to get AI cost estimates for your bid.</p>
          </div>
        </nav>
        <div className="mt-auto p-4 border-t border-gray-200 bg-gray-50/70">
          <div className="flex items-center gap-3 mb-4">
            <div className="w-8 h-8 rounded-full bg-indigo-100 flex items-center justify-center text-indigo-600 font-semibold">
              {user?.username?.[0]?.toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 truncate">{user?.username}</p>
              <p className="text-xs text-gray-500 capitalize">{user?.role?.replace('_', ' ')}</p>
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

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
