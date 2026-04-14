import { Navigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import type { User } from '../types';

interface RequireRoleProps {
  allowedRoles: Array<User['role']>;
  children: React.ReactNode;
}

const VENDOR_ROLES = new Set<User['role']>(['admin', 'sales']);

/**
 * Route guard component that restricts access based on user roles.
 * - Unauthenticated → /login
 * - Wrong role → redirect to correct portal dashboard
 */
export default function RequireRole({ allowedRoles, children }: RequireRoleProps) {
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

  if (!allowedRoles.includes(user.role)) {
    // Send to the correct portal based on user role
    const fallback = VENDOR_ROLES.has(user.role) ? '/vendor/dashboard' : '/bank/dashboard';
    return <Navigate to={fallback} replace />;
  }

  return <>{children}</>;
}

