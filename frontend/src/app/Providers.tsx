import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Provider, defaultTheme } from '@adobe/react-spectrum';
import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { createQueryClient } from './queryClient';
import {
  ThemeContext,
  getInitialScheme,
  STORAGE_KEY,
  type ColorScheme,
} from './theme';

// ─── Providers component ──────────────────────────────────────────────────────

interface ProvidersProps {
  children: ReactNode;
  queryClient?: QueryClient;
  /** Router-aware navigation, injected in main.tsx. Omitted in unit tests. */
  navigate?: (path: string) => void;
}

/**
 * Application-wide providers: Adobe React Spectrum theme provider (with
 * persisted light/dark colorScheme), React Query cache, and a ThemeContext
 * that exposes the toggle to children (AppShell header button).
 */
export function Providers({ children, queryClient, navigate }: ProvidersProps) {
  const client = queryClient ?? createQueryClient();
  const [colorScheme, setColorScheme] = useState<ColorScheme>(getInitialScheme);

  // Persist preference whenever it changes.
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, colorScheme);
    } catch {
      // ignore
    }
  }, [colorScheme]);

  const toggleColorScheme = useCallback(() => {
    setColorScheme((prev) => (prev === 'light' ? 'dark' : 'light'));
  }, []);

  return (
    <ThemeContext.Provider value={{ colorScheme, toggleColorScheme }}>
      <QueryClientProvider client={client}>
        <Provider
          theme={defaultTheme}
          colorScheme={colorScheme}
          locale="en-US"
          router={navigate ? { navigate } : undefined}
        >
          {children}
        </Provider>
      </QueryClientProvider>
    </ThemeContext.Provider>
  );
}
