import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { kioskLock } from '@/services/kioskLock';

interface ProtectedRouteProps {
  children: React.ReactNode;
  /**
   * Role allowed on this route. When omitted the route is staff-only
   * (admin or staff): parents are sent to their own portal at /parent.
   */
  requiredRole?: 'admin' | 'staff' | 'parent';
}

const STAFF_ROLES = ['admin', 'staff'];

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children, requiredRole }) => {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
      </div>
    );
  }

  if (!user) {
    // Redirect to login if not authenticated
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // A tablet in kiosk mode stays there until staff type their password.
  if (STAFF_ROLES.includes(user.role) && kioskLock.isOn()) {
    return <Navigate to="/kiosk" replace />;
  }

  const allowed = requiredRole
    ? user.role === requiredRole
    : STAFF_ROLES.includes(user.role);

  if (!allowed) {
    // Redirect to appropriate home based on role
    // Unknown roles go to /login rather than bouncing between protected routes.
    const home =
      user.role === 'parent' ? '/parent' : STAFF_ROLES.includes(user.role) ? '/dashboard' : '/login';
    return <Navigate to={home} replace />;
  }

  return <>{children}</>;
};
