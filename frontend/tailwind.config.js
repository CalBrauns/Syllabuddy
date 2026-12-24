const role = name => `rgb(var(--${name}) / <alpha-value>)`

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    // Only theme roles, so nothing can use a color that ignores the theme
    colors: {
      transparent: 'transparent',
      ...Object.fromEntries([
        'page', 'surface', 'raised', 'hover', 'line', 'line-strong', 'fg', 'strong',
        'muted', 'faint', 'primary', 'on-primary', 'good', 'warn', 'danger',
      ].map(name => [name, role(name)])),
      overlay: 'rgb(0 0 0 / 0.65)',
    },
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui'],
      },
    },
  },
  plugins: [],
}
