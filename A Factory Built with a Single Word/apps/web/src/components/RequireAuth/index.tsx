import { type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAppStore } from '@/stores/useAppStore';

/** 无需登录即可访问的路由 */
const PUBLIC_PATHS = ['/login', '/register', '/forgot-password', '/help'];
/** 已登录后访问会重定向回首页的认证页 */
const AUTH_ONLY_PATHS = ['/login', '/register', '/forgot-password'];

interface RequireAuthProps {
  children: ReactNode;
}

export function RequireAuth({ children }: RequireAuthProps) {
  const user = useAppStore((s) => s.user);
  const token = useAppStore((s) => s.token);
  const location = useLocation();

  if ((!user || !token) && !PUBLIC_PATHS.includes(location.pathname)) {
    return <Navigate to="/login" state={{ from: `${location.pathname}${location.search}` }} replace />;
  }

  if (user && token && AUTH_ONLY_PATHS.includes(location.pathname)) {
    return <Navigate to="/" replace />;
  }

  return <>{children}</>;
}
