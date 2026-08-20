import '@testing-library/jest-dom/vitest';
import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

// React Spectrum ships modern CSS (nesting, @layer, container queries) that
// jsdom's CSS parser cannot handle. jsdom reports each failed <style> block by
// forwarding an "Error: Could not parse CSS stylesheet" line to console.error,
// which floods test output (hundreds of lines) and hides genuine errors. These
// come from jsdom, not our code, and the stylesheet content is irrelevant to
// component behavior — so we drop *only* that exact signature and pass every
// other console.error through unchanged.
const CSS_PARSE_NOISE = 'Could not parse CSS stylesheet';

/**
 * True only for jsdom's CSS-parse failure line. Exported so its narrowness is
 * unit-tested: it must never match a genuine application error.
 */
export function isJsdomCssParseNoise(args: unknown[]): boolean {
  const first = args[0];
  const message = first instanceof Error ? first.message : String(first);
  return message.includes(CSS_PARSE_NOISE);
}

const originalConsoleError = console.error.bind(console);
console.error = (...args: unknown[]): void => {
  if (isJsdomCssParseNoise(args)) {
    return;
  }
  originalConsoleError(...args);
};

// jsdom lacks matchMedia, which React Spectrum queries on mount.
if (!window.matchMedia) {
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList;
}

afterEach(() => {
  cleanup();
});
