import { Routes, Route, Navigate } from 'react-router-dom';
import BankLayout from './components/BankLayout';
import VendorLayout from './components/VendorLayout';
import RequireRole from './components/RequireRole';
import { ErrorBoundary } from './components/ErrorBoundary';
import LoginPage from './pages/LoginPage';

// Bank-side pages
import BankDashboardPage from './pages/BankDashboardPage';
import UsersPage from './pages/UsersPage';
import CatalogPage from './pages/CatalogPage';
import MarginRulesPage from './pages/MarginRulesPage';
import FinanceIntelligencePage from './pages/FinanceIntelligencePage';
import ProjectListPage from './pages/ProjectListPage';
import ProjectDetailPage from './pages/ProjectDetailPage';
import ProjectEstimationPage from './pages/ProjectEstimationPage';
import VendorComparisonPage from './pages/VendorComparisonPage';
import CustomizationBuilderPage from './pages/CustomizationBuilderPage';
import RFPPublisherPage from './pages/RFPPublisherPage';
import BenchmarkExplorerPage from './pages/BenchmarkExplorerPage';

// Vendor-side pages
import VendorDashboardPage from './pages/VendorDashboardPage';
import VendorInvitationsPage from './pages/VendorInvitationsPage';
import VendorRFPDetailPage from './pages/VendorRFPDetailPage';

import { useAuth } from './hooks/useAuth';
import type { User } from './types';

const BANK_ROLES: Array<User['role']> = ['bank_user', 'bank_executive', 'finance', 'architect', 'bank_admin'];
const VENDOR_ROLES: Array<User['role']> = ['admin', 'sales'];
/** Roles that can access vendor-side Platform Tools (Pricing Catalog, Margin Rules, etc.) — vendor super-user only */
const VENDOR_TOOLS_ROLES: Array<User['role']> = ['admin'];

/** SmartRedirect: sends authenticated users to the correct portal based on role. */
function SmartRedirect() {
  const { user, loading, isAuthenticated } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  // Vendor roles → vendor portal
  if (user.role === 'admin' || user.role === 'sales') {
    return <Navigate to="/vendor/dashboard" replace />;
  }

  // All others (bank_user, bank_executive, finance, architect, bank_admin) → bank portal
  return <Navigate to="/bank/dashboard" replace />;
}

function App() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  return (
    <Routes>
      {/* Public */}
      <Route
        path="/login"
        element={!isAuthenticated ? <LoginPage /> : <SmartRedirect />}
      />

      {/* Root → SmartRedirect */}
      <Route path="/" element={<SmartRedirect />} />

      {/* ==================== BANK PORTAL ==================== */}
      <Route
        path="/bank"
        element={
          <RequireRole allowedRoles={BANK_ROLES}>
            <BankLayout />
          </RequireRole>
        }
      >
        <Route index element={<Navigate to="/bank/dashboard" replace />} />
        <Route path="dashboard" element={<BankDashboardPage />} />
        <Route path="projects" element={<ProjectListPage />} />
        <Route path="projects/:id" element={<ErrorBoundary><ProjectDetailPage /></ErrorBoundary>} />
        <Route path="projects/:id/estimate" element={<ErrorBoundary><ProjectEstimationPage /></ErrorBoundary>} />
        <Route path="projects/:id/customize" element={<ErrorBoundary><CustomizationBuilderPage /></ErrorBoundary>} />
        <Route path="projects/:id/publish" element={<ErrorBoundary><RFPPublisherPage /></ErrorBoundary>} />
        <Route path="projects/:id/comparison" element={<ErrorBoundary><VendorComparisonPage /></ErrorBoundary>} />
        {/* Users — bank_admin only */}
        <Route path="users" element={
          <RequireRole allowedRoles={['bank_admin']}><ErrorBoundary><UsersPage /></ErrorBoundary></RequireRole>
        } />
      </Route>

      {/* ==================== VENDOR PORTAL ==================== */}
      <Route
        path="/vendor"
        element={
          <RequireRole allowedRoles={VENDOR_ROLES}>
            <VendorLayout />
          </RequireRole>
        }
      >
        <Route index element={<Navigate to="/vendor/dashboard" replace />} />
        <Route path="dashboard" element={<VendorDashboardPage />} />
        <Route path="invitations" element={<VendorInvitationsPage />} />
        <Route path="invitations/:id" element={<ErrorBoundary><VendorRFPDetailPage /></ErrorBoundary>} />
        <Route path="projects" element={<ProjectListPage />} />
        <Route path="projects/:id" element={<ErrorBoundary><ProjectDetailPage /></ErrorBoundary>} />
        <Route path="projects/:id/quote" element={<ErrorBoundary><ProjectDetailPage /></ErrorBoundary>} />
        {/* Platform Tools — vendor super-user (admin) only */}
        <Route path="catalog" element={
          <RequireRole allowedRoles={VENDOR_TOOLS_ROLES}><CatalogPage /></RequireRole>
        } />
        <Route path="margin-rules" element={
          <RequireRole allowedRoles={VENDOR_TOOLS_ROLES}><MarginRulesPage /></RequireRole>
        } />
        <Route path="finance-intelligence" element={
          <RequireRole allowedRoles={VENDOR_TOOLS_ROLES}><FinanceIntelligencePage /></RequireRole>
        } />
        <Route path="benchmarks" element={
          <RequireRole allowedRoles={VENDOR_TOOLS_ROLES}><ErrorBoundary><BenchmarkExplorerPage /></ErrorBoundary></RequireRole>
        } />
      </Route>

      {/* ==================== LEGACY REDIRECTS ==================== */}
      {/* Bare legacy paths — redirect to the correct portal without rendering any layout */}
      <Route path="/users" element={<Navigate to="/bank/users" replace />} />
      <Route path="/projects" element={<SmartRedirect />} />
      <Route path="/projects/:id" element={<SmartRedirect />} />
      <Route path="/catalog" element={<SmartRedirect />} />
      <Route path="/margin-rules" element={<SmartRedirect />} />
      <Route path="/finance-intelligence" element={<SmartRedirect />} />
      <Route path="/benchmarks" element={<SmartRedirect />} />
      <Route path="/dashboard" element={<SmartRedirect />} />

      {/* Catch-all */}
      <Route path="*" element={<SmartRedirect />} />
    </Routes>
  );
}

export default App;
