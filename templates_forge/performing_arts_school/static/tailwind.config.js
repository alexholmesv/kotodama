/** @type {import('tailwindcss').Config} */
// Canonical Improvazilla (performing_arts_school) Tailwind config.
// Generated 2026-11-03 (Phase 14.4) from static/css/tokens.css, following the
// same pattern as instances/bigyes/tailwind.config.js (one canonical config,
// never hand-drifted inline blocks per template -- that was the exact bug
// Phase 15 of MASTER_PLAN.md fixed for BigYes; don't reintroduce it here).
// Regenerate by re-running the token scan in tokens.css if new --im-* colors
// are added -- do not hand-edit the colors block below.
module.exports = {
  content: [
    './templates/**/*.html',
    './templates/partials/**/*.html',
  ],
  theme: {
    extend: {
      fontFamily: {
        display: ["'Anton'", "'Archivo Black'", 'Impact', 'sans-serif'],
        sans:    ["'Mulish'", 'system-ui', 'sans-serif'],
        mono:    ["'JetBrains Mono'", 'ui-monospace', 'monospace'],
      },
      colors: {
        'im-surface-100': 'var(--im-surface-100)',
        'im-surface-200': 'var(--im-surface-200)',
        'im-surface-300': 'var(--im-surface-300)',
        'im-surface-edge': 'var(--im-surface-edge)',
        'im-ink-900': 'var(--im-ink-900)',
        'im-ink-700': 'var(--im-ink-700)',
        'im-ink-500': 'var(--im-ink-500)',
        'im-ink-300': 'var(--im-ink-300)',
        'im-line': 'var(--im-line)',
        'im-line-strong': 'var(--im-line-strong)',
        'im-red-700': 'var(--im-red-700)',
        'im-red-600': 'var(--im-red-600)',
        'im-red-400': 'var(--im-red-400)',
        'im-gold-700': 'var(--im-gold-700)',
        'im-gold-500': 'var(--im-gold-500)',
        'im-gold-300': 'var(--im-gold-300)',
        'im-teal-600': 'var(--im-teal-600)',
        'im-slate-600': 'var(--im-slate-600)',
        'im-on-gold': 'var(--im-on-gold)',
        'im-on-red': 'var(--im-on-red)',
      },
      borderRadius: {
        'im-none': 'var(--im-r-none)',
        'im-sm': 'var(--im-r-sm)',
        'im-md': 'var(--im-r-md)',
        'im-pill': 'var(--im-r-pill)',
      },
      boxShadow: {
        'im-sm': 'var(--im-shadow-sm)',
        'im-md': 'var(--im-shadow-md)',
        'im-lg': 'var(--im-shadow-lg)',
        'im-glow-gold': 'var(--im-shadow-glow-gold)',
      },
      spacing: {
        'im-1': 'var(--im-sp-1)',
        'im-2': 'var(--im-sp-2)',
        'im-3': 'var(--im-sp-3)',
        'im-4': 'var(--im-sp-4)',
        'im-5': 'var(--im-sp-5)',
        'im-6': 'var(--im-sp-6)',
        'im-7': 'var(--im-sp-7)',
        'im-8': 'var(--im-sp-8)',
      },
    },
  },
  plugins: [require('@tailwindcss/forms')],
};
