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

/** A fetch stub routing the endpoints the section touches. */
function stubFetch(opts: { username?: string; sync: LeaderboardSyncBody }) {
  return vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const u = String(url);
    const json = (b: unknown, status = 200) =>
      new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } });
    if (u.includes('/analytics/plan/settings') && init?.method === 'PUT') {
      return json({ leaderboard_username: 'ignored' });
    }
    if (u.includes('/analytics/plan/settings')) {
      return json({ leaderboard_username: opts.username ?? null });
    }
    if (u.includes('/leaderboard/sync')) {
      return json(opts.sync);
    }
    return json({}, 404);
  });
}

type LeaderboardSyncBody = { ok: boolean; detail: string; name_taken: boolean };

describe('LeaderboardSection', () => {
  it('renders nothing when VITE_LEADERBOARD_URL is unset', () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', '');
    renderWithProviders(<LeaderboardSection />);
    expect(screen.queryByTestId('leaderboard-section')).not.toBeInTheDocument();
  });

  it('renders username field, sync button, and external link when configured', async () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    vi.stubGlobal('fetch', stubFetch({ username: 'alice', sync: { ok: true, detail: 'Score synced.', name_taken: false } }));
    renderWithProviders(<LeaderboardSection />);

    const link = screen.getByTestId('leaderboard-link');
    expect(link).toHaveAttribute('href', 'https://gre-leaderboard.onrender.com/');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    // Username prefilled from plan settings.
    await waitFor(() => expect(screen.getByTestId('leaderboard-username')).toHaveValue('alice'));
    expect(screen.getByTestId('sync-score')).toBeInTheDocument();
  });

  it('syncs the score and shows the returned status', async () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    vi.stubGlobal('fetch', stubFetch({ username: 'alice', sync: { ok: true, detail: 'Score synced.', name_taken: false } }));
    renderWithProviders(<LeaderboardSection />);

    await waitFor(() => expect(screen.getByTestId('leaderboard-username')).toHaveValue('alice'));
    await userEvent.click(screen.getByTestId('sync-score'));

    await waitFor(() => expect(screen.getByTestId('sync-result')).toBeInTheDocument());
    expect(screen.getByTestId('sync-result')).toHaveTextContent('Score synced.');
  });

  it('shows a name-taken message and asks for a different name on collision', async () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    vi.stubGlobal('fetch', stubFetch({ username: 'alice', sync: { ok: false, detail: 'That name is already taken.', name_taken: true } }));
    renderWithProviders(<LeaderboardSection />);

    await waitFor(() => expect(screen.getByTestId('leaderboard-username')).toHaveValue('alice'));
    await userEvent.click(screen.getByTestId('sync-score'));

    await waitFor(() => expect(screen.getByTestId('sync-name-taken')).toBeInTheDocument());
    expect(screen.getByTestId('sync-name-taken')).toHaveTextContent(/pick a different/i);
  });
});
