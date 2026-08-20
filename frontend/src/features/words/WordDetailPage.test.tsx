import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { WordDetailPage } from './WordDetailPage';

const WORD = {
  id: 1,
  slug: 'abate',
  word: 'abate',
  normalized: 'abate',
  group_number: 1,
  is_active: true,
  pronunciation_url: null,
  definitions: [
    {
      part_of_speech: 'verb',
      definition: 'to lessen',
      synonyms: [],
      source_name: 'GRE Prep Deterministic Fixture',
      license: 'CC0-1.0',
    },
  ],
  examples: [],
  etymologies: [
    {
      part_of_speech: 'verb',
      lemma: null,
      text: 'From Latin battuere.',
      source_name: 'English Wiktionary (Kaikki)',
      license: 'CC-BY-SA-4.0',
      license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
      canonical_url: 'https://en.wiktionary.org/wiki/abate',
    },
  ],
  pronunciations: [],
  relations: [],
};

function renderAt(slug: string) {
  return renderWithProviders(<WordDetailPage />, {
    route: `/words/${slug}`,
    path: '/words/:slug',
  });
}

describe('WordDetailPage', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/catalog/words/abate')) {
          return Promise.resolve(
            new Response(JSON.stringify(WORD), {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            }),
          );
        }
        if (url.includes('/catalog/words/missing')) {
          return Promise.resolve(
            new Response(JSON.stringify({ title: 'Not found', status: 404 }), {
              status: 404,
              headers: { 'Content-Type': 'application/problem+json' },
            }),
          );
        }
        return Promise.resolve(new Response('{}', { status: 200 }));
      }),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('renders the word with its sourced etymology attribution', async () => {
    renderAt('abate');
    await waitFor(() => expect(screen.getByTestId('word-detail-page')).toBeInTheDocument());
    expect(screen.getByTestId('etymology-section')).toBeInTheDocument();
    expect(screen.getByText(/Sourced · English Wiktionary/)).toBeInTheDocument();
  });

  it('shows an error state for an unknown word', async () => {
    renderAt('missing');
    await waitFor(() => expect(screen.getByTestId('error-state')).toBeInTheDocument());
  });
});
