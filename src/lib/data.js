// Laden und Aufbereiten der JSON-Dateien aus public/data (Spec 9).
const BASE = import.meta.env.BASE_URL || './'
const SCHEMA = 1

async function getJson(name) {
  const r = await fetch(`${BASE}data/${name}`, { cache: 'no-cache' })
  if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`)
  const j = await r.json()
  if (j.schema_version !== SCHEMA) throw new Error(`${name}: Schema-Version ${j.schema_version} statt ${SCHEMA}`)
  return j
}

export async function loadAll() {
  const [candidates, timeseries, polls, news] = await Promise.all([
    getJson('candidates.json'),
    getJson('timeseries.json'),
    getJson('polls.json').catch(() => ({ schema_version: 1, wellen: [] })),
    getJson('news.json').catch(() => ({ schema_version: 1, abfragen: {}, rss_feeds: [], artikel: [] })),
  ])
  return { candidates, timeseries, polls, news }
}

export const CHANNEL_LABEL = { wikipedia: 'Wikipedia', news: 'News', meta_ads: 'Meta-Werbung' }
export const STATUS_LABEL = { ok: 'in Betrieb', partial: 'teilweise', failed: 'ausgefallen', disabled: 'deaktiviert', noch_kein_lauf: 'noch kein Lauf' }

// Schweizer Format laut Spec 11: 12,3 % und 27.11.2026
export function fmtNum(v, d = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  return v.toFixed(d).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, '’')
}
export const fmtPct = (v, d = 1) => (v === null || v === undefined ? '–' : `${fmtNum(v, d)} %`)
export function fmtInt(v) {
  if (v === null || v === undefined) return '–'
  return Math.round(v).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '’')
}
export function fmtDate(iso, short = false) {
  if (!iso) return '–'
  const [y, m, d] = iso.slice(0, 10).split('-')
  return short ? `${+d}.${+m}.` : `${d}.${m}.${y}`
}
export function fmtDateTime(iso) {
  if (!iso) return '–'
  const dt = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  return `${p(dt.getDate())}.${p(dt.getMonth() + 1)}.${dt.getFullYear()}, ${p(dt.getHours())}:${p(dt.getMinutes())}`
}
export function daysBetween(aIso, bDate = new Date()) {
  const a = new Date(aIso + 'T00:00:00')
  const b = new Date(bDate.getFullYear(), bDate.getMonth(), bDate.getDate())
  return Math.round((b - a) / 86400000)
}

// Zeilen für Recharts: [{datum, <id>: wert, ...}]
export function rows(ts, series, from = 0) {
  return ts.daten.slice(from).map((d, i) => {
    const r = { datum: d }
    for (const [id, arr] of Object.entries(series)) r[id] = arr[i + from]
    return r
  })
}

export function mean(arr) {
  const v = arr.filter((x) => x !== null && x !== undefined)
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null
}

export function lastN(arr, n) {
  return arr.slice(Math.max(0, arr.length - n))
}

export const hasData = (ts) => ts.daten.length > 0 && Object.values(ts.rohwerte || {}).some((k) => Object.values(k).some((a) => a.some((v) => v !== null)))
export const latestWave = (polls) => [...(polls.wellen || [])].sort((a, b) => b.publiziert.localeCompare(a.publiziert))[0]

export const GRUND_LABEL = {
  name_im_titel: 'Name im Titel',
  name_im_anriss: 'Name im Anriss',
  phrasensuche: 'Name im Artikeltext (Google-Phrasensuche)',
  name_im_artikel: 'Name im Artikeltext (beim Abruf gefunden)',
  ziel_des_anrisses: 'Beitrag, auf den ein Anriss in den Treffern verweist',
  kontext_im_artikel: 'Name mit Kontextbegriff im Artikeltext (Namensvetter möglich)',
}

// Kanalwert einer Person über 7 Tage: Summe der Tageswerte.
// Wie in der Pipeline: fehlen mehr als 3 von 7 Tagen, bleibt der Wert leer. offset 7 = Vorwoche.
export function kanalWert(ts, k, id, offset = 0, n = 7) {
  const arr = ts.rohwerte?.[k]?.[id]
  if (!arr) return null
  const end = arr.length - offset
  if (end <= 0) return null
  const win = arr.slice(Math.max(0, end - n), end).filter((v) => v !== null && v !== undefined)
  if (win.length < n - 3) return null
  return win.reduce((a, b) => a + b, 0)
}
export function kanalReihe(ts, k, id, n = 7) {
  const arr = ts.rohwerte?.[k]?.[id]
  if (!arr) return null
  return arr.map((_, i) => kanalWert({ rohwerte: { [k]: { [id]: arr.slice(0, i + 1) } } }, k, id, 0, n))
}
// Platz in einer Liste: gleiche Werte teilen den Platz (1, 1, 3 …)
export function plaetze(werte) {
  const v = Object.entries(werte).filter(([, x]) => x !== null && x !== undefined)
  return Object.fromEntries(v.map(([id, x]) => [id, 1 + v.filter(([, y]) => y > x).length]))
}

// Werte einer Liste für alle Personen, je 7 Tage
export const FENSTER = { wikipedia: 7, news: 7 }
export function listenWerte(ts, k, persons, offset = 0) {
  return Object.fromEntries(persons.map((p) => [p.id, kanalWert(ts, k, p.id, offset, FENSTER[k] || 7)]))
}
export function listenReihen(ts, k, persons) {
  return Object.fromEntries(persons.map((p) => [p.id, kanalReihe(ts, k, p.id, FENSTER[k] || 7) || ts.daten.map(() => null)]))
}

// Ab wann ein Kanal lückenlos erfasst ist. Vorher sind die Werte unvollständig (Medien: Google liefert
// rückwirkend nur eine Auswahl). Vorwochenvergleiche erscheinen erst, wenn beide Wochen danach liegen.
export const VOLL_AB = { news: '2026-11-28' }
export function vorwocheOk(ts, k) {
  if (!VOLL_AB[k] || !ts.daten?.length) return true
  const ende = new Date(ts.daten[ts.daten.length - 1] + 'T00:00:00Z')
  ende.setUTCDate(ende.getUTCDate() - 13)
  return ende.toISOString().slice(0, 10) >= VOLL_AB[k]
}
// Erster Tag, an dem für einen Kanal überhaupt Werte vorliegen
export function datenStart(ts, k) {
  const r = ts.rohwerte?.[k]
  if (!r) return null
  const i = ts.daten.findIndex((_, j) => Object.values(r).some((a) => a[j] != null))
  return i < 0 ? null : ts.daten[i]
}

// Link auf die Umfragestudie: Bericht (PDF), sonst Medienmitteilung
export const studieUrl = (w) => [w?.quelle_bericht_url, w?.quelle_url].find((u) => u && !u.startsWith('<')) || null
