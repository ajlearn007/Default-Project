/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        arc: { cyan: '#22d3ee', teal: '#0ea5a4', glow: '#67e8f9' },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
      keyframes: {
        pulseRing: {
          '0%,100%': { transform: 'scale(0.96)', opacity: '0.45' },
          '50%': { transform: 'scale(1.06)', opacity: '0.9' },
        },
        spinSlow: { to: { transform: 'rotate(360deg)' } },
        flicker: { '0%,100%': { opacity: '1' }, '50%': { opacity: '0.72' } },
      },
      animation: {
        'pulse-ring': 'pulseRing 2.4s ease-in-out infinite',
        'spin-slow': 'spinSlow 14s linear infinite',
        flicker: 'flicker 4s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
