import { useEffect, useState } from 'react'
import { fmtDate } from '../lib/data.js'
import { Notice, Section } from './ui.jsx'

const BASE = import.meta.env.BASE_URL || './'

// Archiv der freigegebenen Rückblicke (public/rueckblick/index.json). Leer = Tab ausgeblendet.
export function useRueckblicke() {
  const [liste, setListe] = useState([])
  useEffect(() => {
    fetch(`${BASE}rueckblick/index.json`, { cache: 'no-cache' })
      .then((r) => (r.ok ? r.json() : { ausgaben: [] }))
      .then((j) => setListe(j.ausgaben || []))
      .catch(() => setListe([]))
  }, [])
  return liste
}

// Kleiner Markdown-Leser für genau das, was entwurf.py schreibt: Titel, Absätze, Listen, Links, fett.
function inline(text, key) {
  const teile = []
  const re = /\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g
  let last = 0, m, i = 0
  while ((m = re.exec(text))) {
    if (m.index > last) teile.push(text.slice(last, m.index))
    if (m[1]) teile.push(<a key={`${key}-${i++}`} href={m[2]} className="text-brand underline decoration-1 underline-offset-2" {...(m[2].startsWith('http') ? { target: '_blank', rel: 'noopener' } : {})}>{m[1]}</a>)
    else teile.push(<strong key={`${key}-${i++}`} className="text-head">{m[3]}</strong>)
    last = re.lastIndex
  }
  teile.push(text.slice(last))
  return teile
}

function Markdown({ text }) {
  const bloecke = text.replace(/^---\n[\s\S]*?\n---\n/, '').trim().split(/\n{2,}/)
  return bloecke.map((b, i) => {
    if (b.startsWith('# ')) return null // Titel steht im Kopf
    if (b.startsWith('## ')) return <h3 key={i} className="mt-8 text-[21px] font-bold leading-tight text-head">{b.slice(3)}</h3>
    if (b.trim() === '---') return <hr key={i} className="my-8 border-line" />
    if (b.startsWith('- ')) return (
      <ul key={i} className="mt-3 grid list-disc gap-2 pl-5">
        {b.split(/\n(?=- )/).map((li, j) => <li key={j}>{inline(li.slice(2).replace(/\n/g, ' '), `${i}-${j}`)}</li>)}
      </ul>
    )
    return <p key={i} className="mt-3">{inline(b.replace(/\n/g, ' '), i)}</p>
  })
}

export default function Rueckblick({ liste, datum }) {
  const aktuell = liste.find((e) => e.datum === datum) || liste[0]
  const [md, setMd] = useState(null)
  useEffect(() => {
    if (!aktuell) return
    setMd(null)
    fetch(`${BASE}rueckblick/${aktuell.datum}/index.md`, { cache: 'no-cache' })
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setMd)
      .catch((e) => setMd(`Fehler: ${e.message}`))
  }, [aktuell?.datum])

  if (!aktuell) return <Section title="Rückblick"><Notice>Noch kein Rückblick erschienen.</Notice></Section>
  const [von, bis] = aktuell.zeitraum
  return (
    <div className="grid gap-10 py-6 sm:py-8 lg:grid-cols-[minmax(0,1fr)_260px]">
      <article className="max-w-[680px] text-[17px] leading-[1.65] text-ink">
        <p className="text-[13px] font-bold uppercase tracking-[0.1em] text-brand">Rückblick · {fmtDate(von)} bis {fmtDate(bis)}</p>
        <h2 className="mt-2 font-display text-[30px] font-extrabold leading-[1.1] tracking-tight text-head sm:text-[40px]">{aktuell.titel}</h2>
        <p className="mt-3 text-[14px] text-muted">
          Entworfen von einem Sprachmodell aus den Daten des Wahlradars, geprüft und freigegeben von politan.
          Jede Zahl führt zu ihrer Quelle.
        </p>
        <div className="mt-4">{md === null ? <p className="text-muted">Wird geladen …</p> : <Markdown text={md} />}</div>
      </article>
      <aside className="lg:pt-10">
        <h3 className="text-[13px] font-bold uppercase tracking-[0.1em] text-muted">Alle Ausgaben</h3>
        <ul className="mt-2 border-t border-line">
          {liste.map((e) => (
            <li key={e.datum} className="border-b border-line">
              <a href={`#rueckblick-${e.datum}`} aria-current={e.datum === aktuell.datum ? 'page' : undefined}
                className={`block py-2.5 no-underline ${e.datum === aktuell.datum ? 'font-bold text-head' : 'text-ink hover:text-brand'}`}>
                <span className="block text-[15px] leading-snug">{e.titel}</span>
                <span className="text-[13px] text-muted">bis {fmtDate(e.datum)}</span>
              </a>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-[13px] text-muted">
          <a className="underline" href={`${BASE}rueckblick/${aktuell.datum}/fakten.json`}>Fakten dieser Ausgabe (JSON)</a>
        </p>
      </aside>
    </div>
  )
}
