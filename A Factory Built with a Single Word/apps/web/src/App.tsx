import { useEffect, useMemo, useState } from 'react';
import { ConfigProvider, App as AntApp } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';
import { StyleProvider } from 'antd-style';
import { createTheme } from '@/styles/theme';
import { GlobalStyle } from '@/styles/global';
import { queryClient } from '@/api/queryClient';
import { AppRoutes } from '@/routes';
import { useAppStore } from '@/stores/useAppStore';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { ToastListener } from '@/components/ToastListener';

export default function App() {
  const themeMode = useAppStore((state) => state.user?.preferences?.theme ?? 'light');
  const [systemTheme, setSystemTheme] = useState<'light' | 'dark'>(() =>
    window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light',
  );
  const resolvedTheme = themeMode === 'system' ? systemTheme : themeMode;
  const antdTheme = useMemo(() => createTheme(resolvedTheme), [resolvedTheme]);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const sync = (event?: MediaQueryListEvent) => setSystemTheme((event?.matches ?? media.matches) ? 'dark' : 'light');
    sync();
    media.addEventListener('change', sync);
    return () => media.removeEventListener('change', sync);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = resolvedTheme;
  }, [resolvedTheme]);

  return (
    <StyleProvider hashPriority="high">
      <ConfigProvider theme={antdTheme} locale={zhCN}>
        <AntApp>
          <ToastListener />
          <QueryClientProvider client={queryClient}>
            <GlobalStyle />
            <ErrorBoundary>
              <BrowserRouter>
                <AppRoutes />
              </BrowserRouter>
            </ErrorBoundary>
          </QueryClientProvider>
        </AntApp>
      </ConfigProvider>
    </StyleProvider>
  );
}
