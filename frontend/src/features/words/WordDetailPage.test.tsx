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

  function withReveal(schedulerState: unknown) {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/study/reveal/abate')) {
          return Promise.resolve(
            new Response(JSON.stringify({ word: WORD, scheduler_state: schedulerState }), {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            }),
          );
        }
        if (url.includes('/catalog/words/abate')) {
          return Promise.resolve(
            new Response(JSON.stringify(WORD), {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            }),
          );
        }
        return Promise.resolve(new Response('{}', { status: 200 }));
      }),
    );
  }

  it('renders the word with its sourced etymology attribution in the disclosure', async () => {
    renderAt('abate');
    await waitFor(() => expect(screen.getByTestId('word-detail-page')).toBeInTheDocument());
    expect(screen.getByTestId('etymology-section')).toBeInTheDocument();
    // Attribution moved to collapsed disclosure — no inline "Sourced ·" badge
    expect(screen.queryByText(/Sourced · English Wiktionary/)).not.toBeInTheDocument();
    // Attribution IS present in the disclosure
    const disclosure = screen.getByTestId('sources-disclosure');
    expect(disclosure).toBeInTheDocument();
    expect(disclosure.textContent).toMatch(/English Wiktionary/);
  });

  it('shows an error state for an unknown word', async () => {
    renderAt('missing');
    await waitFor(() => expect(screen.getByTestId('error-state')).toBeInTheDocument());
  });

  it('offers "Move out of learned" for a word in the Done pile', async () => {
    // review card not yet due -> Done -> demote available, promote hidden.
    withReveal({
      state: 'review',
      due: '2999-01-01T00:00:00Z',
      reps: 3,
      lapses: 0,
      algorithm: 'fsrs',
      algorithm_version: '4.1.2',
    });
    renderAt('abate');
    await waitFor(() => expect(screen.getByTestId('move-demote')).toBeInTheDocument());
    expect(screen.queryByTestId('move-promote')).not.toBeInTheDocument();
  });

  it('offers "Mark as learned" for a word in the Revision pile', async () => {
    // learning card -> Revision -> promote available, demote hidden.
    withReveal({
      state: 'learning',
      due: '2020-01-01T00:00:00Z',
      reps: 1,
      lapses: 0,
      algorithm: 'fsrs',
      algorithm_version: '4.1.2',
    });
    renderAt('abate');
    await waitFor(() => expect(screen.getByTestId('move-promote')).toBeInTheDocument());
    expect(screen.queryByTestId('move-demote')).not.toBeInTheDocument();
  });

  it('shows no move control for a never-introduced word', async () => {
    withReveal(null);
    renderAt('abate');
    await waitFor(() => expect(screen.getByTestId('word-detail-page')).toBeInTheDocument());
    expect(screen.queryByTestId('move-promote')).not.toBeInTheDocument();
    expect(screen.queryByTestId('move-demote')).not.toBeInTheDocument();
  });
});
