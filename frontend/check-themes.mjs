// Fails if any theme is hard to read (WCAG AA: 4.5 to 1 for text, 3 to 1 for progress bars)
import { THEMES } from './src/themes.js'

const light = hex => {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a, b) => {
  const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

let bad = 0
for (const [id, t] of Object.entries(THEMES)) {
  const pairs = [['on-primary', 'primary']]
  for (const text of ['fg', 'strong', 'muted', 'faint', 'warn', 'danger'])
    for (const back of ['page', 'surface', 'raised', 'hover']) pairs.push([text, back])
  pairs.push(['good', 'surface', 3])
  for (const [text, back, need = 4.5] of pairs) {
    const r = ratio(t[text], t[back])
    if (r < need) { bad++; console.log(`${id}: ${text} on ${back} is ${r.toFixed(2)}`) }
  }
}
console.log(bad ? `${bad} hard to read` : 'All themes are readable')
process.exit(bad ? 1 : 0)
