import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../test/renderWithProviders';
import { App } from './App';

function setViewport(width: number, height: number) {
  Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: width });
  Object.defineProperty(window, 'innerHeight', {
    writable: true,
    configurable: true,
    value: height,
  });
  window.dispatchEvent(new Event('resize'));
}

describe('AppShell', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  function mockVersionOk() {
    // Return a fresh Response per call: a Response body can only be read once,
    // and both BackendStatus and DashboardPage fetch on mount.
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation(
      (input: RequestInfo | URL) => {
        const url = String(input);
        let body: unknown;
        if (url.includes('/study/sections')) {
          body = { to_learn: 8, learned: 0, backlog: 0, total: 8 };
        } else if (url.includes('/analytics/') || url.includes('/analytics')) {
          body = {}; // supplementary — dashboard won't crash if empty
        } else {
          body = { name: 'gre-prep-backend', version: '0.1.0', environment: 'test' };
        }
        return Promise.resolve(
          new Response(JSON.stringify(body), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      },
    );
  }

  it('renders the Spectrum application shell with primary navigation', async () => {
    mockVersionOk();
    renderWithProviders(<App />);

    // App title heading (level 1).
    expect(screen.getByRole('heading', { level: 1, name: /GRE Vocabulary Tutor/i })).toBeInTheDocument();
    // Primary nav landmark and its links.
    const nav = screen.getByRole('navigation', { name: /primary/i });
    expect(nav).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Learn' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Review' })).toBeInTheDocument();
    // Dashboard is the default route (it mounts and begins loading its data).
    await waitFor(() =>
      expect(screen.getByRole('heading', { level: 2, name: /Dashboard/i })).toBeInTheDocument(),
    );
  });

  it('shows backend-online status once version resolves', async () => {
    mockVersionOk();
    renderWithProviders(<App />);
    await waitFor(() =>
      expect(screen.getByRole('status', { name: /backend online/i })).toBeInTheDocument(),
    );
  });

  it('shows backend-offline status when the backend is unreachable', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new TypeError('network'));
    renderWithProviders(<App />);
    await waitFor(() =>
      expect(screen.getByRole('status', { name: /backend offline/i })).toBeInTheDocument(),
    );
  });

  it('renders usably at mobile width (390x844)', () => {
    mockVersionOk();
    setViewport(390, 844);
    renderWithProviders(<App />);
    expect(screen.getByRole('heading', { level: 1, name: /GRE Vocabulary Tutor/i })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: /primary/i })).toBeInTheDocument();
  });

  it('renders usably at desktop width (1440x900)', () => {
    mockVersionOk();
    setViewport(1440, 900);
    renderWithProviders(<App />);
    expect(screen.getByRole('heading', { level: 1, name: /GRE Vocabulary Tutor/i })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: /primary/i })).toBeInTheDocument();
  });
});
