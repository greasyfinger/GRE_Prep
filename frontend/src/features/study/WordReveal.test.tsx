import { describe, expect, it } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { WordReveal } from './WordReveal';
import type { WordDetail } from '../../api/catalog';

const ENRICHED: WordDetail = {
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
      synonyms: ['subside'],
      source_name: 'GRE Prep Deterministic Fixture',
      license: 'CC0-1.0',
    },
  ],
  examples: [],
  etymologies: [
    {
      part_of_speech: 'verb',
      lemma: null,
      text: 'From Latin battuere “to beat”.',
      source_name: 'English Wiktionary (Kaikki)',
      license: 'CC-BY-SA-4.0',
      license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
      canonical_url: 'https://en.wiktionary.org/wiki/abate',
    },
  ],
  pronunciations: [
    {
      ipa: '/əˈbeɪt/',
      audio_url: 'https://example.invalid/abate.ogg',
      source_name: 'English Wiktionary (Kaikki)',
      license: 'CC-BY-SA-4.0',
      license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
    },
  ],
  relations: [
    {
      kind: 'synonym',
      target_lemma: 'subside',
      target_slug: null,
      source_name: 'Open English WordNet',
      license: 'CC-BY-4.0',
      license_url: 'https://creativecommons.org/licenses/by/4.0/',
      canonical_url: 'https://en-word.net/id/oewn-00245457-v',
    },
    {
      kind: 'hypernym',
      target_lemma: 'decrease',
      target_slug: null,
      source_name: 'Open English WordNet',
      license: 'CC-BY-4.0',
      license_url: 'https://creativecommons.org/licenses/by/4.0/',
      canonical_url: 'https://en-word.net/id/oewn-00146138-v',
    },
  ],
};

const BARE: WordDetail = {
  ...ENRICHED,
  etymologies: [],
  pronunciations: [],
  relations: [],
};

describe('WordReveal enrichment attribution', () => {
  it('renders etymology with accessible Wiktionary CC BY-SA attribution', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('etymology-section');
    expect(within(section).getByText(/From Latin battuere/)).toBeInTheDocument();
    // Attribution badge names the source (visible + read by AT).
    expect(within(section).getByText(/Sourced · English Wiktionary/)).toBeInTheDocument();
    // License is a keyboard-focusable link to the license text.
    const licenseLink = within(section).getByRole('link', { name: /License: CC-BY-SA-4.0/ });
    expect(licenseLink).toHaveAttribute('href', 'https://creativecommons.org/licenses/by-sa/4.0/');
  });

  it('renders lexical relations grouped by kind with OEWN attribution', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('relations-section');
    expect(within(section).getByText(/Synonyms:/)).toBeInTheDocument();
    expect(within(section).getByText(/Broader terms:/)).toBeInTheDocument();
    expect(within(section).getAllByText(/Sourced · Open English WordNet/).length).toBe(2);
  });

  it('renders pronunciation IPA with attribution', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('pronunciation-section');
    expect(within(section).getByText('/əˈbeɪt/')).toBeInTheDocument();
  });

  it('omits enrichment sections entirely when there is no sourced data', () => {
    renderWithProviders(<WordReveal word={BARE} />);
    expect(screen.queryByTestId('etymology-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('relations-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('pronunciation-section')).not.toBeInTheDocument();
    // Imported definition still shows.
    expect(screen.getByText('to lessen')).toBeInTheDocument();
  });
});
