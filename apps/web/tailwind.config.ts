import type { Config } from 'tailwindcss';

/**
 * Design tokens. Everything visual derives from this file, so a rebrand is a
 * single-file change rather than a search across components.
 */
const config: Config = {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}', './lib/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Deep agricultural green — the brand anchor.
        brand: {
          50: '#f0fdf4',
          100: '#dcfce7',
          200: '#bbf7d0',
          300: '#86efac',
          400: '#4ade80',
          500: '#22c55e',
          600: '#16a34a',
          700: '#15803d',
          800: '#166534',
          900: '#14532d',
          950: '#052e16',
        },
        // Warm earth, used for accents and the "field" context.
        earth: {
          50: '#fdf8f3',
          100: '#f9ecdd',
          200: '#f2d6ba',
          300: '#e8b98d',
          400: '#dc955e',
          500: '#d17b3f',
          600: '#c26234',
          700: '#a14c2d',
          800: '#823f2b',
          900: '#6a3526',
        },
        ink: {
          50: '#f8fafc',
          100: '#f1f5f9',
          200: '#e2e8f0',
          300: '#cbd5e1',
          400: '#94a3b8',
          500: '#64748b',
          600: '#475569',
          700: '#334155',
          800: '#1e293b',
          900: '#0f172a',
        },
        status: {
          draft: '#94a3b8',
          scheduled: '#3b82f6',
          progress: '#f59e0b',
          hold: '#a855f7',
          completed: '#16a34a',
          verified: '#0d9488',
          cancelled: '#ef4444',
        },
      },
      fontFamily: {
        sans: ['var(--font-sans)', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1rem' }],
      },
      borderRadius: {
        card: '0.875rem',
      },
      boxShadow: {
        card: '0 1px 2px rgba(15,23,42,.04), 0 4px 16px -4px rgba(15,23,42,.08)',
        lifted: '0 8px 30px -8px rgba(15,23,42,.18)',
      },
      spacing: {
        // Minimum comfortable touch target for gloved hands in the field.
        touch: '2.75rem',
      },
      maxWidth: {
        prose: '68ch',
      },
      keyframes: {
        'fade-up': {
          from: { opacity: '0', transform: 'translateY(8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
      },
      animation: {
        'fade-up': 'fade-up .35s ease-out both',
        shimmer: 'shimmer 1.6s infinite',
      },
    },
  },
  plugins: [],
};

export default config;
