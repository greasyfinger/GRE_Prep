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

/** Word with a Greek-containing etymology for sanitisation tests */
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
  etymologies: [],
  pronunciations: [],
  relations: [],
};

const WITH_PRONUNCIATION_URL: WordDetail = {
  ...ENRICHED,
  pronunciation_url: 'https://gregmat-polly.s3.amazonaws.com/abate-pronunciation.mp3',
};

// ─── No inline provenance ────────────────────────────────────────────────────

describe('WordReveal — no inline provenance badges', () => {
  it('does not render any "Imported ·" chip in the learning flow', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.queryByText(/Imported\s*·/)).not.toBeInTheDocument();
  });

  it('does not render any "Imported" badge on examples', () => {
    const word: WordDetail = {
      ...ENRICHED,
      examples: [{ text: 'The storm abated.', source_name: 'Some Source', license: 'CC0-1.0' }],
    };
    renderWithProviders(<WordReveal word={word} />);
    expect(screen.queryByText(/Imported/)).not.toBeInTheDocument();
  });

  it('does not render inline "Sourced ·" attribution under pronunciation', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('pronunciation-section');
    expect(within(section).queryByText(/Sourced\s*·/)).not.toBeInTheDocument();
  });

  it('does not render inline "Sourced ·" attribution under etymology', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('etymology-section');
    expect(within(section).queryByText(/Sourced\s*·/)).not.toBeInTheDocument();
  });

  it('does not render inline "Sourced ·" attribution under relations', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('relations-section');
    expect(within(section).queryByText(/Sourced\s*·/)).not.toBeInTheDocument();
  });
});

// ─── Sources & licenses disclosure ──────────────────────────────────────────

describe('WordReveal — Sources & licenses disclosure', () => {
  it('renders a collapsed disclosure element at the bottom', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const disclosure = screen.getByTestId('sources-disclosure');
    expect(disclosure).toBeInTheDocument();
    // The <details> should be present; content is hidden until opened
    const details = disclosure.querySelector('details');
    expect(details).toBeInTheDocument();
    expect(details).not.toHaveAttribute('open');
  });

  it('disclosure summary text is "Sources & licenses"', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const disclosure = screen.getByTestId('sources-disclosure');
    const summary = disclosure.querySelector('summary');
    expect(summary).toBeInTheDocument();
    expect(summary?.textContent).toContain('Sources');
    expect(summary?.textContent).toContain('licenses');
  });

  it('disclosure content contains Wiktionary source name', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const content = screen.getByTestId('sources-disclosure-content');
    // Pronunciation + etymology both from Wiktionary — deduplicated to one entry
    const wiktEntries = within(content).getAllByText(/English Wiktionary/);
    expect(wiktEntries.length).toBe(1);
  });

  it('disclosure content contains CC-BY-SA-4.0 license link', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const content = screen.getByTestId('sources-disclosure-content');
    // Pronunciation + etymology both from Wiktionary → one deduplicated entry
    const licenseLinks = within(content).getAllByRole('link', { name: /License: CC-BY-SA-4.0/ });
    expect(licenseLinks.length).toBeGreaterThanOrEqual(1);
    expect(licenseLinks[0]).toHaveAttribute('href', 'https://creativecommons.org/licenses/by-sa/4.0/');
  });

  it('disclosure content contains Open English WordNet (deduplicated)', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const content = screen.getByTestId('sources-disclosure-content');
    // OEWN appears twice in relations but should be deduplicated in the disclosure
    const oewnEntries = within(content).getAllByText(/Open English WordNet/);
    expect(oewnEntries.length).toBe(1);
  });

  it('does not render the disclosure when word has no sourced data', () => {
    const noSources: WordDetail = {
      ...BARE,
      definitions: [],
    };
    renderWithProviders(<WordReveal word={noSources} />);
    expect(screen.queryByTestId('sources-disclosure')).not.toBeInTheDocument();
  });
});

// ─── Etymology sanitisation ──────────────────────────────────────────────────

describe('WordReveal — etymology sanitisation', () => {
  it('renders etymology text without Greek characters', () => {
    renderWithProviders(<WordReveal word={WITH_GREEK_ETYMOLOGY} />);
    const section = screen.getByTestId('etymology-section');
    const etymText = section.textContent ?? '';
    // No Greek Unicode block characters (U+0370–U+03FF)
    expect(etymText).not.toMatch(/[\u0370-\u03FF]/);
  });

  it('preserves readable English context in etymology after stripping', () => {
    renderWithProviders(<WordReveal word={WITH_GREEK_ETYMOLOGY} />);
    const section = screen.getByTestId('etymology-section');
    expect(within(section).getByText(/From Ancient Greek/)).toBeInTheDocument();
  });

  it('renders normal Latin etymology unchanged', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('etymology-section');
    expect(within(section).getByText(/From Latin battuere/)).toBeInTheDocument();
  });
});

