import { ArrowLeft, ExternalLink } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useState } from 'react'
import { FENSTER, GRUND_LABEL, fmtInt, fmtDate, fmtPct, datenStart, hasData, listenReihen, listenWerte, plaetze, rows, vorwocheOk } from '../lib/data.js'
import { Badge, Ereignisse, ereignisseFuer, Notice, Panel, Section, Segmented, tooltipStyle, Excerpt, MeldenLink, Studie, Warnzeichen } from './ui.jsx'
import { LISTEN } from './Overview.jsx'


export default function Detail({ c, ts, polls, byId, id, active }) {
  const [kanal, setKanal] = useState('news')
  const p = byId[id]
  if (!p) return <Section title="Person nicht gefunden"><Notice>Unbekannte ID «{id}». <a className="text-brand" href="#uebersicht">Zur Übersicht</a></Notice></Section>
  const listen = LISTEN.filter((l) => ts.rohwerte?.[l.k])
  const l = listen.find((x) => x.k === kanal) || listen[0]
  const pers = active || c.kandidierende.filter((x) => x.aktiv)
  const ereig = l ? ereignisseFuer(c, l.k, id).filter((e) => e.person === id) : []
  const data = l ? rows(ts, { wert: listenReihen(ts, l.k, pers)[id] || [] }).filter((r) => !datenStart(ts, l.k) || r.datum >= datenStart(ts, l.k)) : []

  return (
    <Section
      title={<span className="flex items-center gap-3"><span className="h-4 w-4 rounded-full" style={{ background: p.farbe }} aria-hidden />{p.name}</span>}
      lead={<span className="flex flex-wrap items-center gap-2">{p.partei}{p.bisher && <Badge>bisher</Badge>}{!p.aktiv && <Badge>nicht mehr aktiv</Badge>}{p.wikipedia_url
        ? <a href={p.wikipedia_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-[14px] underline">Wikipedia<ExternalLink size={13} aria-hidden /></a>
        : <Badge>kein Wikipedia-Artikel</Badge>}{p.begriffe.kontext_pflicht && <Badge>Namensgleichheit: Kontext nötig</Badge>}</span>}
      right={<a href="#uebersicht" className="flex min-h-10 items-center gap-1.5 text-[15px] text-brand"><ArrowLeft size={16} aria-hidden />Übersicht</a>}
    >
      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div>
          <dl className="mb-4 grid gap-3 sm:grid-cols-2">
            {listen.map((x) => {
              const alle = listenWerte(ts, x.k, pers)
              const v = alle[id] ?? null
              const pl = plaetze(alle)
              const vw = vorwocheOk(ts, x.k) ? listenWerte(ts, x.k, pers, 7)[id] : null
              return (
                <div key={x.k} className="rounded-md border border-line px-3 py-2">
                  <dt className="text-[13px] text-muted">{x.titel}{x.test ? ' (Test)' : ''}, {FENSTER[x.k]} Tage</dt>
                  <dd className="num text-[26px] font-extrabold leading-tight text-head">{v == null ? <span className="text-[15px] font-semibold text-muted">nicht messbar</span> : x.fmt(v)}</dd>
                  {v != null && <dd className="text-[13px] text-muted">Platz {pl[id]} von {Object.keys(pl).length}{vw != null && <>, Vorwoche {x.fmt(vw)}</>}</dd>}
                  {x.k === 'news' && <dd className="text-[13px]"><a className="text-link underline" href={`#medien-${id}`}>Gezählte Meldungen und Suchbegriffe</a></dd>}
                  {x.k === 'wikipedia' && p.wikipedia_url && p.wikipedia_bots_7t != null && <dd className="text-[13px] text-muted" title="Wikimedia zählt Crawler, die sich als Bot ausweisen (z. B. Suchmaschinen, KI-Crawler), und erkannte getarnte Bots separat. Welcher Bot, verrät die Statistik nicht. Kein Mass für Anfragen an KI-Modelle.">Zusätzlich {fmtInt(p.wikipedia_bots_7t)} Aufrufe durch Bots und Crawler (nicht gezählt)</dd>}
                </div>
              )
            })}
          </dl>
          {!hasData(ts) ? <Notice>Noch keine Messdaten. Werte und Verlauf erscheinen mit dem ersten Datenlauf.</Notice> : <>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-display text-[17px] font-semibold">Verlauf: {l?.titel}</h3>
            <Segmented label="Kanal" value={l?.k} onChange={setKanal} options={listen.map((x) => [x.k, x.titel])} />
          </div>
          {data.length ? <div className="h-[300px] rounded-md border border-line p-2 pt-4">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -4 }}>
                <CartesianGrid stroke="var(--line)" vertical={false} />
                <XAxis dataKey="datum" tickFormatter={(d) => fmtDate(d, true)} minTickGap={28} stroke="var(--line)" />
                <YAxis tickFormatter={l.fmt} allowDecimals={false} stroke="var(--line)" width={52} />
                <Tooltip {...tooltipStyle} labelFormatter={fmtDate} formatter={(v) => [l.fmt(v), l.titel]} />
                {ereig.filter((e) => data.some((r) => r.datum === e.datum)).map((e) => <ReferenceLine key={e.datum} x={e.datum} stroke="var(--brand)" strokeDasharray="2 3" label={{ value: e.kurz || '', position: 'insideTopLeft', fill: 'var(--brand)', fontSize: 12 }} />)}
                <Line dataKey="wert" stroke={p.farbe} strokeWidth={2.6} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div> : <Notice>Für diesen Kanal gibt es keine Werte, weil der Name zu häufig ist.</Notice>}
          <Ereignisse liste={ereig.filter((e) => data.some((r) => r.datum === e.datum))} />
          <p className="mt-2 text-[14px] text-muted">{l?.einheit}, jeweils für die {FENSTER[l?.k]} Tage bis zum gezeigten Datum.</p></>}

          <h3 className="font-display mt-6 text-[19px] font-semibold">Zuletzt zugeordnete Schlagzeilen</h3>
          <p className="text-[14px] text-muted">Zur Kontrolle der Zuordnung. <a className="underline" href={`#medien-${id}`}>Alle gezählten Meldungen und die genaue Suchabfrage</a></p>
          <ul className="mt-2 divide-y divide-line rounded-md border border-line">
            {p.schlagzeilen.length === 0 && <li className="px-4 py-3 text-muted">{hasData(ts) ? 'Keine Schlagzeilen im Zeitraum.' : 'Noch kein Datenlauf.'}</li>}
            {p.schlagzeilen.map((h, i) => (
              <li key={i} className="px-4 py-2.5">
                <a href={h.artikel_url || h.url} className="inline-flex items-start gap-1 font-medium hover:text-brand" rel="noopener noreferrer" target="_blank">{h.titel}<ExternalLink size={14} className="mt-1 shrink-0" aria-hidden /></a>
                <div className="text-[13px] text-muted">{h.quelle}, {fmtDate(h.bezugstag)}{h.grund && <>, {GRUND_LABEL[h.grund]}</>}
                  {' · '}<MeldenLink kanal="Medienmeldung" kandidat={p.name} datum={fmtDate(h.bezugstag)} eintrag={`${h.titel} (${h.quelle})`} quelle={h.artikel_url || h.url} /></div>
                <Excerpt h={h} />
              </li>
            ))}
          </ul>
        </div>

        <div className="grid content-start gap-4">
          <Panel>
            <h3 className="font-display text-[17px] font-semibold">Umfrage <Studie w={(polls.wellen || [])[0]} /></h3>
            <ul className="mt-2 grid gap-1.5 text-[15px]">
              {(polls.wellen || []).map((w) => (
                <li key={w.id} className="flex justify-between gap-3">
                  <span><Studie w={w} klammer={false} />, {fmtDate(w.publiziert)}</span>
                  <span className="num font-semibold">{w.werte[id] == null ? 'nicht erfasst' : fmtPct(w.werte[id])}</span>
                </li>
              ))}
              {(polls.wellen || [])[0] && <li className="text-[13px] text-muted">Feldzeit {fmtDate(polls.wellen[0].feldzeit_start)} bis {fmtDate(polls.wellen[0].feldzeit_ende)}</li>}
            </ul>
          </Panel>
          <Panel tone="paid">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-display text-[17px] font-semibold">Bezahlte Werbung (Meta)</h3>
              <Warnzeichen warnungen={c.meta.warnungen.filter((w) => w.kanal === 'meta_ads' && w.text.includes(p.name))} />
            </div>
            {p.werbung.status === 'ok'
              ? <p className="mt-1 text-[15px]">Aktive Anzeigen: {p.werbung.anzeigen_aktiv ?? '–'}. Ausgaben letzte 30 Tage im Kanton Zürich: CHF {Math.round(p.werbung.ausgaben_kumuliert.min ?? 0).toLocaleString('de-CH')}–{Math.round(p.werbung.ausgaben_kumuliert.max ?? 0).toLocaleString('de-CH')}. <a className="underline" href="#werbung">Zur Werbung</a></p>
              : <p className="mt-1 text-[15px] font-semibold text-paid">Ausstehend</p>}
            {p.werbung.seiten?.length > 0 && <p className="mt-2 text-[14px]"><a className="underline" target="_blank" rel="noopener noreferrer" href={p.werbung.seiten[0].url}>Alle Anzeigen der eigenen Seite in der Werbebibliothek</a></p>}
            {p.werbung.anzeigen?.length > 0 && (
              <ul className="mt-2 grid gap-1.5 text-[14px]">
                {p.werbung.anzeigen.slice(0, 6).map((a) => (
                  <li key={a.id}><a className="underline" target="_blank" rel="noopener noreferrer" href={a.url}>{a.page_name}, {fmtDate(a.start)}</a>
                    <span className="text-muted"> · CHF {a.ausgaben?.min ?? 0}–{a.ausgaben?.max ?? a.ausgaben?.min ?? 0} · </span>
                    <MeldenLink kanal="Werbeanzeige" kandidat={p.name} datum={fmtDate(a.start)} eintrag={`${a.page_name}${a.text_kurz ? `: ${a.text_kurz}` : ''}`} quelle={a.url} /></li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </Section>
  )
}
