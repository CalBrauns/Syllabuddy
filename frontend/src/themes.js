// Every color in the app comes from here. To add a theme (a school's colors,
// say), add an entry below and its id to THEMES in backend/main.py.
// `npm run check-themes` makes sure its text is readable.
export const DEFAULT_THEME = 'lavender'

export const THEMES = {
  black: {
    name: 'Black', dark: true,
    page: '#000000', surface: '#000000', raised: '#0a0a0f', hover: '#1b1b22',
    line: '#2a2a33', 'line-strong': '#5b5b68',
    fg: '#ffffff', strong: '#e6e6ea', muted: '#a6a6b2', faint: '#8a8a97',
    primary: '#ffffff', 'on-primary': '#000000',
    good: '#22c55e', warn: '#fde047', danger: '#f87171',
  },
  blue: {
    name: 'White and blue', dark: false,
    page: '#ffffff', surface: '#ffffff', raised: '#ffffff', hover: '#eff2fd',
    line: '#dce0ec', 'line-strong': '#969eb8',
    fg: '#16151a', strong: '#282834', muted: '#525668', faint: '#646879',
    primary: '#2a3fd0', 'on-primary': '#ffffff',
    good: '#15803d', warn: '#854d0e', danger: '#b91c1c',
  },
  green: {
    name: 'Chalkboard green', dark: true,
    page: '#143d30', surface: '#0f3026', raised: '#12372b', hover: '#1f4e3e',
    line: '#2d5e4c', 'line-strong': '#60927f',
    fg: '#ffffff', strong: '#e8f2ec', muted: '#b2cdc1', faint: '#9dbfb0',
    primary: '#ffffff', 'on-primary': '#143d30',
    good: '#6edc96', warn: '#fadc6e', danger: '#ffa8a8',
  },
  lavender: {
    name: 'Lavender', dark: false,
    page: '#cfc8ff', surface: '#ffffff', raised: '#ffffff', hover: '#f0edff',
    line: '#ddd7fa', 'line-strong': '#968ad2',
    fg: '#1b1633', strong: '#2d274b', muted: '#4a4468', faint: '#565072',
    primary: '#4a35b8', 'on-primary': '#ffffff',
    good: '#167848', warn: '#7a480a', danger: '#a81830',
  },
}

const KEY = 'syllabuddy-theme'
const channels = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)).join(' ')

// Remembered on this device so the right colors show before the account loads
export function savedTheme() {
  try {
    const id = localStorage.getItem(KEY)
    return THEMES[id] ? id : DEFAULT_THEME
  } catch {
    return DEFAULT_THEME
  }
}

export function applyTheme(id) {
  const { name, dark, ...colors } = THEMES[id] ?? THEMES[DEFAULT_THEME]
  const root = document.documentElement
  for (const [role, hex] of Object.entries(colors)) root.style.setProperty(`--${role}`, channels(hex))
  root.style.colorScheme = dark ? 'dark' : 'light'
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', colors.page)
  try { localStorage.setItem(KEY, id) } catch { /* private browsing */ }
}
