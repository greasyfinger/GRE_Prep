import { type ReactNode } from 'react';
import { Provider, defaultTheme } from '@adobe/react-spectrum';
import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { createQueryClient } from './queryClient';

interface ProvidersProps {
  children: ReactNode;
  queryClient?: QueryClient;
  /** Router-aware navigation, injected in main.tsx. Omitted in unit tests. */
  navigate?: (path: string) => void;
}

/**
 * Application-wide providers: Adobe React Spectrum theme provider and the
 * React Query cache. Spectrum's `router` prop lets Spectrum links/buttons
 * participate in client-side navigation.
 */
export function Providers({ children, queryClient, navigate }: ProvidersProps) {
  const client = queryClient ?? createQueryClient();
  return (
    <QueryClientProvider client={client}>
      <Provider
        theme={defaultTheme}
        colorScheme="light"
        locale="en-US"
        router={navigate ? { navigate } : undefined}
      >
        {children}
      </Provider>
    </QueryClientProvider>
  );
}
