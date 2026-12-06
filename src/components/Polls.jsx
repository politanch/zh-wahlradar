import { useState } from 'react'
import { fmtDate, fmtInt, fmtNum, fmtPct, listenWerte, plaetze } from '../lib/data.js'
import { Notice, Panel, Section, Studie } from './ui.jsx'

// Sortierbare Spalten der Vergleichstabelle. Erster Klick: absteigend (Name: A–Z), zweiter Klick: umgekehrt.
const SPALTEN = { name: 'Name', umfrage: 'Umfrage', medien: 'Medien', wiki: 'Wikipedia' }

function SortTh({ id, sort, setSort, title, label, extra, align = 'right' }) {
  const aktiv = sort.key === id
  const pfeil = aktiv ? (sort.dir === 'desc' ? '▼' : '▲') : '↕'
  const klick = () => setSort((s) => s.key === id ? { key: id, dir: s.dir === 'desc' ? 'asc' : 'desc' } : { key: id, dir: id === 'name' ? 'asc' : 'desc' })
  return (
    <th style={{ textAlign: align }} title={title} aria-sort={aktiv ? (sort.dir === 'desc' ? 'descending' : 'ascending') : 'none'}>
      <button type="button" onClick={klick} className={`cursor-pointer whitespace-nowrap font-semibold hover:text-head ${aktiv ? 'text-head' : ''}`} title={`Nach ${SPALTEN[id]} sortieren`}>
        {label} <span aria-hidden className={aktiv ? '' : 'opacity-50'}>{pfeil}</span>
      </button>
      {extra && <> {extra}</>}
    </th>
  )
}

// Ausserhalb von Polls, damit ein Sortierklick die Tabelle nicht neu aufbaut (Fokus bleibt auf dem Knopf)
function Rahmen({ kompakt, hinweis, wellen, wid, setWid, children }) {
  if (kompakt) return <div className="mt-4">{children}</div>
  return (
    <Section title="Aufmerksamkeit und Umfrage" lead={hinweis}
      right={wellen.length > 1 && (
        <select className="min-h-10 rounded-md border border-line bg-bg px-3 text-[16px]" value={wid} onChange={(e) => setWid(e.target.value)} aria-label="Umfragewelle">
          {wellen.map((x) => <option key={x.id} value={x.id}>{x.institut}, {fmtDate(x.publiziert)}</option>)}
        </select>
      )}>{children}</Section>
  )
}

