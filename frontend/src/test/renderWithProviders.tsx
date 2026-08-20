import { type ReactElement, type ReactNode } from 'react';
import { render, type RenderOptions } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient } from '@tanstack/react-query';
import { Providers } from '../app/Providers';

interface Options extends RenderOptions {
  /** Initial URL for the in-memory router. */
  route?: string;
  /** Route pattern to mount the element under (enables useParams). */
  path?: string;
}

/**
 * Render a component inside the full provider stack (Spectrum + React Query +
 * a MemoryRouter) with retries disabled so failing queries surface promptly.
 *
 * Pass `path` to mount the element under a Route pattern so hooks like
 * `useParams` resolve from `route`.
 */
export function renderWithProviders(
  ui: ReactElement,
  { route = '/', path, ...options }: Options = {},
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });

  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <MemoryRouter initialEntries={[route]}>
        <Providers queryClient={queryClient}>
          {path ? (
            <Routes>
              <Route path={path} element={children} />
            </Routes>
          ) : (
            children
          )}
        </Providers>
      </MemoryRouter>
    );
  }

  return { queryClient, ...render(ui, { wrapper: Wrapper, ...options }) };
}
