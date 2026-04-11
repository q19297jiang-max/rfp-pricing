import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout';
import RequireRole from './components/RequireRole';
import { ErrorBoundary } from './components/ErrorBoundary';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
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
import { useAuth } from './hooks/useAuth';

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
      <Route
        path="/login"
        element={!isAuthenticated ? <LoginPage /> : <Navigate to="/" replace />}
      />
      <Route
        path="/"
        element={
          !isAuthenticated ? <Navigate to="/login" replace /> : <Layout />
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="users" element={<RequireRole allowedRoles={['admin']}><ErrorBoundary><UsersPage /></ErrorBoundary></RequireRole>} />
        <Route path="catalog" element={<CatalogPage />} />
        <Route path="margin-rules" element={<MarginRulesPage />} />
        <Route path="finance-intelligence" element={<FinanceIntelligencePage />} />
        <Route path="projects" element={<ProjectListPage />} />
        <Route path="projects/:id" element={<ErrorBoundary><ProjectDetailPage /></ErrorBoundary>} />
        <Route path="projects/:id/estimate" element={<ErrorBoundary><ProjectEstimationPage /></ErrorBoundary>} />
        <Route path="projects/:id/customize" element={<ErrorBoundary><CustomizationBuilderPage /></ErrorBoundary>} />
        <Route path="projects/:id/publish" element={<ErrorBoundary><RFPPublisherPage /></ErrorBoundary>} />
        <Route path="projects/:id/comparison" element={<ErrorBoundary><VendorComparisonPage /></ErrorBoundary>} />
        <Route path="benchmarks" element={<ErrorBoundary><BenchmarkExplorerPage /></ErrorBoundary>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
