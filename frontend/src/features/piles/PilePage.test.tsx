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

  it('offers "Mark as learned" on Revision items and posts a promote move', async () => {
    const userEvent = (await import('@testing-library/user-event')).default;
    const moves: Array<Record<string, unknown>> = [];
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation(
      (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/study/moves')) {
          moves.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return Promise.resolve(jsonResponse({ graded: false, attempt_id: 1, created: true }));
        }
        if (url.includes('/catalog/piles/revision')) {
          return Promise.resolve(
            jsonResponse({
              pile: 'revision',
              total: 1,
              items: [{ id: 1, slug: 'abate', word: 'abate', group_number: 1, is_active: true }],
            }),
          );
        }
        return Promise.resolve(jsonResponse({}, 404));
      },
    );
    const user = userEvent.setup();
    renderWithProviders(<PilePage />, { route: '/piles/revision', path: '/piles/:pile' });
    await waitFor(() => expect(screen.getByTestId('move-promote')).toBeInTheDocument());
    await user.click(screen.getByTestId('move-promote'));
    await waitFor(() => expect(moves).toHaveLength(1));
    expect(moves[0]?.direction).toBe('promote');
    expect(moves[0]?.word_id).toBe(1);
  });

  it('offers "Move out of learned" on Done items and posts a demote move', async () => {
    const userEvent = (await import('@testing-library/user-event')).default;
    const moves: Array<Record<string, unknown>> = [];
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation(
      (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/study/moves')) {
          moves.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return Promise.resolve(jsonResponse({ graded: false, attempt_id: 1, created: true }));
        }
        if (url.includes('/catalog/piles/done')) {
          return Promise.resolve(
            jsonResponse({
              pile: 'done',
              total: 1,
              items: [{ id: 2, slug: 'cogent', word: 'cogent', group_number: 1, is_active: true }],
            }),
          );
        }
        return Promise.resolve(jsonResponse({}, 404));
      },
    );
    const user = userEvent.setup();
    renderWithProviders(<PilePage />, { route: '/piles/done', path: '/piles/:pile' });
    await waitFor(() => expect(screen.getByTestId('move-demote')).toBeInTheDocument());
    await user.click(screen.getByTestId('move-demote'));
    await waitFor(() => expect(moves).toHaveLength(1));
    expect(moves[0]?.direction).toBe('demote');
    expect(moves[0]?.word_id).toBe(2);
  });

  it('shows no move control on Not Done items', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue(
      jsonResponse({
        pile: 'not_done',
        total: 1,
        items: [{ id: 1, slug: 'abate', word: 'abate', group_number: 1, is_active: true }],
      }),
    );
    renderWithProviders(<PilePage />, { route: '/piles/not_done', path: '/piles/:pile' });
    await waitFor(() => expect(screen.getByTestId('pile-page-not_done')).toBeInTheDocument());
    expect(screen.queryByTestId('move-promote')).not.toBeInTheDocument();
    expect(screen.queryByTestId('move-demote')).not.toBeInTheDocument();
  });
});
