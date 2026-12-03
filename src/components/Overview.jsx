import { useState } from 'react'
import { BookOpen, Newspaper } from 'lucide-react'
import { fmtDate, fmtInt, fmtNum, hasData, latestWave, listenWerte, plaetze, vorwocheOk } from '../lib/data.js'
import Polls from './Polls.jsx'
import { Studie, Warnzeichen } from './ui.jsx'

const fmtKurz = (v) => (v >= 10000 ? `${fmtNum(v / 1000, v >= 100000 ? 0 : 1)}k` : fmtInt(v))

const kurz = (p) => p.name.split(' ').slice(1).join(' ')
// Die drei Listen der Übersicht. Jede ist für sich sortiert, nichts wird zusammengerechnet.
export const LISTEN = [
  { k: 'wikipedia', titel: 'Wikipedia', einheit: 'Seitenaufrufe, Summe 7 Tage', Icon: BookOpen, fmt: fmtInt },
  { k: 'news', titel: 'Medien', einheit: 'Meldungen, Summe 7 Tage', Icon: Newspaper, fmt: fmtInt },
]

function Veraenderung({ now, prev, fmt }) {
  if (now == null || prev == null) return null
  const d = now - prev
  if (Math.round(d) === 0) return <span className="text-muted">±0</span>
  return <span className={d > 0 ? 'text-up' : 'text-down'}>{d > 0 ? '+' : '−'}{fmt(Math.abs(d))}</span>
}

