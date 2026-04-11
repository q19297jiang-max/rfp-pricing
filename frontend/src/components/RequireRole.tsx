import { Navigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import type { User } from '../types';

interface RequireRoleProps {
  allowedRoles: Array<User['role']>;
  children: React.ReactNode;
}

/**
 * Route guard component that restricts access based on user roles.
 * Redirects to dashboard if user doesn't have required role.
 */
export default function RequireRole({ allowedRoles, children }: RequireRoleProps) {
  const { user, loading, isAuthenticated } = useAuth();

  // Show loading spinner while checking authentication
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  // Redirect to login if not authenticated
  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  // Redirect to dashboard if user doesn't have required role
  if (!allowedRoles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }

  // User has required role, render children
  return <>{children}</>;
}
