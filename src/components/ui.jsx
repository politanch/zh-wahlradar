import { ArrowDownRight, ArrowRight, ArrowUpRight, Flag, Info, TriangleAlert } from 'lucide-react'
import { fmtDate, fmtNum } from '../lib/data.js'
import { meldeUrl } from '../lib/melden.js'

export function Section({ title, lead, right, children }) {
  return (
    <section className="py-6 sm:py-8">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-3xl">
          <h2 className="font-display text-2xl font-semibold tracking-tight sm:text-[28px] leading-tight">{title}</h2>
          {lead && <p className="mt-1 text-muted">{lead}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  )
}

export function Panel({ children, className = '', tone = '' }) {
  const t = tone === 'paid' ? 'bg-paid-zone border-paid/30' : tone === 'zone' ? 'bg-zone border-transparent' : 'bg-bg border-line'
  return <div className={`rounded-md border p-4 ${t} ${className}`}>{children}</div>
}

export function Notice({ kind = 'info', children }) {
  const Icon = kind === 'warn' ? TriangleAlert : Info
  const cls = kind === 'warn' ? 'bg-warn text-warn-ink' : kind === 'paid' ? 'bg-paid-zone text-ink' : 'bg-zone text-ink'
  return (
    <div className={`flex gap-3 rounded-md px-4 py-3 text-[15px] ${cls}`}>
      <Icon size={18} className="mt-0.5 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  )
}

// Gebündelte Datenhinweise: ein Warnzeichen, die Einzelheiten erst auf Klick (z. B. Werbekanal)
export function Warnzeichen({ warnungen, label = 'Datenhinweis', align = 'right' }) {
  if (!warnungen?.length) return null
  return (
    <details className="relative inline-block text-[14px]">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-full bg-warn px-2.5 py-1 font-semibold text-warn-ink [&::-webkit-details-marker]:hidden"
        title="Hinweise zur Datenqualität anzeigen">
        <TriangleAlert size={15} aria-hidden />{warnungen.length === 1 ? label : `${warnungen.length} Hinweise`}
      </summary>
      <div className={`fixed inset-x-4 bottom-4 z-50 rounded-md border border-line bg-bg p-3 shadow-lg sm:absolute sm:inset-x-auto sm:bottom-auto sm:z-20 sm:mt-2 sm:w-[22rem] ${align === 'left' ? 'sm:left-0' : 'sm:right-0'}`}>
        <p className="text-[13px] text-muted">Automatische Prüfung beim letzten Datenlauf. Die Werte können unvollständig sein.</p>
        <ul className="mt-2 grid list-disc gap-1 pl-5 text-[14px] text-ink">
          {warnungen.map((w, i) => <li key={i}>{w.text}</li>)}
        </ul>
      </div>
    </details>
  )
}

export function Badge({ children, tone = 'line' }) {
  const t = tone === 'brand' ? 'bg-brand text-brand-ink border-brand' : tone === 'paid' ? 'border-paid text-paid' : 'border-line text-muted'
  return <span className={`inline-flex items-center rounded border px-1.5 py-px text-[12px] font-medium leading-5 ${t}`}>{children}</span>
}

export function RangDelta({ r }) {
  const now = r?.gesamt, prev = r?.vorwoche
  if (!now || !prev) return <span className="text-muted">–</span>
  const d = prev.von - now.von
  const Icon = d === 0 ? ArrowRight : d > 0 ? ArrowUpRight : ArrowDownRight
  const c = d === 0 ? 'text-muted' : d > 0 ? 'text-up' : 'text-down'
  const t = `Vorwoche Rang ${prev.von === prev.bis ? prev.von : `${prev.von}–${prev.bis}`}`
  return (
    <span className={`num inline-flex items-center gap-0.5 text-[14px] ${c}`} title={t}>
      <Icon size={15} aria-hidden />{d === 0 ? '±0' : `${d > 0 ? '+' : '−'}${Math.abs(d)}`}
    </span>
  )
}

export function Delta({ now, prev }) {
  if (now === null || prev === null || now === undefined || prev === undefined) return <span className="text-muted">–</span>
  const d = now - prev
  const Icon = Math.abs(d) < 0.05 ? ArrowRight : d > 0 ? ArrowUpRight : ArrowDownRight
  const c = Math.abs(d) < 0.05 ? 'text-muted' : d > 0 ? 'text-up' : 'text-down'
  return (
    <span className={`num inline-flex items-center gap-0.5 text-[14px] ${c}`} title="Veränderung zur Vorwoche in Prozentpunkten">
      <Icon size={15} aria-hidden />
      {d > 0 ? '+' : d < 0 ? '−' : '±'}{fmtNum(Math.abs(d))}
    </span>
  )
}

export function Sparkline({ values, color, width = 96, height = 28 }) {
  const v = values.map((x) => (x === null || x === undefined ? null : x))
  const nums = v.filter((x) => x !== null)
  if (nums.length < 2) return <svg width={width} height={height} aria-hidden />
  const max = Math.max(...nums), min = Math.min(...nums)
  const sx = (i) => (i / (v.length - 1)) * (width - 4) + 2
  const sy = (x) => height - 3 - ((x - min) / (max - min || 1)) * (height - 6)
  let d = '', pen = false
  v.forEach((x, i) => {
    if (x === null) { pen = false; return }
    d += `${pen ? 'L' : 'M'}${sx(i).toFixed(1)},${sy(x).toFixed(1)}`
    pen = true
  })
  const li = v.length - 1 - [...v].reverse().findIndex((x) => x !== null)
  return (
    <svg width={width} height={height} role="img" aria-label="Verlauf der letzten 30 Tage">
      <path d={d} fill="none" stroke={color} strokeWidth="1.6" />
      <circle cx={sx(li)} cy={sy(v[li])} r="2.4" fill={color} />
    </svg>
  )
}

export function Segmented({ value, onChange, options, label }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap rounded-md border border-line p-0.5">
      {options.map(([v, l]) => (
        <button key={v} role="radio" aria-checked={value === v} onClick={() => onChange(v)}
          className={`min-h-9 rounded px-3 text-[14px] font-medium transition-colors ${value === v ? 'bg-brand text-brand-ink' : 'text-ink hover:bg-zone'}`}>
          {l}
        </button>
      ))}
    </div>
  )
}

export function DataTable({ summary = 'Als Tabelle anzeigen', head, body }) {
  return (
    <details className="mt-3 text-[14px]">
      <summary className="cursor-pointer text-brand">{summary}</summary>
      <div className="scroll mt-2 max-h-96 overflow-y-auto">
        <table>
          <thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
          <tbody>{body.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={j ? 'num' : ''}>{c}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </details>
  )
}

export const tooltipStyle = {
  contentStyle: { background: 'var(--bg)', border: '1px solid var(--line)', borderRadius: 6, fontSize: 13, color: 'var(--ink)' },
  labelStyle: { color: 'var(--muted)', marginBottom: 4 },
}

// Sekunden als «m:ss» bzw. «h:mm:ss»
export const fmtZeit = (s) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = String(Math.floor(s % 60)).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`
}

// Link auf das SRF-Video ab der Zeitstelle (SRF Play: Parameter startTime in Sekunden)
export const videoAb = (url, s) => {
  try {
    const u = new URL(url)
    u.searchParams.set('startTime', String(Math.max(0, s - 5)))
    return u.toString()
  } catch { return url }
}

// Treffer ohne Ausschnitt: zählen weiter, aber der Beleg fehlt (meist Paywall)
const OHNE_BELEG = {
  nicht_im_text: 'Name nicht im frei lesbaren Text',
  nicht_erreichbar: 'Artikel nicht abrufbar, Name nicht geprüft',
}

export function Excerpt({ h }) {
  if (!h.ausschnitt) {
    const hinweis = OHNE_BELEG[h.ausschnitt_status]
    return hinweis ? <p className="mt-1 text-[12px] italic text-muted" title="Google News hat den Namen gefunden; im frei abrufbaren Text steht er nicht.">{hinweis}</p> : null
  }
  const [a, b] = h.ausschnitt_name || [0, 0]
  const t = h.ausschnitt
  const untertitel = h.ausschnitt_quelle === 'untertitel' && h.zeitstelle != null
  return (
    <blockquote className="mt-1.5 border-l-2 border-brand pl-3 text-[14px] leading-relaxed text-ink/80">
      {untertitel && (
        <span className="mb-0.5 block text-[12px] text-muted">
          Untertitel, erwähnt bei{' '}
          <a href={videoAb(h.artikel_url || h.url, h.zeitstelle)} target="_blank" rel="noopener noreferrer" className="num font-semibold text-head underline">{fmtZeit(h.zeitstelle)}</a>
          {' '}(Live-Untertitel, Schreibweise kann abweichen)
        </span>
      )}
      {b > a ? <>{t.slice(0, a)}<mark className="bg-brand/20 px-0.5 font-semibold text-ink">{t.slice(a, b)}</mark>{t.slice(b)}</> : t}
    </blockquote>
  )
}

// «(Sotomo)» mit Link zur Studie, überall wo ein Umfragewert steht
export function Studie({ w, klammer = true }) {
  if (!w) return null
  const url = [w.quelle_bericht_url, w.quelle_url].find((u) => u && !u.startsWith('<'))
  const name = url
    ? <a href={url} target="_blank" rel="noopener noreferrer" className="underline decoration-line underline-offset-2 hover:decoration-current" title={`Studie ${w.institut}, ${w.publiziert}`} onClick={(e) => e.stopPropagation()}>{w.institut}</a>
    : w.institut
  return klammer ? <>({name})</> : name
}

// Ereignisse, die einen Ausschlag im Verlauf erklären, immer mit Quelle und Link
export const ereignisseFuer = (c, kanal, person) =>
  (c.meta.ereignisse || []).filter((e) => (!e.kanal || e.kanal === kanal) && (!person || !e.person || e.person === person))

export function Ereignisse({ liste, byId }) {
  if (!liste.length) return null
  return (
    <div className="mt-3 rounded-md border border-line px-4 py-3">
      <h4 className="text-[14px] font-semibold text-head">Ereignisse im Verlauf</h4>
      <ul className="mt-1.5 grid gap-2 text-[14px]">
        {liste.map((e) => (
          <li key={e.datum + e.text}>
            <span className="num font-semibold">{fmtDate(e.datum)}</span>
            {e.person && byId?.[e.person] && <span className="text-muted"> · {byId[e.person].name}</span>}
            <span>: {e.text}</span>
            {(e.quellen || []).length > 0 && (
              <span className="block text-[13px] text-muted">Quelle: {e.quellen.map((q, i) => (
                <span key={q.url}>{i > 0 && ', '}<a className="underline" href={q.url} target="_blank" rel="noopener noreferrer">{q.titel}</a></span>
              ))}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

// Dezenter Link neben einem Eintrag: öffnet ein vorausgefülltes GitHub-Issue
export function MeldenLink({ label = 'Fehler melden', className = '', ...felder }) {
  return (
    <a href={meldeUrl(felder)} target="_blank" rel="noopener noreferrer"
      title="Öffnet ein vorausgefülltes Formular auf GitHub (öffentlich, GitHub-Konto nötig)"
      className={`inline-flex items-center gap-1 whitespace-nowrap text-[12px] text-muted no-underline hover:text-head hover:underline ${className}`}>
      <Flag size={11} aria-hidden />{label}
    </a>
  )
}
