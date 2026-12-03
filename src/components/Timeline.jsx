import { useState } from 'react'
import { Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { hasData, CHANNEL_LABEL, FENSTER, datenStart, fmtDate, fmtInt, listenReihen, listenWerte, rows } from '../lib/data.js'
import { LISTEN } from './Overview.jsx'
import { DataTable, Ereignisse, ereignisseFuer, Section, Segmented, tooltipStyle, Warnzeichen } from './ui.jsx'
import { Notice } from './ui.jsx'

export default function Timeline({ c, ts, polls, active, byId }) {
  const [metric, setMetric] = useState('news')
  const [sel, setSel] = useState([])
  const toggle = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  if (!hasData(ts)) return <Section title="Verlauf"><Notice>Noch keine Messdaten. Diese Ansicht füllt sich mit dem ersten Datenlauf.</Notice></Section>
  const listen = LISTEN.filter((l) => ts.rohwerte?.[l.k])
  const l = listen.find((x) => x.k === metric) || listen[0]
  // Achse ab dem ersten Tag mit Daten in diesem Kanal (Medien z. B. erst ab Mitte November)
  const start = datenStart(ts, l.k)
  const alleZeilen = rows(ts, listenReihen(ts, l.k, active))
  const ersteMitWert = alleZeilen.findIndex((r) => active.some((p) => r[p.id] != null))
  // Ereignisse vor dem ersten Wert (z. B. 2.10., das 7-Tage-Fenster füllt sich erst danach) bleiben sichtbar
  const ersterEreignisTag = alleZeilen.findIndex((r) => ereignisseFuer(c, l.k).some((e) => e.datum === r.datum))
  const data = alleZeilen.slice(Math.max(0, ersterEreignisTag >= 0 ? Math.min(ersteMitWert, ersterEreignisTag) : ersteMitWert))
  // Ohne Auswahl: die 5 aktuell Höchsten farbig, der Rest grau
  const jetzt = listenWerte(ts, l.k, active)
  const top = [...active].filter((p) => jetzt[p.id] != null).sort((a, b) => jetzt[b.id] - jetzt[a.id]).slice(0, 5).map((p) => p.id)
  const on = (id) => (sel.length ? sel.includes(id) : top.includes(id))
  const fmtV = l.fmt
  const opts = listen.map((x) => [x.k, x.titel])
  const erkl = `${l.einheit}, jeweils für die ${FENSTER[l.k]} Tage bis zum gezeigten Datum.${start ? ` Erfasst ab ${fmtDate(start)}.` : ''}`
  const markers = [
    ...(polls.wellen || []).map((w) => ({ datum: w.publiziert, text: w.institut })),
    ...ereignisseFuer(c, l.k).map((e) => ({ datum: e.datum, text: e.kurz || e.text })),
  ].filter((m) => data.some((r) => r.datum === m.datum))
  const vol = rows(ts, ts.volumen)

  return (
    <Section title="Verlauf" lead="Gleitendes 7-Tage-Fenster. Lücken entstehen, wenn ein Kanal an mehr als drei von sieben Tagen fehlt."
      right={<div className="flex flex-wrap items-center gap-2"><Warnzeichen warnungen={c.meta.warnungen.filter((w) => w.kanal !== 'meta_ads')} /><Segmented label="Kennzahl" value={metric} onChange={setMetric} options={opts} /></div>}>
      <div className="mb-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="Personen hervorheben">
        {active.map((p) => (
          <button key={p.id} onClick={() => toggle(p.id)} aria-pressed={sel.includes(p.id)}
            className={`flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-[14px] font-semibold ${sel.includes(p.id) ? 'border-head bg-head text-bg' : on(p.id) ? 'border-line text-ink hover:border-head' : 'border-line text-muted hover:border-head'}`}>
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: on(p.id) ? p.farbe : 'var(--line)' }} />
            {p.name}
          </button>
        ))}
        {sel.length > 0 && <button onClick={() => setSel([])} className="min-h-9 px-2 text-[14px] font-semibold text-head underline">Auswahl aufheben</button>}
      </div>
      <p className="mb-1 text-[14px]">{erkl}</p>
      <p className="mb-2 text-[13px] text-muted">{sel.length ? 'Weitere Namen anklicken, um sie hinzuzufügen. Nochmals klicken entfernt sie.' : 'Farbig: die fünf aktuell Höchsten. Namen anklicken, um Personen gezielt zu vergleichen.'}</p>
      <div className="h-[380px] rounded-md border border-line p-2 pt-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="datum" tickFormatter={(d) => fmtDate(d, true)} minTickGap={28} stroke="var(--line)" />
<YAxis tickFormatter={l.fmt} allowDecimals={false} stroke="var(--line)" width={56} />
            <Tooltip {...tooltipStyle} content={({ active: a, payload, label }) => {
              if (!a || !payload?.length) return null
              const items = payload.filter((i) => on(i.dataKey) && i.value != null).sort((x, y) => y.value - x.value)
              return (
                <div style={tooltipStyle.contentStyle} className="px-3 py-2 text-[13px]">
                  <div className="mb-1 font-semibold">{fmtDate(label)}</div>
                  {items.map((i) => <div key={i.dataKey} className="flex justify-between gap-4"><span style={{ color: byId[i.dataKey]?.farbe }}>{byId[i.dataKey]?.name}</span><span className="num">{fmtV(i.value)}</span></div>)}
                </div>
              )
            }} />
            {markers.map((m) => <ReferenceLine key={m.datum + m.text} x={m.datum} stroke="var(--brand)" strokeDasharray="2 3" label={{ value: m.text, position: 'insideTopLeft', fill: 'var(--brand)', fontSize: 12 }} />)}
            {[...active].sort((a, b) => on(a.id) - on(b.id)).map((p) => (
              <Line key={p.id} dataKey={p.id} stroke={on(p.id) ? p.farbe : 'var(--line)'} strokeWidth={sel.includes(p.id) ? 3 : on(p.id) ? 2 : 1.5}
                dot={false} activeDot={on(p.id) ? { r: 4 } : false} connectNulls={false} isAnimationActive={false}
                style={{ cursor: 'pointer' }} onClick={() => toggle(p.id)} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <Ereignisse liste={ereignisseFuer(c, l.k).filter((e) => data.some((r) => r.datum === e.datum))} byId={byId} />
      <DataTable head={['Datum', ...active.map((p) => p.name)]} body={[...data].reverse().map((r) => [fmtDate(r.datum), ...active.map((p) => fmtV(r[p.id]))])} />

      <h3 className="font-display mt-8 text-[19px] font-semibold">Gesamtvolumen pro Kanal</h3>
      <p className="text-[15px] text-muted">Zeigt, ob die Aufmerksamkeit für alle Kandidierenden zusammen steigt. Die Werte pro Person allein zeigen das nicht.</p>
      <div className="mt-3 grid gap-4 md:grid-cols-2">
        {c.meta.kanaele_aktiv.filter((k) => ts.volumen?.[k]).map((k) => (
          <div key={k} className="rounded-md border border-line p-3">
            <div className="text-[14px] font-semibold">{k === 'wikipedia' ? 'Wikipedia-Aufrufe' : k === 'news' ? 'Medienmeldungen' : CHANNEL_LABEL[k]}, Summe 7 Tage</div>
            <div className="h-[170px]">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={vol.filter((r) => !datenStart(ts, k) || r.datum >= datenStart(ts, k))} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
                  <CartesianGrid stroke="var(--line)" vertical={false} />
                  <XAxis dataKey="datum" tickFormatter={(d) => fmtDate(d, true)} minTickGap={36} stroke="var(--line)" />
                  <YAxis tickFormatter={fmtInt} stroke="var(--line)" width={56} />
                  <Tooltip {...tooltipStyle} labelFormatter={fmtDate} formatter={(v) => [fmtInt(v), 'Volumen']} />
                  <Area dataKey={k} stroke="var(--brand)" fill="var(--brand)" fillOpacity={0.14} strokeWidth={1.8} isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        ))}
      </div>
    </Section>
  )
}