function Liste({ l, ts, active, alle, news, warnungen }) {
  const werte = listenWerte(ts, l.k, active)
  const vorher = vorwocheOk(ts, l.k) ? listenWerte(ts, l.k, active, 7) : {}
  const platz = plaetze(werte)
  const sorted = [...active].sort((a, b) => (werte[b.id] ?? -1) - (werte[a.id] ?? -1) || a.name.localeCompare(b.name, 'de-CH'))
  const max = Math.max(1, ...Object.values(werte).map((v) => v ?? 0))
  const n = (id) => (news?.artikel || []).filter((x) => x.person === id).length
  const link = (p) => (l.k === 'wikipedia' ? (p.wikipedia_url ? { href: p.wikipedia_url, ext: true, title: 'Wikipedia-Artikel öffnen' } : null)
    : { href: `#medien-${p.id}`, title: `${n(p.id)} gezählte Meldungen mit Ausschnitt ansehen` })
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-2 border-b-2 border-head pb-2">
        <h3 className="flex items-center gap-1.5 text-[18px] font-bold text-head"><l.Icon size={17} aria-hidden />{l.titel}</h3>
        <Warnzeichen warnungen={warnungen.filter((w) => w.kanal === l.k)} />
        {l.test && <span className="rounded-full border border-line px-2 text-[11px] font-bold uppercase tracking-[0.05em] text-muted" title="Testbetrieb: Werte sind klein und schwanken stark">Test</span>}
      </div>
      <p className="mt-1 text-[12px] text-muted">{l.einheit}</p>
      <ol className="mt-2">
        {sorted.slice(0, alle ? undefined : 8).map((p) => {
          const v = werte[p.id], a = link(p)
          return (
            <li key={p.id} className="grid grid-cols-[22px_minmax(0,1fr)_auto] items-center gap-x-2 border-b border-line py-2">
              <span className="num text-[14px] font-bold text-muted">{v == null ? '' : `${platz[p.id]}.`}</span>
              <span className="min-w-0">
                <a href={`#p-${p.id}`} className="flex min-w-0 items-center gap-1.5 text-[15px] font-semibold text-ink no-underline hover:underline">
                  <span className="truncate">{p.name}</span>
                  {p.bisher && <span className="shrink-0 rounded-full bg-head px-1.5 text-[10px] font-bold uppercase tracking-[0.05em] text-bg" title="Bisheriges Mitglied des Regierungsrats">bisher</span>}
                </a>
                <span className="mt-1 block h-1.5 rounded-sm bg-zone" aria-hidden>
                  <span className="block h-full rounded-sm" style={{ width: `${((v ?? 0) / max) * 100}%`, background: p.farbe }} />
                </span>
              </span>
              <span className="text-right leading-tight">
                {v == null
                  ? <span className="text-[12px] text-muted" title="keine Daten">nicht messbar</span>
                  : a ? <a href={a.href} target={a.ext ? '_blank' : undefined} rel={a.ext ? 'noopener noreferrer' : undefined} title={a.title}
                      className="num text-[16px] font-extrabold text-head underline decoration-line underline-offset-2 hover:decoration-head">{l.fmt(v)}</a>
                  : <span className="num text-[16px] font-extrabold text-head" title={l.k === 'wikipedia' ? 'kein Wikipedia-Artikel, zählt mit 0' : undefined}>{l.fmt(v)}{l.k === 'wikipedia' && '*'}</span>}
                {v != null && (
                  <span className="num block text-[11px]" title="Veränderung zur Vorwoche"><Veraenderung now={v} prev={vorher[p.id]} fmt={l.fmt} /></span>)}
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

export default function Overview({ c, ts, polls, news, active, byId, umfrageOffen }) {
  const [alle, setAlle] = useState(false)
  const live = hasData(ts)
  const welle = latestWave(polls)
  const metaOk = c.meta.kanal_status.meta_ads?.status === 'ok'
  const listen = LISTEN.filter((l) => ts.rohwerte?.[l.k])
  const summe = (k, off = 0) => {
    const w = Object.values(listenWerte(ts, k, active, off)).filter((v) => v != null)
    return w.length ? w.reduce((a, b) => a + b, 0) : null
  }
  const val = (k, p) => listenWerte(ts, k, [p])[p.id] ?? null

  // Wer liegt wo vorne: pro Liste die Person(en) mit dem höchsten Wert
  const vorne = listen.map((l) => {
    const w = active.map((p) => [p, val(l.k, p)]).filter(([, v]) => v != null)
    const m = Math.max(...w.map(([, v]) => v))
    return [l, w.filter(([, v]) => v === m && m > 0).map(([p]) => kurz(p))]
  }).filter(([, ps]) => ps.length)

  const chf = metaOk ? active.reduce((a, p) => [a[0] + (p.werbung.ausgaben_kumuliert.min ?? 0), a[1] + (p.werbung.ausgaben_kumuliert.max ?? 0)], [0, 0]) : null
  const anzeigen = metaOk ? active.reduce((a, p) => a + (p.werbung.anzeigen_aktiv ?? 0), 0) : null
  const kpis = [
    { l: 'Wikipedia-Aufrufe, 7 Tage', v: live && ts.rohwerte.wikipedia ? fmtInt(summe('wikipedia')) : '–', jetzt: summe('wikipedia'), vor: summe('wikipedia', 7), href: '#zeitverlauf' },
    { l: 'Medienmeldungen, 7 Tage', v: live && ts.rohwerte.news ? fmtInt(summe('news')) : '–', jetzt: summe('news'), vor: vorwocheOk(ts, 'news') ? summe('news', 7) : null, href: '#medien' },
    { l: 'Meta-Werbung, 30 Tage', v: chf ? `${fmtKurz(chf[0])}–${fmtKurz(chf[1])}` : 'ausstehend', einheit: chf ? 'CHF' : '', sub: anzeigen != null ? `${anzeigen} aktive Anzeigen` : '', tone: 'paid', href: '#werbung' },
  ]

  return (
    <>
    <dl className="grid grid-cols-2 gap-x-5 gap-y-6 border-b border-line py-6 sm:grid-cols-3 sm:gap-x-0 sm:py-8">
      {kpis.map((k, i) => (
        <a key={k.l} href={k.href} className={`group block no-underline sm:px-6 ${i === 2 ? 'col-span-2 sm:col-span-1' : ''} ${i ? 'sm:border-l sm:border-line' : 'sm:pl-0'}`}>
          <dt className="text-[13px] text-muted group-hover:text-ink">{k.l}</dt>
          <dd className={`num mt-0.5 flex items-baseline gap-2 font-extrabold leading-none tracking-[-0.02em] ${k.tone === 'paid' ? 'text-paid' : 'text-head'} text-[30px] sm:text-[40px]`}>
            {k.v}{k.einheit && <span className="text-[15px] font-bold tracking-normal">{k.einheit}</span>}
          </dd>
          <dd className="mt-1.5 text-[13px] text-muted">
            {k.sub || (k.jetzt != null && k.vor != null ? <><Veraenderung now={k.jetzt} prev={k.vor} fmt={fmtInt} /> zur Vorwoche</> : k.jetzt != null ? 'Vorwochenvergleich ab Mitte Dezember' : '')}
          </dd>
        </a>
      ))}
    </dl>

    <div className="py-8">
      <h2 className="text-[24px] font-bold leading-tight tracking-[-0.01em] sm:text-[28px]">Wer wo Aufmerksamkeit erhält</h2>
      <p className="mt-1.5 max-w-3xl text-[15px] text-muted">
        Jede Liste ist für sich sortiert, nichts wird zusammengerechnet.
        {vorne.length > 0 && <> Vorne: {vorne.map(([l, ps]) => `${l.titel} ${ps.join(' und ')}`).join(', ')}.</>}
      </p>
      {live ? (
        <div className="mt-6 grid gap-x-10 gap-y-10 md:grid-cols-2">
          {listen.map((l) => <Liste key={l.k} l={l} ts={ts} active={active} alle={alle} news={news} warnungen={c.meta.warnungen} />)}
        </div>
      ) : <p className="mt-5 rounded-md bg-zone px-4 py-3 text-[15px]">Die Listen erscheinen mit dem ersten Datenlauf.</p>}
      {live && active.length > 8 && (
        <p className="mt-4 text-[13px] text-muted">
          <button className="font-semibold text-head underline underline-offset-2" onClick={() => setAlle((v) => !v)}>{alle ? 'Nur die ersten 8' : `Alle ${active.length} anzeigen`}</button>
          {' · '}Zahl unter dem Wert: Veränderung zur Vorwoche · * kein Wikipedia-Artikel
        </p>
      )}
    </div>

    {welle && (
      <section id="umfrage" className="border-t border-line py-6">
        <details open className="group">
          <summary className="flex cursor-pointer list-none items-baseline justify-between gap-3">
            <span className="text-[19px] font-bold text-head">Im Vergleich zur Umfrage <span className="font-semibold"><Studie w={welle} /></span></span>
            <span className="text-[14px] text-muted"><span className="group-open:hidden">anzeigen</span><span className="hidden group-open:inline">ausblenden</span> · publiziert {fmtDate(welle.publiziert)}</span>
          </summary>
          <Polls c={c} ts={ts} polls={polls} active={active} byId={byId} kompakt />
        </details>
      </section>
    )}
    </>
  )
}
