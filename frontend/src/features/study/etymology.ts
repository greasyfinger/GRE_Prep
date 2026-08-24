/**
 * Pure helper: sanitize etymology text to readable English.
 *
 * Etymology strings often contain raw non-Latin script (Greek αὐστηρός,
 * Cyrillic, etc.) that is unreadable for GRE learners.  This function strips
 * those characters while preserving readable ASCII/Latin text, common
 * punctuation, and standard diacritics (é, ü, ñ …).
 *
 * Rules:
 *  1. Remove every code-point that is NOT in the basic-Latin / extended-Latin
 *     range (U+0000–U+024F) and NOT a common ASCII punctuation mark.
 *  2. Clean up empty parentheses / brackets left behind by the removal.
 *  3. Collapse multiple spaces / leading-trailing whitespace.
 */

/**
 * Returns true if every code-point in `s` already satisfies the Latin guard.
 * Used internally and exported for tests.
 */
export function isLatin(s: string): boolean {
  // Basic Latin (0020-007F), Latin-1 Supplement (0080-00FF),
  // Latin Extended-A (0100-017F), Latin Extended-B (0180-024F),
  // plus whitespace already included in those ranges.
  return /^[\u0020-\u024F\s]*$/.test(s);
}

/**
 * Strip non-Latin characters from an etymology string and clean up debris.
 *
 * @param text - raw etymology string (may contain Greek, Cyrillic, etc.)
 * @returns sanitized, readable English string
 */
export function sanitizeEtymology(text: string): string {
  if (!text) return text;

  // 1. Remove code-points outside the Latin Unicode blocks (U+0020–U+024F).
  //    This covers Basic Latin, Latin-1 Supplement, Latin Extended-A/B.
  //    Everything else (Greek, Cyrillic, CJK, Arabic, Hebrew, …) is stripped.
  let result = text.replace(/[^\u0020-\u024F]/g, '');

  // 2. Clean up empty parentheses / brackets left after stripping.
  //    Repeat until stable (handles nested empty groups like "(())").
  let prev = '';
  while (prev !== result) {
    prev = result;
    // Remove pairs whose interior is blank or only whitespace/punctuation
    result = result.replace(/\(\s*\)/g, '');
    result = result.replace(/\[\s*\]/g, '');
    result = result.replace(/"\s*"/g, '');
  }

  // 3. Remove stray leading/trailing commas or semicolons inside parens
  //    e.g. "(, harsh)" -> "(harsh)"
  result = result.replace(/\(\s*[,;]\s*/g, '(');
  result = result.replace(/\s*[,;]\s*\)/g, ')');

  // 4. Collapse multiple consecutive spaces into one; trim.
  result = result.replace(/[ \t]{2,}/g, ' ').trim();

  return result;
}
