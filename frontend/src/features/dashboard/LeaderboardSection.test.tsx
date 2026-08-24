import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { LeaderboardSection } from './LeaderboardSection';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('LeaderboardSection', () => {
  it('renders nothing when VITE_LEADERBOARD_URL is unset', () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', '');
    renderWithProviders(<LeaderboardSection />);
    expect(screen.queryByTestId('leaderboard-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('sync-score')).not.toBeInTheDocument();
  });

  it('renders a link to the deployed page and a sync button when configured', () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    renderWithProviders(<LeaderboardSection />);
    const link = screen.getByTestId('leaderboard-link');
    expect(link).toHaveAttribute('href', 'https://gre-leaderboard.onrender.com/');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByTestId('sync-score')).toBeInTheDocument();
  });

  it('syncs the score and shows the returned status', async () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    const fetchMock = vi.fn(
      async (_url: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify({ ok: true, detail: 'Score synced.' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    );
    vi.stubGlobal('fetch', fetchMock);

    renderWithProviders(<LeaderboardSection />);
    await userEvent.click(screen.getByTestId('sync-score'));

    await waitFor(() => expect(screen.getByTestId('sync-result')).toBeInTheDocument());
    expect(screen.getByTestId('sync-result')).toHaveTextContent('Score synced.');
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/leaderboard/sync'),
      expect.objectContaining({ method: 'POST' }),
    );
  });
});
