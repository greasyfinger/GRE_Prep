import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { PilePage } from './PilePage';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('PilePage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('lists words for a valid pile with the total count', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({
        pile: 'not_done',
        total: 2,
        items: [
          { id: 1, slug: 'abate', word: 'abate', group_number: 1, is_active: true },
          { id: 2, slug: 'cogent', word: 'cogent', group_number: 1, is_active: true },
        ],
      }),
    );
    renderWithProviders(<PilePage />, { route: '/piles/not_done', path: '/piles/:pile' });

    await waitFor(() => expect(screen.getByTestId('pile-page-not_done')).toBeInTheDocument());
    expect(screen.getByRole('heading', { name: /Not Done/i })).toHaveTextContent('(2)');
    expect(screen.getByText('abate')).toBeInTheDocument();
    expect(screen.getByText('cogent')).toBeInTheDocument();
  });

  it('shows an empty state when the pile has no words', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({ pile: 'revision', total: 0, items: [] }),
    );
    renderWithProviders(<PilePage />, { route: '/piles/revision', path: '/piles/:pile' });
    await waitFor(() => expect(screen.getByTestId('empty-state')).toBeInTheDocument());
  });

  it('rejects an unknown pile name', () => {
    renderWithProviders(<PilePage />, { route: '/piles/bogus', path: '/piles/:pile' });
    expect(screen.getByRole('heading', { name: /Unknown pile/i })).toBeInTheDocument();
  });

  it('shows a backend-unavailable state on network error', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new TypeError('down'));
    renderWithProviders(<PilePage />, { route: '/piles/done', path: '/piles/:pile' });
    await waitFor(() => expect(screen.getByTestId('backend-unavailable')).toBeInTheDocument());
  });
});
