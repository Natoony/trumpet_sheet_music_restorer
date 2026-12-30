import type { Config } from 'tailwindcss'

// The values come from DESIGN.md.
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#F6F3EC',
        sheet: '#FFFDF8',
        ink: { DEFAULT: '#1B2A24', soft: '#4E5D55' },
        line: '#D8D3C5',
        brass: { DEFAULT: '#9A6418', deep: '#7C4E0F', pale: '#F5E9D3' },
        caution: { DEFAULT: '#F6E7CB', ink: '#6B4512' },
        danger: { DEFAULT: '#FDE8E8', ink: '#8B2E2E' },
      },
      fontFamily: {
        serif: ['"Fraunces Variable"', 'Georgia', 'serif'],
        sans: ['"Karla Variable"', 'system-ui', 'sans-serif'],
      },
      borderRadius: { DEFAULT: '10px', sm: '6px' },
      boxShadow: { sheet: '0 1px 2px rgb(27 42 36 / .08), 0 8px 24px rgb(27 42 36 / .08)' },
    },
  },
} satisfies Config
