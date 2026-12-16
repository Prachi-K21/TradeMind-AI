/**
 * Shared formatting helpers for TradeMind AI.
 *
 * Only genuinely identical, null-safe formatters live here.
 * Component-specific formatters (e.g. signed-plus percentages, currency-less
 * TradingView parity prices, compact axis ticks, or null-returning timestamps)
 * remain local to their respective components to preserve exact UI contracts.
 */

/**
 * Format a numeric USD value with commas and 2 decimal places.
 * Returns '—' for null, undefined, or non-numeric values.
 * Negative values render as '-$1,234.56'.
 */
export function fmtUsd(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const n = Number(val);
  const absStr = Math.abs(n).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return n < 0 ? `-$${absStr}` : `$${absStr}`;
}

/**
 * Format a numeric percentage with fixed decimal places (default 2).
 * Returns '—' for null, undefined, or non-numeric values.
 */
export function fmtPct(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  return `${Number(val).toFixed(digits)}%`;
}

/**
 * Format a numeric value with fixed decimal places (default 2).
 * Returns '—' for null, undefined, or non-numeric values.
 */
export function fmtNum(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  return Number(val).toFixed(digits);
}

/**
 * Format an ISO-8601 UTC timestamp string as 'YYYY-MM-DD HH:MM:SS UTC'.
 * Returns '—' when falsy.
 */
export function fmtUtc(ts) {
  if (!ts) return '—';
  return String(ts).replace('T', ' ').replace('Z', ' UTC');
}
