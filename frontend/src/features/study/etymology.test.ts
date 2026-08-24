import { describe, expect, it } from 'vitest';
import { sanitizeEtymology, isLatin } from './etymology';

describe('isLatin', () => {
  it('returns true for plain ASCII', () => {
    expect(isLatin('hello world')).toBe(true);
  });

  it('returns true for Latin diacritics', () => {
    expect(isLatin('café résumé naïve')).toBe(true);
  });

  it('returns false when Greek characters are present', () => {
    expect(isLatin('αὐστηρός')).toBe(false);
  });

  it('returns false when Cyrillic characters are present', () => {
    expect(isLatin('привет')).toBe(false);
  });
});

describe('sanitizeEtymology', () => {
  it('leaves normal English text unchanged', () => {
    const text = 'From Latin battuere "to beat".';
    expect(sanitizeEtymology(text)).toBe(text);
  });

  it('strips Greek characters, leaving readable English', () => {
    const text = 'From Ancient Greek αὐστηρός (austēros, "bitter, harsh"), related to αὔω (auō, "to dry").';
    const result = sanitizeEtymology(text);
    // No Greek characters remain
    expect(result).not.toMatch(/[\u0370-\u03FF]/);
    // Readable English context preserved
    expect(result).toContain('From Ancient Greek');
    expect(result).toContain('bitter, harsh');
  });

  it('cleans up empty parentheses after stripping non-Latin script', () => {
    // Simulate: "From Greek () meaning something"
    const text = 'From Greek () meaning something';
    const result = sanitizeEtymology(text);
    expect(result).not.toContain('()');
    expect(result).toContain('From Greek');
    expect(result).toContain('meaning something');
  });

  it('removes Cyrillic characters', () => {
    const text = 'From Old Russian привет (privet, "hello")';
    const result = sanitizeEtymology(text);
    expect(result).not.toMatch(/[\u0400-\u04FF]/);
    expect(result).toContain('From Old Russian');
  });

  it('handles empty string', () => {
    expect(sanitizeEtymology('')).toBe('');
  });

  it('preserves Latin diacritics', () => {
    const text = 'From French résumé or café.';
    expect(sanitizeEtymology(text)).toBe('From French résumé or café.');
  });

  it('collapses multiple spaces after stripping', () => {
    // If a word is stripped and leaves double-space
    const text = 'From  Latin  battuere.';
    expect(sanitizeEtymology(text)).toBe('From Latin battuere.');
  });

  it('handles a realistic Wiktionary etymology with mixed script', () => {
    // Real-world shape: "From Ancient Greek αὐστηρός (austēros), from αὔω (auō)."
    const text = 'From Ancient Greek αὐστηρός (austēros), from αὔω (auō).';
    const result = sanitizeEtymology(text);
    expect(result).not.toMatch(/[\u0370-\u03FF]/);
    expect(result).toContain('From Ancient Greek');
    expect(result).toContain('austēros');
    expect(result).toContain('auō');
  });
});
