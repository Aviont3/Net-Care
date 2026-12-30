/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Nunito', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      colors: {
        // Legacy scales stay so unmigrated screens keep their current look.
        primary: {
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
        },
        secondary: {
          50: '#fdf4ff',
          100: '#fae8ff',
          200: '#f5d0fe',
          300: '#f0abfc',
          400: '#e879f9',
          500: '#d946ef',
          600: '#c026d3',
          700: '#a21caf',
          800: '#86198f',
          900: '#701a75',
        },
        canvas: '#FFF9F0',
        surface: '#FFFFFF',
        ink: '#2E2A33',
        muted: '#5F5968',
        faint: '#6C6478',
        line: {
          DEFAULT: '#F0E6D8',
          soft: '#F7F0E6',
        },
        peach: {
          DEFAULT: '#FF8A4C',
          ink: '#3A1A06',
          deep: '#B8500F',
          active: '#8A3B0E',
          wash: '#FFE3CC',
        },
        sun: {
          DEFAULT: '#FFE8B8',
          ink: '#5A4632',
        },
        action: {
          DEFAULT: '#2F5F8F',
          hover: '#254C73',
        },
        sky: '#3E7CB1',
        success: {
          DEFAULT: '#1F6B40',
          wash: '#DDF1E3',
        },
        warn: {
          DEFAULT: '#D9A441',
          wash: '#FFFBF2',
          ink: '#6E4706',
        },
        danger: {
          DEFAULT: '#9A2F22',
          wash: '#FBE1DC',
        },
        info: {
          wash: '#E3F0FB',
        },
      },
      borderRadius: {
        control: '14px',
        card: '22px',
        banner: '26px',
      },
      boxShadow: {
        sticker: '0 4px 0 #F0E6D8',
      },
      width: {
        sidebar: '264px',
      },
      spacing: {
        sidebar: '264px',
      },
    },
  },
  plugins: [],
}
