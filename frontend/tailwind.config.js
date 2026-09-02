/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        bg: {
          primary: '#0f0f17',
          secondary: '#1a1a2e',
          tertiary: '#16213e',
        },
        accent: {
          green: '#00ff88',
          red: '#ff4444',
          amber: '#ffaa00',
          blue: '#4488ff',
          purple: '#aa66ff',
        },
        text: {
          primary: '#e0e0e0',
          secondary: '#888899',
          muted: '#555566',
        },
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', '"Fira Code"', 'monospace'],
        sans: ['"Noto Sans SC"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
