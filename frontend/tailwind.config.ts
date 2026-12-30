import type { Config } from 'tailwindcss'

const config: Config = {
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  darkMode: 'class',
  safelist: [
    // Custom color variants with opacity modifiers
    { pattern: /bg-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)(-\d+)?/ },
    { pattern: /text-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)(-\d+)?/ },
    { pattern: /border-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)(-\d+)?/ },
    { pattern: /ring-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)(-\d+)?/ },
    { pattern: /shadow-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)(-\d+)?/ },
    // Opacity modifiers
    { pattern: /bg-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)\/(\d+)/ },
    { pattern: /text-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)\/(\d+)/ },
    { pattern: /border-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)\/(\d+)/ },
    { pattern: /ring-(paper|paper-2|ink|ink-soft|ink-muted|line|brass|brass-deep|brass-light|brass-pale|sage|sage-deep|warning|warning-border|warning-text|success|success-border|success-text|error|error-border|error-text|info|info-border|info-text)\/(\d+)/ },
    // Scale variants
    'scale-85',
    'scale-90',
    'scale-95',
    // Animation classes
    'animate-fade-in',
    'animate-slide-up',
    'animate-slide-down',
    'animate-slide-in-right',
    'animate-scale-in',
    'animate-pulse-soft',
    'animate-bounce-subtle',
    'animate-shimmer',
  ],
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Trumpet Restorer brand colors
        paper: '#F6F3EC',
        'paper-2': '#FFFDF8',
        ink: '#1B2A24',
        'ink-soft': '#4E5D55',
        line: '#D8D3C5',
        brass: '#9A6418',
        'brass-deep': '#7C4E0F',
        'brass-light': '#D9A441',
        'brass-pale': '#F5E9D3',
        sage: '#E4ECE3',
        warning: '#F6E7CB',
        'warning-border': '#E4C994',
        'warning-text': '#6B4512',
        success: '#D4ECD4',
        'success-border': '#A8D5A8',
        'success-text': '#2E5D2E',
        error: '#FDE8E8',
        'error-border': '#F5C6C6',
        'error-text': '#8B2E2E',
      },
      fontFamily: {
        sans: ['Karla', 'system-ui', 'sans-serif'],
        serif: ['Fraunces', 'Georgia', 'serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      fontSize: {
        'display': ['clamp(2.5rem, 5vw, 4rem)', { lineHeight: '1.1', letterSpacing: '-0.02em' }],
        'h1': ['clamp(2rem, 4vw, 2.85rem)', { lineHeight: '1.05', letterSpacing: '-0.015em' }],
        'h2': ['clamp(1.5rem, 3vw, 2rem)', { lineHeight: '1.2', letterSpacing: '-0.01em' }],
        'h3': ['clamp(1.25rem, 2.5vw, 1.6rem)', { lineHeight: '1.3' }],
        'body-lg': ['1.125rem', { lineHeight: '1.6' }],
        'body': ['1rem', { lineHeight: '1.6' }],
        'body-sm': ['0.875rem', { lineHeight: '1.5' }],
        'caption': ['0.8125rem', { lineHeight: '1.5' }],
      },
      spacing: {
        '18': '4.5rem',
        '22': '5.5rem',
        '30': '7.5rem',
      },
      borderRadius: {
        'xl': '14px',
        '2xl': '18px',
        '3xl': '24px',
      },
      boxShadow: {
        'soft': '0 8px 22px rgba(27, 42, 36, 0.08)',
        'card': '0 2px 8px rgba(27, 42, 36, 0.06), 0 1px 3px rgba(27, 42, 36, 0.04)',
        'elevated': '0 12px 40px rgba(27, 42, 36, 0.12)',
      },
      animation: {
        'fade-in': 'fadeIn 0.3s ease-out',
        'slide-up': 'slideUp 0.4s ease-out',
        'slide-down': 'slideDown 0.3s ease-out',
        'slide-in-right': 'slideInRight 0.3s ease-out',
        'scale-in': 'scaleIn 0.4s cubic-bezier(0.34, 1.56, 0.64, 1)',
        'pulse-soft': 'pulseSoft 2s ease-in-out infinite',
        'bounce-subtle': 'bounceSubtle 2s ease-in-out infinite',
        'shimmer': 'shimmer 1.5s ease-in-out infinite',
        'spin-slow': 'spin 3s linear infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        slideDown: {
          '0%': { opacity: '0', transform: 'translateY(-10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        slideInRight: {
          '0%': { opacity: '0', transform: 'translateX(12px)' },
          '100%': { opacity: '1', transform: 'translateX(0)' },
        },
        scaleIn: {
          '0%': { opacity: '0', transform: 'scale(0.95)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        pulseSoft: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.7' },
        },
        bounceSubtle: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-4px)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '200% 0' },
          '100%': { backgroundPosition: '-200% 0' },
        },
      },
    },
  },
  plugins: [],
}

export default config