import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { DashboardPage } from './DashboardPage';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('DashboardPage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('shows a loading state first', () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockReturnValue(new Promise(() => {}));
    renderWithProviders(<DashboardPage />);
    expect(screen.getByTestId('loading-state')).toBeInTheDocument();
  });

  it('renders pile counts that reconcile with the API', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({ not_done: 5, revision: 2, done: 1, overdue: 1, total: 8 }),
    );
    renderWithProviders(<DashboardPage />);

    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    // Each pile card is a link to its view and shows its count.
    const links = screen.getAllByRole('link');
    const byHref = (href: string) => links.find((l) => l.getAttribute('href') === href);
    expect(byHref('/piles/not_done')).toHaveTextContent('5');
    expect(byHref('/piles/revision')).toHaveTextContent('2');
    expect(byHref('/piles/done')).toHaveTextContent('1');
    // Overdue banner is shown.
    expect(screen.getByTestId('overdue-banner')).toHaveTextContent(/1 overdue/i);
  });

  it('hides the overdue banner when nothing is overdue', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({ not_done: 8, revision: 0, done: 0, overdue: 0, total: 8 }),
    );
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    expect(screen.queryByTestId('overdue-banner')).not.toBeInTheDocument();
  });

  it('shows a backend-unavailable state on network error', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new TypeError('down'));
    renderWithProviders(<DashboardPage />);
    await waitFor(() =>
      expect(screen.getByTestId('backend-unavailable')).toBeInTheDocument(),
    );
  });

  it('shows an error state on API error', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({ title: 'Server error', status: 500 }, 500),
    );
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('error-state')).toBeInTheDocument());
  });
});
