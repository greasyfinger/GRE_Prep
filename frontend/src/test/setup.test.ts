import { describe, expect, it } from 'vitest';
import { isJsdomCssParseNoise } from './setup';

// The console.error filter must be narrow: it hides only jsdom's CSS-parse
// noise from React Spectrum stylesheets, never a genuine application error.
describe('isJsdomCssParseNoise', () => {
  it('matches jsdom CSS parse failures (string and Error forms)', () => {
    expect(isJsdomCssParseNoise(['Error: Could not parse CSS stylesheet', '...'])).toBe(true);
    expect(isJsdomCssParseNoise([new Error('Could not parse CSS stylesheet')])).toBe(true);
  });

  it('does NOT match genuine errors', () => {
    expect(isJsdomCssParseNoise(['Warning: An update inside a test was not wrapped'])).toBe(false);
    expect(isJsdomCssParseNoise([new Error('Network request failed')])).toBe(false);
    expect(isJsdomCssParseNoise(['Uncaught TypeError: x is not a function'])).toBe(false);
    expect(isJsdomCssParseNoise([{ message: 'Could not parse CSS stylesheet' }])).toBe(false);
    expect(isJsdomCssParseNoise([])).toBe(false);
  });
});
