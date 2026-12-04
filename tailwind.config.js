/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        studio: {
          bg: 'rgb(var(--studio-bg) / <alpha-value>)',
          nav: 'rgb(var(--studio-nav) / <alpha-value>)',
          card: 'rgb(var(--studio-card) / <alpha-value>)',
          elevated: 'rgb(var(--studio-elevated) / <alpha-value>)',
          input: 'rgb(var(--studio-input) / <alpha-value>)',
          border: 'rgb(var(--studio-border) / <alpha-value>)',
          borderStrong: 'rgb(var(--studio-border-strong) / <alpha-value>)',
          orange: '#FF6200',
          orangeHover: '#FF7724',
          text: 'rgb(var(--studio-text) / <alpha-value>)',
          muted: 'rgb(var(--studio-muted) / <alpha-value>)',
          subtle: 'rgb(var(--studio-subtle) / <alpha-value>)',
          track: 'rgb(var(--studio-track) / <alpha-value>)',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        studio: 'var(--studio-shadow)',
        orangeGlow: '0 0 0 1px rgba(255, 98, 0, 0.35), 0 8px 30px rgba(255, 98, 0, 0.14)',
      },
    },
  },
  plugins: [],
}
