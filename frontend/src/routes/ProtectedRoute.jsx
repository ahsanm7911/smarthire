import { Navigate, Outlet, useLocation } from 'react-router-dom'
import Spinner from '../components/Spinner'
import { useAuth } from '../context/AuthContext'

export function ProtectedRoute({ roles }) {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) return <Spinner full />
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  if (roles && !roles.includes(user.role)) return <Navigate to="/dashboard" replace />
  return <Outlet />
}

/** For login/register: bounce already-signed-in users to the dashboard. */
export function GuestRoute() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner full />
  if (user) return <Navigate to="/dashboard" replace />
  return <Outlet />
}
