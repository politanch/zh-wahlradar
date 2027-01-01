import { ExternalLink, Search } from 'lucide-react'
import { GRUND_LABEL } from '../lib/data.js'
import { Badge, Excerpt, MeldenLink, Notice, Panel, Section, Warnzeichen } from './ui.jsx'

const GRUND_KURZ = { name_im_titel: 'im Titel', name_im_anriss: 'im Anriss', phrasensuche: 'im Text', name_im_artikel: 'im Text', kontext_im_artikel: 'im Text', ziel_des_anrisses: 'über Anriss' }
// Google hängt die Quelle an den Titel («… - NZZ»); sie steht ohnehin darunter
const ohneQuelle = (t, q) => (q && t.endsWith(` - ${q}`) ? t.slice(0, -(q.length + 3)) : t)
const fmtTag = (d) => new Date(d + 'T12:00:00').toLocaleDateString('de-CH')
const tagLabel = (d) => new Date(d + 'T12:00:00').toLocaleDateString('de-CH', { weekday: 'long', day: 'numeric', month: 'long' })

export default function Media({ c, news, active, byId, person }) {
  const sel = person && byId[person] ? person : ''
  const counts = Object.fromEntries(active.map((p) => [p.id, news.artikel.filter((a) => a.person === p.id).length]))
  const q = sel ? news.abfragen[sel] : null
  // Eine Meldung, die mehrere Personen nennt, erscheint einmal mit allen Namen
  const gruppen = new Map()
  for (const a of news.artikel) {
    const key = `${a.bezugstag}|${a.artikel_url || a.url}`
    const g = gruppen.get(key) || { ...a, treffer: [] }
    g.treffer.push(a)
    gruppen.set(key, g)
  }
  const meldungen = [...gruppen.values()].filter((g) => !sel || g.treffer.some((t) => t.person === sel))
  const tage = [...new Set(meldungen.map((m) => m.bezugstag))].sort().reverse()

  return (
    <Section title="Gezählte Medienmeldungen"
      lead="Jede Meldung, die in die Medien-Zahlen eingeht, mit Quelle und Ausschnitt. So lässt sich jede Zahl nachprüfen."
      right={<div className="flex flex-wrap items-center gap-2">
        <Warnzeichen align="left" warnungen={(c?.meta.warnungen || []).filter((w) => w.kanal === 'news')} />
        <select className="min-h-10 rounded-md border border-line bg-bg px-3 text-[16px]" value={sel} aria-label="Person"
          onChange={(e) => { location.hash = e.target.value ? `medien-${e.target.value}` : 'medien' }}>
          <option value="">Alle Personen ({meldungen.length} Meldungen)</option>
          {active.map((p) => <option key={p.id} value={p.id}>{p.name} ({counts[p.id]})</option>)}
        </select>
      </div>}>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div>
          {tage.length === 0 ? <Notice>Keine gezählten Meldungen im erfassten Zeitraum.</Notice> : tage.map((d, ti) => {
            const liste = meldungen.filter((m) => m.bezugstag === d)
            return (
              <details key={d} open={ti < 3} className="group border-b border-line">
                <summary className="flex cursor-pointer list-none items-baseline justify-between gap-3 py-3">
                  <span className="text-[16px] font-bold text-head">{tagLabel(d)}</span>
                  <span className="num text-[13px] text-muted">{liste.length} {liste.length === 1 ? 'Meldung' : 'Meldungen'} <span className="inline-block transition-transform group-open:rotate-90" aria-hidden>›</span></span>
                </summary>
                <ul className="grid gap-5 pb-5">
                  {liste.map((m) => {
                    const t = m.treffer.find((x) => x.person === sel) || m.treffer.find((x) => x.ausschnitt) || m.treffer[0]
                    return (
                      <li key={m.artikel_url || m.url}>
                        <a href={m.artikel_url || m.url} target="_blank" rel="noopener noreferrer" className="group/l inline-flex items-start gap-1 text-[16px] font-semibold leading-snug text-ink no-underline hover:underline">{ohneQuelle(m.titel, m.quelle)}<ExternalLink size={13} className="mt-1 shrink-0 opacity-50" aria-hidden /></a>
                        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted">
                          <span>{m.quelle}</span>
                          {m.treffer.map((x) => (
                            <a key={x.person} href={`#medien-${x.person}`} title={x.grund ? GRUND_LABEL[x.grund] : 'vor 28.11. erfasst'}
                              className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-px text-[12px] text-ink no-underline hover:border-head">
                              <span className="h-2 w-2 rounded-full" style={{ background: byId[x.person]?.farbe }} aria-hidden />
                              {byId[x.person]?.name.split(' ').slice(1).join(' ')}
                              {x.grund && <span className="text-muted">{GRUND_KURZ[x.grund]}</span>}
                            </a>
                          ))}
                          <MeldenLink kanal="Medienmeldung" kandidat={m.treffer.map((x) => byId[x.person]?.name).filter(Boolean).join(', ')}
                            datum={fmtTag(m.bezugstag)} eintrag={`${ohneQuelle(m.titel, m.quelle)} (${m.quelle})`} quelle={m.artikel_url || m.url} />
                        </div>
                        <Excerpt h={t} />
                      </li>
                    )
                  })}
                </ul>
              </details>
            )
          })}
          <NichtGezaehlt liste={(news.nicht_gezaehlt || []).filter((a) => !sel || a.person === sel)} byId={byId} />
        </div>

        <div className="grid content-start gap-4">
          {q && (
            <Panel>
              <h3 className="text-[17px] font-semibold">Abfrage für {byId[sel].name}</h3>
              <p className="mt-2"><code className="break-all bg-zone px-1.5 py-0.5">{q.suche}</code></p>
              <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[15px]">
                <a href={q.web} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline"><Search size={14} aria-hidden />Suche selbst öffnen</a>
                <a href={q.rss} target="_blank" rel="noopener noreferrer" className="underline">RSS-Feed</a>
              </p>
              <dl className="mt-3 grid gap-2 text-[14px]">
                <div><dt className="text-muted">Kontextbegriffe {q.kontext_pflicht ? '(Pflicht)' : '(nicht nötig)'}</dt><dd className="mt-1 flex flex-wrap gap-1">{q.kontext_pflicht ? q.kontextbegriffe.map((t) => <Badge key={t}>{t}</Badge>) : '–'}</dd></div>
                <div><dt className="text-muted">Ausschlussbegriffe</dt><dd className="mt-1 flex flex-wrap gap-1">{q.ausschlussbegriffe.length ? q.ausschlussbegriffe.map((t) => <Badge key={t}>{t}</Badge>) : 'keine'}</dd></div>
              </dl>
            </Panel>
          )}
          <Panel tone="zone">
            <h3 className="text-[17px] font-semibold">So wird gezählt</h3>
            <ol className="mt-2 grid list-decimal gap-1.5 pl-5 text-[14px]">
              <li>Täglich eine Google-News-Suche pro Person nach dem exakten Namen (Schweiz, Deutsch).</li>
              <li>Jede Meldung zählt einmal pro Tag und Person. Doppelte werden über Link und Titel entfernt.</li>
              <li>Jeder Artikel wird geöffnet. Nennt er weitere Kandidierende mit vollem Namen, zählt er auch für sie.</li>
              <li>SRF-Videos zählen nur, wenn der Name in den Untertiteln vorkommt (oder im Titel bzw. in der Sendungsbeschreibung steht). Gezeigt wird die Zeitstelle.</li>
              <li>Martin Huber hat diverse Namensvettern, vom CSU-Politiker in Deutschland über Biathleten bis zu einem Journalisten des Tages-Anzeigers. Bei ihm muss deshalb ein Kontextbegriff (FDP, Regierungsrat oder der Name einer anderen Kandidatur) in Titel, Anriss oder im Artikeltext direkt beim Namen vorkommen. Meldungen ohne Kontextbegriff bleiben unter «Gefunden, aber nicht gezählt» sichtbar. Nennt ein Artikel, der über eine andere Kandidatur gefunden wurde, Martin Huber ebenfalls, zählt er auch ohne Kontextbegriff. Ausschlussbegriffe (z. B. CSU, Bayern) streichen die Meldung immer.</li>
              <li>Gespeichert werden Titel, Quelle, Link und ein Ausschnitt von rund 240 Zeichen, nie der ganze Text.</li>
            </ol>
            <p className="mt-3 text-[13px] text-muted">Google News deckt nicht alle Medien ab; Paywall- und Lokalmedien fehlen teilweise. Verpasste Tage lassen sich nicht nachholen.</p>
            <p className="mt-2 text-[13px] text-muted">Falsch zugeordnet? Neben jeder Meldung führt «Fehler melden» zu einem vorausgefüllten Formular auf GitHub.</p>
          </Panel>
        </div>
      </div>
    </Section>
  )
}

