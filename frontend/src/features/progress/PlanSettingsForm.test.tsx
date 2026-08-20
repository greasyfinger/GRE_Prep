import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { PlanSettingsForm } from './PlanSettingsForm';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const SETTINGS = {
  timezone: 'America/New_York',
  study_days: [1, 2, 3, 4, 5],
  daily_target: 10,
  daily_new_limit: 10,
  total_words: 100,
  start_date: '2026-01-01',
  target_date: '2026-03-01',
};

describe('PlanSettingsForm', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('loads current settings into the form', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(SETTINGS)));
    renderWithProviders(<PlanSettingsForm />);
    await waitFor(() => expect(screen.getByTestId('plan-settings-form')).toBeInTheDocument());
    expect(screen.getByRole('textbox', { name: /Timezone/ })).toHaveValue('America/New_York');
  });

  it('rejects a malformed date without calling the API', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(SETTINGS));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<PlanSettingsForm />);
    await waitFor(() => expect(screen.getByTestId('plan-settings-form')).toBeInTheDocument());

    const start = screen.getByRole('textbox', { name: /Plan start date/ });
    await user.clear(start);
    await user.type(start, 'nope');
    await user.click(screen.getByRole('button', { name: /save plan/i }));

    expect(await screen.findByTestId('plan-date-error')).toBeInTheDocument();
    // Only the initial GET happened; no PUT.
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('saves valid settings and shows confirmation', async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        return Promise.resolve(jsonResponse(SETTINGS));
      }
      return Promise.resolve(jsonResponse(SETTINGS));
    });
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<PlanSettingsForm />);
    await waitFor(() => expect(screen.getByTestId('plan-settings-form')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /save plan/i }));
    expect(await screen.findByTestId('plan-saved')).toBeInTheDocument();

    // A PUT was issued.
    const putCall = fetchMock.mock.calls.find(([, init]) => (init as RequestInit)?.method === 'PUT');
    expect(putCall).toBeDefined();
  });

  it('surfaces an API error on save failure', async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        return Promise.resolve(
          jsonResponse({ title: 'Unprocessable entity', detail: 'bad timezone', status: 422 }, 422),
        );
      }
      return Promise.resolve(jsonResponse(SETTINGS));
    });
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<PlanSettingsForm />);
    await waitFor(() => expect(screen.getByTestId('plan-settings-form')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /save plan/i }));
    expect(await screen.findByTestId('plan-save-error')).toHaveTextContent(/bad timezone/i);
  });
});