export default function Polls({ c, ts, polls, active, kompakt }) {
  const wellen = [...(polls.wellen || [])].sort((a, b) => b.publiziert.localeCompare(a.publiziert))
  const [wid, setWid] = useState(wellen[0]?.id)
  const [sort, setSort] = useState({ key: 'umfrage', dir: 'desc' })
  const w = wellen.find((x) => x.id === wid)
  const am = c.wahl.absolutes_mehr
  const amLabel = am.status === 'schaetzung' ? `Absolutes Mehr (Schätzung, Stand ${fmtDate(am.stand)})` : 'Absolutes Mehr (amtlich)'
  const hinweis = 'Gegenüberstellung, keine Korrelation. Aufmerksamkeit ist kein Mass für Zustimmung.'

  if (!w) return <Section title="Aufmerksamkeit und Umfrage"><Notice>Noch keine Umfragewelle in polls.json erfasst.</Notice></Section>

  // Tabelle: Umfrage neben Medien und Wikipedia, je mit Platz. Gegenüberstellung, keine Korrelation.
  const mit = active.filter((p) => w.werte[p.id] != null)
  const umf = Object.fromEntries(mit.map((p) => [p.id, w.werte[p.id]]))
  const med = listenWerte(ts, 'news', mit), wiki = listenWerte(ts, 'wikipedia', mit)
  const pu = plaetze(umf), pm = plaetze(med), pw = plaetze(wiki)
  const spalte = { umfrage: umf, medien: med, wiki }[sort.key]
  const richtung = sort.dir === 'desc' ? -1 : 1
  const zeilen = [...mit].sort((a, b) => {
    if (sort.key === 'name') return richtung * a.name.localeCompare(b.name, 'de-CH')
    const x = spalte[a.id], y = spalte[b.id]
    if (x == null || y == null) return (x == null) - (y == null) || umf[b.id] - umf[a.id] // fehlende Werte immer unten
    return richtung * (x - y) || umf[b.id] - umf[a.id]
  })
  const mitLinie = sort.key === 'umfrage' && sort.dir === 'desc'
  const hatMess = Object.values(med).some((v) => v != null) || Object.values(wiki).some((v) => v != null)

  const quellen = w.quelle_url && !w.quelle_url.startsWith('<') && (
    <><a className="underline" href={w.quelle_url}>Medienmitteilung</a>{w.quelle_bericht_url && <>, <a className="underline" href={w.quelle_bericht_url}>Kurzbericht (PDF)</a></>}</>
  )
  return (
    <Rahmen kompakt={kompakt} hinweis={hinweis} wellen={wellen} wid={wid} setWid={setWid}>
      {kompakt ? (
        <p className="mb-3 text-[13px] text-muted">
          {w.institut}{w.auftraggeber && !w.auftraggeber.startsWith('<') ? ` im Auftrag ${w.auftraggeber.replace(/^Zürcher/, 'der Zürcher')}` : ''}, Feldzeit {fmtDate(w.feldzeit_start)} bis {fmtDate(w.feldzeit_ende)}, n = {fmtInt(w.n)}, ±{fmtNum(w.fehlerbereich_prozentpunkte)} Pp. Wahlabsicht, bis zu 7 Namen möglich. {hinweis}{quellen && <> Quellen: {quellen}.</>}
        </p>
      ) : (
      <Panel tone="zone" className="mb-4">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-[15px] sm:grid-cols-4">
          <div><dt className="text-[13px] text-muted">Institut</dt><dd className="font-semibold">{w.institut}</dd></div>
          <div><dt className="text-[13px] text-muted">Publiziert</dt><dd className="font-semibold">{fmtDate(w.publiziert)}</dd></div>
          <div><dt className="text-[13px] text-muted">Feldzeit</dt><dd className="font-semibold">{w.feldzeit_start ? `${fmtDate(w.feldzeit_start)} bis ${fmtDate(w.feldzeit_ende)}` : 'noch offen'}</dd></div>
          <div><dt className="text-[13px] text-muted">Stichprobe</dt><dd className="font-semibold">{w.n ? `n = ${w.n}` : 'noch offen'}{w.fehlerbereich_prozentpunkte ? `, ±${fmtNum(w.fehlerbereich_prozentpunkte)} Pp.` : ''}</dd></div>
        </dl>
        <div className="mt-3 grid gap-1 text-[14px]">
          {w.auftraggeber && !w.auftraggeber.startsWith('<') && <p><span className="text-muted">Auftrag:</span> {w.auftraggeber}</p>}
          {w.wertart && !w.wertart.startsWith('<') && <p><span className="text-muted">Wert:</span> {w.wertart}</p>}
          {w.quelle_url && !w.quelle_url.startsWith('<') && (
            <p><span className="text-muted">Quellen:</span> <a className="text-brand underline" href={w.quelle_url}>Medienmitteilung</a>
              {w.quelle_bericht_url && <>, <a className="text-brand underline" href={w.quelle_bericht_url}>Kurzbericht (PDF)</a></>}</p>
          )}
        </div>
      </Panel>
      )}

      {mit.length === 0 ? (
        <Notice>Die Werte dieser Welle sind in <code>public/data/polls.json</code> noch nicht erfasst.</Notice>
      ) : !hatMess ? (
        <PollBars w={w} active={active} am={am} amLabel={amLabel} />
      ) : (
        <div className="scroll rounded-md border border-line">
          <table className="min-w-[640px]">
            <thead>
              <tr>
                <SortTh id="name" sort={sort} setSort={setSort} align="left" label="Person" />
                <SortTh id="umfrage" sort={sort} setSort={setSort} label="Umfrage" extra={<Studie w={w} />} /><th style={{ textAlign: 'right' }}>Platz</th>
                <SortTh id="medien" sort={sort} setSort={setSort} title="Zugeordnete Medienmeldungen, letzte 7 Tage" label="Medien 7 T." /><th style={{ textAlign: 'right' }}>Platz</th>
                <SortTh id="wiki" sort={sort} setSort={setSort} title="Wikipedia-Seitenaufrufe, letzte 7 Tage" label="Wikipedia 7 T." /><th style={{ textAlign: 'right' }}>Platz</th>
              </tr>
            </thead>
            <tbody>
              {zeilen.map((p, i) => {
                const grenze = mitLinie && i > 0 && umf[zeilen[i - 1].id] >= am.wert_prozent && umf[p.id] < am.wert_prozent
                return (
                  <tr key={p.id} className={grenze ? 'border-t-2 border-dashed border-ink' : ''}>
                    <td><a href={`#p-${p.id}`} className="flex items-center gap-2 whitespace-nowrap font-semibold"><span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: p.farbe }} aria-hidden />{p.name}</a></td>
                    <td className="num text-right font-semibold">{fmtPct(umf[p.id], 0)}</td><td className="num text-right text-muted">{pu[p.id]}.</td>
                    <td className="num text-right">{med[p.id] == null ? '–' : <a className="text-link underline underline-offset-2" href={`#medien-${p.id}`}>{fmtInt(med[p.id])}</a>}</td><td className="num text-right text-muted">{pm[p.id] ? `${pm[p.id]}.` : '–'}</td>
                    <td className="num text-right">{wiki[p.id] == null ? '–' : p.wikipedia_url ? <a className="text-link underline underline-offset-2" href={p.wikipedia_url} target="_blank" rel="noopener noreferrer">{fmtInt(wiki[p.id])}</a> : <>{fmtInt(wiki[p.id])}*</>}</td><td className="num text-right text-muted">{pw[p.id] ? `${pw[p.id]}.` : '–'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p className="px-3 py-2 text-[13px] text-muted">{sort.key === 'umfrage' ? <>Sortiert nach Umfrage (<Studie w={w} klammer={false} />)</> : <>Sortiert nach {SPALTEN[sort.key]}</>}{sort.dir === 'asc' && sort.key !== 'name' ? ', aufsteigend' : ''}. Klick auf einen Spaltenkopf ändert die Sortierung. {mitLinie ? <>Gestrichelte Linie: {amLabel} von {fmtPct(am.wert_prozent, 0)}. </> : <>{amLabel}: {fmtPct(am.wert_prozent, 0)}. </>} Fehlerbereich ±{fmtNum(w.fehlerbereich_prozentpunkte)} Pp. Medien und Wikipedia: aktuelle 7 Tage, nicht der Stand zur Feldzeit. * kein Wikipedia-Artikel. Gleiche Werte teilen sich den Platz.</p>
        </div>
      )}
      {!kompakt && <p className="mt-3 text-[14px] text-muted">In einer Majorzwahl können Wählende mehrere Namen aufschreiben. Umfragewerte summieren sich darum nicht zu 100 % und stehen auf einer anderen Skala als Medien- und Wikipedia-Zahlen.</p>}
    </Rahmen>
  )
}

function PollBars({ w, active, am, amLabel }) {
  const list = active.filter((p) => w.werte[p.id] != null).sort((a, b) => w.werte[b.id] - w.werte[a.id])
  const err = w.fehlerbereich_prozentpunkte || 0
  const max = Math.max(am.wert_prozent, ...list.map((p) => w.werte[p.id] + err)) * 1.05
  const x = (v) => `${(v / max) * 100}%`
  return (
    <>
      <div className="rounded-md border border-line p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[13px] text-muted">
          <span>Wahlabsicht in Prozent der Befragten, sortiert</span>
          <span className="flex items-center gap-1.5"><span className="inline-block h-3 border-l-2 border-dashed border-ink" aria-hidden />{amLabel}: {fmtPct(am.wert_prozent, 0)}</span>
        </div>
        <ol className="grid gap-1.5">
          {list.map((p, i) => {
            const v = w.werte[p.id]
            return (
              <li key={p.id} className="grid grid-cols-[1.5rem_minmax(0,9.5rem)_minmax(0,1fr)_3rem] items-center gap-2 text-[14px] sm:grid-cols-[1.5rem_minmax(0,12rem)_minmax(0,1fr)_3.5rem]">
                <span className="num text-muted">{i + 1}</span>
                <a href={`#p-${p.id}`} className="truncate hover:text-brand"><span className="font-medium">{p.name}</span> <span className="text-muted">{p.partei}</span></a>
                <span className="relative h-6">
                  <span className="absolute inset-y-1 left-0 rounded-sm" style={{ width: x(v), background: p.farbe }} />
                  {err > 0 && <span className="absolute top-1/2 h-px bg-ink/60" style={{ left: x(v - err), width: x(2 * err) }} />}
                  <span className="absolute -inset-y-0.5 border-l-2 border-dashed border-ink" style={{ left: x(am.wert_prozent) }} />
                </span>
                <span className="font-display num text-right font-semibold">{fmtPct(v, 0)}</span>
              </li>
            )
          })}
        </ol>
      </div>
      <p className="mt-3 text-[14px] text-muted">Die Gegenüberstellung mit Medien und Wikipedia (Tabelle) erscheint, sobald Messdaten aus der Feldzeit oder danach vorliegen. Horizontale Linie: Fehlerbereich der Gesamtstichprobe, nicht pro Person berechnet.</p>
    </>
  )
}
