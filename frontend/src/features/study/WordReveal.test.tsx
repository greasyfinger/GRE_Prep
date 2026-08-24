import { describe, expect, it } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { WordReveal } from './WordReveal';
import type { WordDetail } from '../../api/catalog';

// ─── Fixtures ────────────────────────────────────────────────────────────────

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
      synonyms: ['subside', 'diminish'],
      source_name: 'GRE Prep Deterministic Fixture',
      license: 'CC0-1.0',
    },
  ],
  examples: [{ text: 'The storm abated.', source_name: 'Some Source', license: 'CC0-1.0' }],
  etymologies: [
    {
      part_of_speech: 'verb',
      lemma: null,
      text: 'From Latin battuere "to beat".',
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

const WITH_GREEK_ETYMOLOGY: WordDetail = {
  ...ENRICHED,
  etymologies: [
    {
      part_of_speech: 'adjective',
      lemma: null,
      text: 'From Ancient Greek αὐστηρός (austēros, "bitter, harsh"), related to αὔω (auō).',
      source_name: 'English Wiktionary (Kaikki)',
      license: 'CC-BY-SA-4.0',
      license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
      canonical_url: 'https://en.wiktionary.org/wiki/austere',
    },
  ],
};

const BARE: WordDetail = {
  ...ENRICHED,
  examples: [],
  etymologies: [],
  pronunciations: [],
  relations: [],
};

const WITH_POLLY: WordDetail = {
  ...ENRICHED,
  pronunciation_url: 'https://gregmat-polly.s3.amazonaws.com/abate-pronunciation.mp3',
};

// ─── The word + meaning are the star ─────────────────────────────────────────

describe('WordReveal — meaning first', () => {
  it('shows the word and its definition prominently', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.getByRole('heading', { name: 'abate' })).toBeInTheDocument();
    expect(screen.getByText('to lessen')).toBeInTheDocument();
    expect(screen.getByText('verb')).toBeInTheDocument();
  });

  it('renders synonyms as chips (each synonym present)', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.getAllByText('subside').length).toBeGreaterThan(0);
    expect(screen.getByText('diminish')).toBeInTheDocument();
    // No "Synonyms: a, b" run-on text line anymore.
    expect(screen.queryByText(/Synonyms:\s/)).not.toBeInTheDocument();
  });

  it('renders the example and word origin sections', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.getByTestId('example-section')).toBeInTheDocument();
    expect(screen.getByText(/The storm abated\./)).toBeInTheDocument();
    expect(screen.getByTestId('etymology-section')).toBeInTheDocument();
  });

  it('renders related words grouped by kind (synonyms shown under definition, not repeated here)', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const rel = screen.getByTestId('relations-section');
    // Non-synonym relation kinds appear here.
    expect(within(rel).getByText('Broader terms')).toBeInTheDocument();
    expect(within(rel).getByText('decrease')).toBeInTheDocument();
    // Synonyms are NOT duplicated in the relations section.
    expect(within(rel).queryByText('Synonyms')).not.toBeInTheDocument();
  });
});

// ─── Pronunciation: ONE Listen control, no raw IPA in the flow ───────────────

describe('WordReveal — pronunciation is one clean control', () => {
  it('renders a single Listen button when audio is available', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const buttons = screen.getAllByTestId('listen-button');
    expect(buttons).toHaveLength(1);
    expect(buttons[0]).toHaveAccessibleName(/listen to the pronunciation of abate/i);
  });

  it('does NOT render raw IPA transcriptions in the learning flow', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.queryByText(/əˈbeɪt/)).not.toBeInTheDocument();
    // and no legacy pronunciation-section that dumped every variant
    expect(screen.queryByTestId('pronunciation-section')).not.toBeInTheDocument();
  });

  it('prefers the Polly MP3 as the Listen source when present', () => {
    renderWithProviders(<WordReveal word={WITH_POLLY} />);
    const audio = document.querySelector('[data-testid="pronunciation-audio"]') as HTMLAudioElement | null;
    expect(audio).not.toBeNull();
    expect(audio?.getAttribute('src')).toContain('gregmat-polly');
  });

  it('renders no Listen button when there is no audio at all', () => {
    const noAudio: WordDetail = {
      ...BARE,
      pronunciations: [{ ipa: '/x/', audio_url: null, source_name: 'W', license: 'CC-BY-SA-4.0', license_url: 'https://creativecommons.org/licenses/by-sa/4.0/' }],
    };
    renderWithProviders(<WordReveal word={noAudio} />);
    expect(screen.queryByTestId('listen-button')).not.toBeInTheDocument();
  });
});

// ─── Attribution moved to a single collapsed disclosure ──────────────────────

describe('WordReveal — provenance is collapsed, never inline', () => {
  it('renders no "Imported ·" or inline "Sourced ·" chips in the flow', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.queryByText(/Imported\s*·/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Sourced\s*·/)).not.toBeInTheDocument();
  });

  it('collects all sources into one collapsed "Sources & licenses" disclosure', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const disc = screen.getByTestId('sources-disclosure');
    expect(disc).toBeInTheDocument();
    expect(within(disc).getByText(/Sources & licenses/)).toBeInTheDocument();
    const content = screen.getByTestId('sources-disclosure-content');
    // Attribution still present (license compliance) — just tucked away.
    expect(within(content).getByText(/English Wiktionary/)).toBeInTheDocument();
    expect(within(content).getByText(/Open English WordNet/)).toBeInTheDocument();
  });
});

// ─── Etymology sanitised to readable Latin text ──────────────────────────────

describe('WordReveal — readable etymology', () => {
  it('strips raw Greek script from the etymology', () => {
    renderWithProviders(<WordReveal word={WITH_GREEK_ETYMOLOGY} />);
    const section = screen.getByTestId('etymology-section');
    expect(within(section).queryByText(/αὐστηρός|αὔω/)).not.toBeInTheDocument();
    // The readable English survives.
    expect(within(section).getByText(/From Ancient Greek/)).toBeInTheDocument();
  });
});

// ─── Bare word degrades gracefully ───────────────────────────────────────────

describe('WordReveal — minimal data', () => {
  it('renders just the word + definition with no empty sections or players', () => {
    renderWithProviders(<WordReveal word={BARE} />);
    expect(screen.getByRole('heading', { name: 'abate' })).toBeInTheDocument();
    expect(screen.getByText('to lessen')).toBeInTheDocument();
    expect(screen.queryByTestId('example-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('etymology-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('relations-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('listen-button')).not.toBeInTheDocument();
  });
});