const NICHT_GEZAEHLT = {
  nicht_in_untertiteln: 'Name nicht in den Untertiteln',
  keine_untertitel: 'keine Untertitel verfügbar',
  untertitel_nicht_erreichbar: 'Untertitel noch nicht geprüft',
  dublette: 'gleiches Video schon gezählt',
  kein_kontextbegriff: 'kein Kontextbegriff (Namensvetter möglich)',
  quelle_ausgeschlossen: 'Quelle zählt nicht (amtliche Mitteilungen oder Kopierseite)',
  nur_teaser: 'Name nur im Anriss eines anderen Beitrags',
  artikel_dublette: 'gleicher Artikel schon gezählt',
  nur_randspalte: 'Name nur in Randspalte, Anriss oder Leserkommentar',
  von_hand_entfernt: 'Nach Prüfung entfernt (Name nicht im Artikel)',
  eigenkommunikation: 'Medienmitteilung von Kanton, Stadt, Partei oder Kandidierenden',
  frei_ohne_namen: 'Name kommt nicht vor, Artikel ohne Paywall',
}

// Treffer, die Google gefunden hat, die aber nicht zählen: bleiben mit Link auffindbar
function NichtGezaehlt({ liste, byId }) {
  if (!liste.length) return null
  return (
    <details className="mt-6 rounded-md border border-line px-4 py-3">
      <summary className="cursor-pointer text-[15px] font-semibold text-head">Gefunden, aber nicht gezählt ({liste.length})</summary>
      <p className="mt-2 text-[13px] text-muted">Google News hat diese Meldungen über die Namenssuche gefunden, sie zählen aber nicht. Bei SRF-Videos steht der Name weder in den Untertiteln noch im Titel, oder dasselbe Video ist schon unter anderem Titel gezählt. Bei Martin Huber fehlt ein Kontextbegriff (FDP, Regierungsrat, andere Kandidatur): Gemeint sein könnte einer seiner Namensvettern, etwa der CSU-Politiker in Deutschland, ein Biathlet oder ein Journalist des Tages-Anzeigers. Einige Quellen zählen grundsätzlich nicht, etwa Portale für amtliche Mitteilungen oder Kopierseiten.</p>
      <ul className="mt-3 grid gap-3">
        {liste.map((a) => (
          <li key={`${a.bezugstag}|${a.person}|${a.titel}`} className="text-[14px]">
            <a href={a.artikel_url || a.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-1 font-semibold text-ink no-underline hover:underline">{ohneQuelle(a.titel, a.quelle)}<ExternalLink size={12} className="mt-1 shrink-0 opacity-50" aria-hidden /></a>
            <div className="text-[13px] text-muted">{a.quelle} · {tagLabel(a.bezugstag)} · {byId[a.person]?.name} · {NICHT_GEZAEHLT[a.nicht_gezaehlt] || 'nicht gezählt'}
              {' · '}<MeldenLink label="Sollte zählen?" kanal="Nicht gezählte Medienmeldung" kandidat={byId[a.person]?.name}
                datum={fmtTag(a.bezugstag)} eintrag={`${ohneQuelle(a.titel, a.quelle)} (${a.quelle})`} quelle={a.artikel_url || a.url} /></div>
          </li>
        ))}
      </ul>
    </details>
  )
}