// ─── Pronunciation (keep audio players) ─────────────────────────────────────

describe('WordReveal — pronunciations with audio', () => {
  it('renders IPA text', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('pronunciation-section');
    expect(within(section).getByText('/əˈbeɪt/')).toBeInTheDocument();
  });

  it('renders audio player for Wiktionary audio_url', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('pronunciation-section');
    const player = within(section).getByTestId('pronunciation-audio-wikt');
    expect(player.tagName.toLowerCase()).toBe('audio');
    expect(player).toHaveAttribute('src', 'https://example.invalid/abate.ogg');
    expect(player).toHaveAttribute('aria-label', 'Pronunciation audio for abate');
    // No link fallback — audio element is the player
    expect(within(section).queryByRole('link', { name: /audio/i })).not.toBeInTheDocument();
  });

  it('renders top-level audio player when pronunciation_url is present', () => {
    renderWithProviders(<WordReveal word={WITH_PRONUNCIATION_URL} />);
    const player = screen.getByTestId('pronunciation-audio');
    expect(player.tagName.toLowerCase()).toBe('audio');
    expect(player).toHaveAttribute(
      'src',
      'https://gregmat-polly.s3.amazonaws.com/abate-pronunciation.mp3',
    );
    expect(player).toHaveAttribute('aria-label', 'Pronunciation audio for abate');
  });

  it('does not render a top-level audio player when pronunciation_url is null', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.queryByTestId('pronunciation-audio')).not.toBeInTheDocument();
  });

  it('renders multiple pronunciation entries with individual audio players', () => {
    const multiPron: WordDetail = {
      ...ENRICHED,
      pronunciations: [
        {
          ipa: '/əˈbeɪt/',
          audio_url: 'https://example.invalid/abate-us.ogg',
          source_name: 'English Wiktionary (Kaikki)',
          license: 'CC-BY-SA-4.0',
          license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
        },
        {
          ipa: '/əˈbeɪt/',
          audio_url: 'https://example.invalid/abate-uk.ogg',
          source_name: 'English Wiktionary (Kaikki)',
          license: 'CC-BY-SA-4.0',
          license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
        },
      ],
    };
    renderWithProviders(<WordReveal word={multiPron} />);
    const players = screen.getAllByTestId('pronunciation-audio-wikt');
    expect(players.length).toBe(2);
  });
});

// ─── Definitions (clean, no chips) ──────────────────────────────────────────

describe('WordReveal — definitions display', () => {
  it('renders part of speech and definition text', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.getByText('verb')).toBeInTheDocument();
    expect(screen.getByText('to lessen')).toBeInTheDocument();
  });

  it('renders synonyms line', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.getByText(/Synonyms: subside/)).toBeInTheDocument();
  });

  it('no inline "Imported ·" chips on definitions', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    expect(screen.queryByText(/Imported\s*·/)).not.toBeInTheDocument();
  });
});

// ─── Empty state ─────────────────────────────────────────────────────────────

describe('WordReveal — empty enrichment sections', () => {
  it('omits enrichment sections entirely when there is no sourced data', () => {
    renderWithProviders(<WordReveal word={BARE} />);
    expect(screen.queryByTestId('etymology-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('relations-section')).not.toBeInTheDocument();
    expect(screen.queryByTestId('pronunciation-section')).not.toBeInTheDocument();
    // Imported definition still shows
    expect(screen.getByText('to lessen')).toBeInTheDocument();
  });
});

// ─── Relations (clean list) ──────────────────────────────────────────────────

describe('WordReveal — lexical relations', () => {
  it('renders relations grouped by kind', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('relations-section');
    expect(within(section).getByText(/Synonyms:/)).toBeInTheDocument();
    expect(within(section).getByText(/Broader terms:/)).toBeInTheDocument();
  });

  it('does not show inline attribution under relation groups', () => {
    renderWithProviders(<WordReveal word={ENRICHED} />);
    const section = screen.getByTestId('relations-section');
    expect(within(section).queryByText(/Sourced\s*·/)).not.toBeInTheDocument();
  });
});
