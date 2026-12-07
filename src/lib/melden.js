// «Fehler melden»: öffnet auf GitHub ein vorausgefülltes Issue (Vorlage .github/ISSUE_TEMPLATE/fehlmeldung.yml).
// Kein Backend; wer meldet, braucht ein GitHub-Konto.
export const REPO_URL = 'https://github.com/politanch/zh-wahlradar'

const kurz = (s, n) => (s && s.length > n ? `${s.slice(0, n - 1)}…` : s || '')

export function meldeUrl({ kandidat = '', kanal = '', datum = '', eintrag = '', quelle = '' } = {}) {
  const q = new URLSearchParams({ template: 'fehlmeldung.yml' })
  const teile = [kanal, kandidat, datum].filter(Boolean)
  if (teile.length) q.set('title', `Fehler: ${teile.join(' · ')}`)
  const felder = { kandidat, kanal, datum, eintrag: kurz(eintrag, 200), quelle }
  for (const [k, v] of Object.entries(felder)) if (v) q.set(k, v)
  return `${REPO_URL}/issues/new?${q}`
}
