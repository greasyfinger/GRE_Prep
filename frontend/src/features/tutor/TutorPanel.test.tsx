import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { TutorPanel } from './TutorPanel';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const GENERATED_EXPLAIN = {
  action: 'explain',
  available: true,
  cached: false,
  response: {
    content_type: 'generated',
    explanation: 'Abate means to become less intense.',
    meta: { model: 'fake', prompt_version: 'p1', schema_version: 's1', source_hashes: ['h'] },
    citations: [
      {
        source_name: 'English Wiktionary (Kaikki)',
        canonical_url: 'https://en.wiktionary.org/wiki/abate',
        license: 'CC-BY-SA-4.0',
      },
    ],
  },
  error: null,
};

const UNAVAILABLE = {
  action: 'explain',
  available: false,
  cached: false,
  response: null,
  error: 'Tutor model not configured.',
};

describe('TutorPanel', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  function stub(response: unknown) {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        if (String(input).includes('/tutor/')) return Promise.resolve(jsonResponse(response));
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );
  }

  it('labels generated content and renders keyboard-accessible citations', async () => {
    const user = userEvent.setup();
    stub(GENERATED_EXPLAIN);
    renderWithProviders(<TutorPanel slug="abate" />);

    await user.click(screen.getByTestId('tutor-action-explain'));
    await waitFor(() => expect(screen.getByTestId('tutor-generated')).toBeInTheDocument());

    // Every generated item is labeled "Generated".
    expect(screen.getByText('Generated')).toBeInTheDocument();
    expect(screen.getByText(/Abate means to become less intense/)).toBeInTheDocument();

    // Citations are real, keyboard-focusable links.
    const citations = screen.getByTestId('tutor-citations');
    const link = within(citations).getByRole('link', {
      name: /Source: English Wiktionary \(Kaikki\) \(CC-BY-SA-4.0\)/,
    });
    expect(link).toHaveAttribute('href', 'https://en.wiktionary.org/wiki/abate');
    // Focusable by keyboard. Wrap the imperative focus in act(): Spectrum's Link
    // updates focus-visible state on focus, and that update happens outside
    // React's event loop here, so without act() React warns it was not wrapped.
    act(() => {
      link.focus();
    });
    expect(link).toHaveFocus();
  });

  it('shows a non-blocking fallback when the tutor is unavailable', async () => {
    const user = userEvent.setup();
    stub(UNAVAILABLE);
    renderWithProviders(<TutorPanel slug="abate" />);

    await user.click(screen.getByTestId('tutor-action-explain'));
    await waitFor(() => expect(screen.getByTestId('tutor-fallback')).toBeInTheDocument());
    expect(screen.getByText(/Tutor unavailable/)).toBeInTheDocument();
    // The panel (and thus the surrounding study flow) is still present/usable.
    expect(screen.getByTestId('tutor-panel')).toBeInTheDocument();
    expect(screen.getByTestId('tutor-action-explain')).toBeEnabled();
  });

  it('marks a cached result', async () => {
    const user = userEvent.setup();
    stub({ ...GENERATED_EXPLAIN, cached: true });
    renderWithProviders(<TutorPanel slug="abate" />);

    await user.click(screen.getByTestId('tutor-action-explain'));
    await waitFor(() => expect(screen.getByTestId('tutor-generated')).toBeInTheDocument());
    expect(screen.getByText('Cached')).toBeInTheDocument();
  });

  it('shows a loading state while generating', async () => {
    const user = userEvent.setup();
    // A fetch that never resolves keeps the pending state visible.
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => {})),
    );
    renderWithProviders(<TutorPanel slug="abate" />);
    await user.click(screen.getByTestId('tutor-action-explain'));
    await waitFor(() => expect(screen.getByTestId('tutor-loading')).toBeInTheDocument());
  });

  it('renders examples as a list', async () => {
    const user = userEvent.setup();
    stub({
      action: 'examples',
      available: true,
      cached: false,
      response: {
        content_type: 'generated',
        examples: ['He tried to abate the noise.', 'The storm abated.'],
        meta: { model: 'f', prompt_version: 'p', schema_version: 's', source_hashes: [] },
        citations: [],
      },
      error: null,
    });
    renderWithProviders(<TutorPanel slug="abate" />);
    await user.click(screen.getByTestId('tutor-action-examples'));
    await waitFor(() => expect(screen.getByTestId('tutor-generated')).toBeInTheDocument());
    expect(screen.getByText('He tried to abate the noise.')).toBeInTheDocument();
    expect(screen.getByText('The storm abated.')).toBeInTheDocument();
  });
});
