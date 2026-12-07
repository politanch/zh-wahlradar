import { useState } from 'react'
import { CheckCircle2, CircleDashed, ExternalLink, KeyRound, Megaphone } from 'lucide-react'
import { fmtDate, fmtInt, fmtNum } from '../lib/data.js'
import { MeldenLink, Panel, Section, Segmented, Warnzeichen } from './ui.jsx'

const HINWEIS = 'Nur Meta (Facebook, Instagram), nur als politisch deklarierte Anzeigen, Werte nur als Spannen.'

export default function Paid({ c, ts, active }) {
  const [mass, setMass] = useState('chf')
  const st = c.meta.kanal_status.meta_ads || { status: 'disabled' }
  const hinweise = <Warnzeichen warnungen={c.meta.warnungen.filter((w) => w.kanal === 'meta_ads')} />

  if (st.status !== 'ok' && st.status !== 'partial') {
    const pending = st.status === 'disabled'
    return (
      <Section title="Bezahlte Werbung auf Facebook und Instagram" lead="Getrennt von der unbezahlten Aufmerksamkeit: Werbung ist gekauft, Wikipedia-Aufrufe und Medienberichte sind verdient." right={hinweise}>
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <Panel tone="paid">
            <div className="flex items-center gap-2 text-paid"><Megaphone size={20} aria-hidden /><span className="font-semibold">Kanal Meta Ad Library</span></div>
            <p className="font-display mt-3 text-[40px] font-semibold leading-none text-paid">{pending ? 'Ausstehend' : 'Nicht verfügbar'}</p>
            <p className="mt-2 text-[15px]">
              {pending ? `${st.hinweis || 'Kanal noch nicht aktiviert'}. Der Code ist vorbereitet und startet, sobald der Token hinterlegt und der Kanal in config.json eingeschaltet ist.`
                : `Werbedaten nicht verfügbar seit ${fmtDate(st.letzter_erfolg) || 'Beginn'}. Die unbezahlten Kanäle sind davon nicht betroffen.`}
            </p>
            <ol className="mt-4 grid gap-2 text-[15px]">
              <li className="flex gap-2"><CircleDashed size={18} className="mt-0.5 shrink-0 text-paid" aria-hidden />Identitätsprüfung bei Meta abschliessen</li>
              <li className="flex gap-2"><KeyRound size={18} className="mt-0.5 shrink-0 text-paid" aria-hidden /><span><code>META_ACCESS_TOKEN</code> als Repository Secret hinterlegen, Ablaufdatum in <code>config.json</code> eintragen</span></li>
              <li className="flex gap-2"><CheckCircle2 size={18} className="mt-0.5 shrink-0 text-paid" aria-hidden /><span><code>kanaele.meta_ads.enabled</code> auf <code>true</code> setzen, Seiten-IDs pro Person erfassen</span></li>
            </ol>
          </Panel>
          <Panel>
            <h3 className="font-display text-[17px] font-semibold">Was hier erscheinen wird</h3>
            <ul className="mt-2 grid list-disc gap-1.5 pl-5 text-[15px]">
              <li>Werbeanteil: aktive Anzeigen einer Person im Verhältnis zu allen, 7 Tage geglättet</li>
              <li>Kumulierte Ausgaben und Impressionen als Spanne von Unter- bis Obergrenze</li>
              <li>Streudiagramm Medienmeldungen gegen Werbeausgaben: wer Aufmerksamkeit kauft und wer sie verdient</li>
              <li>Liste der Anzeigen mit Seite, «Bezahlt von», Laufzeit und Link zur Ad Library</li>
            </ul>
            <p className="mt-3 text-[14px] text-muted">{HINWEIS} Nennt eine Anzeige mehrere Kandidierende, werden Ausgaben und Impressionen gleichmässig aufgeteilt.</p>
          </Panel>
        </div>
      </Section>
    )
  }

  const spanne = (p) => (mass === 'chf' ? p.werbung.ausgaben_kumuliert : p.werbung.impressionen_kumuliert) || {}
  const list = [...active].sort((a, b) => (spanne(b).min ?? -1) - (spanne(a).min ?? -1))
  const rohMax = Math.max(1, ...list.map((p) => spanne(p).max ?? 0))
  // Achse: runde Schritte (1, 2 oder 5 × 10^n), etwa 4 bis 6 Ticks
  const schritt = (() => { const r = rohMax / (mass === 'chf' ? 5 : 3), e = 10 ** Math.floor(Math.log10(r)); return [1, 2, 5, 10].map((f) => f * e).find((x) => x >= r) })()
  const max = Math.ceil(rohMax / schritt) * schritt
  const ticks = Array.from({ length: Math.round(max / schritt) + 1 }, (_, i) => i * schritt)
  const pos = (v) => `${(v / max) * 100}%`
  const kurzZahl = (v) => v >= 1e6 ? `${fmtNum(v / 1e6, v % 1e6 ? 1 : 0)} Mio.` : v >= 1e4 ? `${fmtInt(v / 1e3)}k` : fmtInt(v)
  const achse = mass === 'chf' ? fmtInt : kurzZahl
  return (
    <Section title="Bezahlte Werbung auf Facebook und Instagram" lead={`${HINWEIS} Letzte erfolgreiche Abfrage: ${fmtDate(st.letzter_erfolg)}.`} right={hinweise}>
      <div className="grid max-w-3xl gap-6">
        <Panel>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-display text-[17px] font-semibold">{mass === 'chf' ? 'Ausgaben für Anzeigen (CHF, Spanne)' : 'Impressionen der Anzeigen (Spanne)'}</h3>
            <Segmented label="Mass" value={mass} onChange={setMass} options={[['chf', 'Ausgaben'], ['imp', 'Impressionen']]} />
          </div>
          <div className="mt-3 text-[14px]">
            <div className="grid grid-cols-[minmax(0,6.5rem)_minmax(0,1fr)_6.5rem] sm:grid-cols-[minmax(0,9rem)_minmax(0,1fr)_7.5rem] gap-3 pb-1 text-[12px] text-muted">
              <span />
              <span className="relative hidden h-4 sm:block" aria-hidden>
                {ticks.map((t, k) => <span key={t} className="num absolute whitespace-nowrap" style={{ left: pos(t), transform: k === 0 ? 'none' : k === ticks.length - 1 ? 'translateX(-100%)' : 'translateX(-50%)' }}>{achse(t)}</span>)}
              </span>
              <span className="text-right">{mass === 'chf' ? 'CHF' : 'Impressionen'}</span>
            </div>
            {list.map((p) => {
              const a = spanne(p)
              const keine = a.max == null || a.max === 0
              return (
                <div key={p.id} className="grid grid-cols-[minmax(0,6.5rem)_minmax(0,1fr)_6.5rem] sm:grid-cols-[minmax(0,9rem)_minmax(0,1fr)_7.5rem] items-center gap-3 py-1">
                  <span className="truncate">{p.name}</span>
                  <span className="relative h-5">
                    {ticks.map((t) => <span key={t} className="absolute inset-y-0 w-px bg-line" style={{ left: pos(t) }} aria-hidden />)}
                    {!keine && <span className="absolute inset-y-1 rounded-sm bg-paid/70" style={{ left: pos(a.min), width: `max(3px, ${((a.max - a.min) / max) * 100}%)` }} title={mass === 'chf' ? `CHF ${fmtInt(a.min)} bis ${fmtInt(a.max)}` : `${fmtInt(a.min)} bis ${fmtInt(a.max)} Impressionen`} />}
                  </span>
                  <span className={`num text-right ${keine ? 'text-muted' : ''}`}>{a.max == null ? '–' : keine ? 'keine' : `${achse(a.min)}–${achse(a.max)}`}</span>
                </div>
              )
            })}
            <p className="mt-2 text-[12px] text-muted">Balken = Spanne laut Meta, von der unteren bis zur oberen Grenze. Summe aller Anzeigen, die im Erfassungszeitraum gestartet sind; Anzeigen mehrerer Personen sind aufgeteilt.{mass === 'imp' && ' Impressionen = wie oft eine Anzeige auf einem Bildschirm erschien, auch mehrmals bei derselben Person. Das ist nicht die Zahl erreichter Personen.'}</p>
          </div>
        </Panel>
      </div>
      {(() => {
        const byAd = new Map()
        for (const p of active) for (const a of p.werbung.anzeigen || []) {
          const e = byAd.get(a.id) || { ...a, personen: [] }
          e.personen.push(p); byAd.set(a.id, e)
        }
        const ads = [...byAd.values()].sort((a, b) => (b.start || '').localeCompare(a.start || ''))
        const seiten = active.filter((p) => p.werbung.seiten?.length)
        return (
          <Panel className="mt-6">
            <h3 className="font-display text-[17px] font-semibold">Alle Anzeigen der letzten 30 Tage</h3>
            <p className="text-[14px] text-muted">Jede Anzeige ist ohne Login in der öffentlichen Werbebibliothek von Meta einsehbar.{seiten.length > 0 && <> Alle Anzeigen der eigenen Seiten: {seiten.map((p, i) => <span key={p.id}>{i > 0 && ', '}<a className="text-link underline" target="_blank" rel="noopener noreferrer" href={p.werbung.seiten[0].url}>{p.name}</a></span>)}.</>}</p>
            {ads.length === 0 ? <p className="mt-3 text-muted">Keine neuen Anzeigen im Zeitraum.</p> : (
              <div className="scroll mt-3">
                <table className="min-w-[720px]">
                  <thead><tr><th>Start</th><th>Seite</th><th>Zugeordnet</th><th>Text</th><th className="text-right">CHF</th><th className="text-right">Impressionen</th><th></th></tr></thead>
                  <tbody>
                    {ads.map((a) => (
                      <tr key={a.id}>
                        <td className="num text-[14px]">{fmtDate(a.start)}</td>
                        <td className="text-[14px] font-medium">{a.page_name}</td>
                        <td className="text-[14px]">{a.personen.map((p) => p.name.split(' ').slice(1).join(' ')).join(', ')}{a.aufgeteilt_auf > 1 && <div className="text-[12px] text-muted">aufgeteilt auf {a.aufgeteilt_auf}</div>}</td>
                        <td className="max-w-[360px] text-[13px] text-muted"><span className="line-clamp-2">{a.text_kurz || '–'}</span></td>
                        <td className="num text-right text-[14px]">{a.ausgaben?.min == null ? '–' : `${fmtInt(a.ausgaben.min)}–${fmtInt(a.ausgaben.max ?? a.ausgaben.min)}`}</td>
                        <td className="num whitespace-nowrap text-right text-[14px]">{a.impressionen?.min == null ? '–' : `${kurzZahl(a.impressionen.min)}–${kurzZahl(a.impressionen.max ?? a.impressionen.min)}`}</td>
                        <td><a href={a.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 whitespace-nowrap text-[14px] text-link underline">Ansehen<ExternalLink size={13} aria-hidden /></a>
                          <div><MeldenLink kanal="Werbeanzeige" kandidat={a.personen.map((x) => x.name).join(', ')} datum={fmtDate(a.start)}
                            eintrag={`${a.page_name}${a.text_kurz ? `: ${a.text_kurz}` : ''}`} quelle={a.url} /></div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        )
      })()}
    </Section>
  )
}
