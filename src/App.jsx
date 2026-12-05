import { useEffect, useMemo, useState } from 'react'
import { Moon, Sun } from 'lucide-react'
import logo from './assets/logo.png'
import { daysBetween, fmtDate, fmtDateTime, hasData, loadAll } from './lib/data.js'
import { Notice, Warnzeichen } from './components/ui.jsx'
import Overview from './components/Overview.jsx'
import Timeline from './components/Timeline.jsx'
import Paid from './components/Paid.jsx'
import Detail from './components/Detail.jsx'
import Method from './components/Method.jsx'
import Media from './components/Media.jsx'
import Rueckblick, { useRueckblicke } from './components/Rueckblick.jsx'

const TABS = [
  ['uebersicht', 'Übersicht'],
  ['zeitverlauf', 'Verlauf'],
  ['medien', 'Medien'],
  ['werbung', 'Werbung'],
  ['methodik', 'Methode'],
]
// Tab «Rückblick» erscheint erst, wenn mindestens eine Ausgabe freigegeben ist
const TAB_RUECKBLICK = ['rueckblick', 'Rückblick']

function useHash() {
  const read = () => (typeof location !== 'undefined' ? location.hash.slice(1) : '') || 'uebersicht'
  const [h, setH] = useState(read)
  useEffect(() => {
    const on = () => {
      const h = read()
      setH(h)
      // #umfrage ist ein Abschnitt der Übersicht: dorthin scrollen statt nach oben
      if (h === 'umfrage') setTimeout(() => document.getElementById('umfrage')?.scrollIntoView({ behavior: 'smooth' }), 50)
      else window.scrollTo({ top: 0 })
    }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return h
}

// Hell/Dunkel: folgt dem System, bis man umschaltet; die Wahl bleibt im Browser gespeichert
function useTheme() {
  const read = () => { try { return localStorage.getItem('wahlradar-theme') } catch { return null } }
  const [theme, setTheme] = useState(read)
  const sysDark = typeof matchMedia !== 'undefined' && matchMedia('(prefers-color-scheme: dark)').matches
  const dark = theme ? theme === 'dark' : sysDark
  useEffect(() => {
    if (theme) document.documentElement.dataset.theme = theme
    else delete document.documentElement.dataset.theme
  }, [theme])
  const toggle = () => {
    const next = dark ? 'light' : 'dark'
    setTheme(next)
    try { localStorage.setItem('wahlradar-theme', next) } catch { /* ohne Speicher: gilt nur für diese Sitzung */ }
  }
  return [dark, toggle]
}

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const route = useHash()
  const [dark, toggleTheme] = useTheme()
  const rueckblicke = useRueckblicke()

  useEffect(() => { loadAll().then(setData).catch((e) => setError(e.message)) }, [])

  const ctx = useMemo(() => {
    if (!data) return null
    const { candidates: c, timeseries: ts, polls, news } = data
    const people = c.kandidierende
    const active = people.filter((p) => p.aktiv)
    const byId = Object.fromEntries(people.map((p) => [p.id, p]))
    return { c, ts, polls, news, people, active, byId, avg: active.length ? 100 / active.length : null }
  }, [data])

  if (error) return <div className="gutter py-10"><Notice kind="warn">Daten konnten nicht geladen werden: {error}</Notice></div>
  if (!ctx) return <div className="gutter py-10 text-muted">Daten werden geladen …</div>

  const { c } = ctx
  const wahl = c.wahl.datum
  const tage = -daysBetween(wahl)
  const stale = c.meta.letzter_bezugstag && daysBetween(c.meta.letzter_bezugstag) > 2
  const personId = route.startsWith('p-') ? route.slice(2) : null
  const mediaId = route.startsWith('medien-') ? route.slice(7) : null
  const rbDatum = route.startsWith('rueckblick-') ? route.slice(11) : null
  const tabs = rueckblicke.length ? [...TABS.slice(0, 4), TAB_RUECKBLICK, ...TABS.slice(4)] : TABS
  const tab = personId ? null : mediaId ? 'medien' : rbDatum ? 'rueckblick' : route === 'umfrage' ? 'uebersicht' : (tabs.find(([k]) => k === route)?.[0] ?? 'uebersicht')

  return (
    <div className="min-h-screen">
      <header>
        <div className="h-1.5 bg-brand" aria-hidden />
        <div className="gutter border-b border-line">
          <div className="wrap flex flex-wrap items-center gap-x-8 gap-y-3 py-4 sm:py-6">
            <a href="#uebersicht" className="flex min-w-0 flex-[1_1_380px] items-center gap-3.5 no-underline sm:gap-4">
              <img src={logo} alt="" aria-hidden className="h-[48px] w-[42px] shrink-0 sm:h-[58px] sm:w-[50px]" />
              <span className="min-w-0">
                <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                  <span className="text-[28px] font-extrabold leading-none tracking-[-0.025em] text-head sm:text-[36px]">Wahlradar 2027</span>
                  <span className="rounded-full border px-2 py-px text-[10.5px] font-bold uppercase tracking-[0.1em]" style={{ borderColor: 'var(--paid)', color: 'var(--paid)' }}
                    title="Experimentelles Messinstrument: Methode, Quellen und Zuordnung werden noch erprobt. Werte mit Vorsicht lesen.">Experimentell</span>
                </span>
                <span className="mt-1.5 block text-[14px] text-muted">
                  Regierungsrat Zürich · Wahl {fmtDate(wahl)}{!c.meta.archiviert && <> · noch <strong className="font-bold" style={{ color: 'var(--brand)' }}>{tage}</strong> Tage</>}
                </span>
              </span>
            </a>
            <nav aria-label="Ansichten" className="nav-fade -mx-1 flex max-w-full gap-0.5 overflow-x-auto px-1 pb-1">
              {tabs.map(([k, l]) => (
                <a key={k} href={`#${k}`} aria-current={tab === k ? 'page' : undefined}
                  className={`shrink-0 whitespace-nowrap rounded-full px-3 py-2 text-[14px] font-semibold no-underline sm:px-3.5 sm:py-2.5 ${tab === k ? 'bg-head text-bg' : 'text-head hover:bg-zone'}`}>
                  {l}
                </a>
              ))}
              <button onClick={toggleTheme} aria-label={dark ? 'Helle Darstellung' : 'Dunkle Darstellung'} title={dark ? 'Helle Darstellung' : 'Dunkle Darstellung'}
                className="flex shrink-0 items-center justify-center rounded-full px-3 py-2.5 text-head hover:bg-zone">
                {dark ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
              </button>
            </nav>
          </div>
        </div>
      </header>

      <main className="gutter">
        <div className="wrap">
          <div className="mt-5 grid gap-2">
            {tab === 'uebersicht' && (
              <div className="max-w-3xl">
                <p className="text-[18px] leading-snug text-ink sm:text-[20px]">
                  Wie viel Aufmerksamkeit erhalten die Kandidierenden für den Zürcher Regierungsrat, im Netz und in den Medien?
                  Wie rege berichten die Medien über sie? Wie oft wird ihre Wikipedia-Seite aufgerufen? Und wer schaltet Werbung auf Facebook und Instagram?
                </p>
                <p className="mt-2 text-[15px] text-muted">
                  Das Wahlradar misst es jeden Tag bis zur Wahl am {fmtDate(wahl)}.
                  Was es nicht zeigt: wer gewinnt. Wer oft genannt wird, ist noch nicht gewählt. Aufmerksamkeit steigert die Bekanntheit, ist aber keine Zustimmung, denn auch Kritik sorgt für Klicks und Schlagzeilen.
                  {' '}<strong className="text-ink">Experimentell:</strong> Die Werte zeigen Tendenzen, keine exakten Messungen. <a className="underline" href="#methodik">Methode und Grenzen</a>
                </p>
                {rueckblicke[0] && (
                  <a href="#rueckblick" className="mt-4 flex items-baseline gap-3 rounded-md border border-line px-4 py-3 no-underline hover:border-brand">
                    <span className="shrink-0 text-[12px] font-bold uppercase tracking-[0.1em] text-brand">Rückblick</span>
                    <span className="text-[16px] font-semibold text-head">{rueckblicke[0].titel}</span>
                    <span className="ml-auto hidden shrink-0 text-[13px] text-muted sm:inline">bis {fmtDate(rueckblicke[0].datum)} →</span>
                  </a>
                )}
              </div>
            )}
            {!hasData(ctx.ts) && (
              <Notice>
                <strong>Noch keine Messdaten.</strong> Die Kandidierenden und die Sotomo-Werte sind erfasst. Listen und Zeitverlauf füllen sich mit dem ersten Datenlauf auf GitHub Actions.
              </Notice>
            )}
            {c.meta.archiviert && <Notice>Archiv: Die Datenerhebung ist beendet, letzter Bezugstag {fmtDate(c.meta.letzter_bezugstag)}.</Notice>}
            {stale && !c.meta.archiviert && (
              <div><Warnzeichen align="left" label="Daten nicht aktuell" warnungen={[{ text: `Die Daten wurden seit ${fmtDate(c.meta.letzter_bezugstag)} nicht aktualisiert. Der tägliche Datenlauf ist vermutlich ausgefallen.` }]} /></div>
            )}
          </div>

          {tab === 'uebersicht' && <Overview {...ctx} umfrageOffen={route === 'umfrage'} />}
          {tab === 'zeitverlauf' && <Timeline {...ctx} />}
          {tab === 'werbung' && <Paid {...ctx} />}
          {tab === 'methodik' && <Method {...ctx} />}
          {tab === 'medien' && <Media {...ctx} person={mediaId} />}
          {tab === 'rueckblick' && <Rueckblick liste={rueckblicke} datum={rbDatum} />}
          {personId && <Detail {...ctx} id={personId} />}
        </div>
      </main>

      <footer className="gutter mt-10 border-t border-line">
        <div className="wrap flex flex-wrap justify-between gap-3 py-6 text-[14px] text-muted">
          <span>Aufmerksamkeit ist kein Mass für Zustimmung und keine Prognose. Daten bis {c.meta.letzter_bezugstag ? fmtDate(c.meta.letzter_bezugstag) : '–'}, aktualisiert {fmtDateTime(c.meta.aktualisiert)}.</span>
          <span className="flex gap-4"><a className="text-brand" href="#methodik">Methode und Quellen</a>
            {c.meta.repository_url && !c.meta.repository_url.startsWith('<') && <a className="text-brand" href={c.meta.repository_url}>GitHub</a>}</span>
        </div>
      </footer>
    </div>
  )
}
