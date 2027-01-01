import { fmtDate, fmtNum } from '../lib/data.js'
import { MeldenLink, Panel, Section, Studie } from './ui.jsx'

export default function Method({ c, polls }) {
  const welle = [...(polls?.wellen || [])].sort((a, b) => b.publiziert.localeCompare(a.publiziert))[0]
  const repo = c.meta.repository_url
  const am = c.wahl.absolutes_mehr
  return (
    <Section title="Methode und Quellen" lead="Das Wahlradar zeigt pro Kanal, wer wie viel Aufmerksamkeit erhält. Es ist keine Prognose und kein Mass für Beliebtheit.">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel tone="zone">
          <h3 className="text-[17px] font-semibold">So entstehen die Listen</h3>
          <ol className="mt-2 grid list-decimal gap-2 pl-5 text-[15px]">
            <li>Täglich ein Wert pro Person und Kanal: Wikipedia-Aufrufe von Menschen (ohne Bots) und Anzahl eindeutiger Medienmeldungen.</li>
            <li>Beide werden über {c.meta.glaettung_tage} Tage aufsummiert. Fehlen mehr als drei Tage, bleibt der Wert leer.</li>
            <li>Jede Liste ist für sich sortiert, gleiche Werte teilen den Platz.</li>
            <li>Die Kanäle werden nie zusammengerechnet: Sie messen Verschiedenes, jede Gewichtung wäre willkürlich.</li>
          </ol>
        </Panel>
        <Panel>
          <h3 className="text-[17px] font-semibold">Umfrage <Studie w={welle} /> und absolutes Mehr</h3>
          <p className="mt-2 text-[15px]">Die Umfrage <Studie w={welle} /> wird den Kanälen nur gegenübergestellt, es wird keine Korrelation berechnet. Das absolute Mehr steht erst nach der Auszählung fest; gezeigt wird {fmtNum(am.wert_prozent)} % als {am.status === 'schaetzung' ? `Schätzung (Stand ${fmtDate(am.stand)})` : 'amtlicher Wert'}.</p>
          {repo && !repo.startsWith('<') && <p className="mt-3 text-[15px]">Code, Daten und Konfiguration: <a className="underline" href={repo}>Repository</a></p>}
          <p className="mt-3 text-[15px]">Falscher Treffer, fehlende Meldung oder falsch zugeordnete Anzeige? Neben jedem Eintrag steht «Fehler melden». Der Link öffnet ein vorausgefülltes, öffentliches Formular auf GitHub (Konto nötig). <MeldenLink className="text-[14px]" label="Allgemeinen Fehler melden" /></p>
        </Panel>
      </div>

      <div id="einschraenkungen" className="mt-10">
        <h3 className="text-[22px] font-bold">Einschränkungen der Datengrundlagen</h3>
        <p className="mt-1 max-w-3xl text-[15px] text-muted">Jede Quelle hat Lücken und Verzerrungen. Die Werte zeigen Tendenzen, keine exakten Messungen.</p>
        <div className="mt-4 border-t border-line">
          {LIMITS.map(([t, items], i) => (
            <details key={t} open={i === 0} className="group border-b border-line">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-3 text-[16px] font-bold text-head">
                {t}<span className="text-[18px] font-normal text-muted transition-transform group-open:rotate-90" aria-hidden>›</span>
              </summary>
              <ul className="grid max-w-3xl list-disc gap-1.5 pb-4 pl-5 text-[15px]">{items.map((x, j) => <li key={j}>{x}</li>)}</ul>
            </details>
          ))}
        </div>
      </div>
    </Section>
  )
}

const LIMITS = [
  ['Allgemein', [
    'Gemessen wird Aufmerksamkeit, nicht Zustimmung. Hohe Werte können auch Kritik oder Skandale bedeuten.',
    'Bei den Medien liegen die Zahlen nah beieinander (oft 10 bis 16 Meldungen pro Woche); eine einzelne Meldung kann die Reihenfolge darum um mehrere Plätze verschieben.',
    'Die Listen vergleichen nur die erfassten Kandidierenden untereinander. Die Gesamtmenge pro Kanal zeigt der Verlauf.',
    'Erfasst sind nur die 13 Personen aus der Sotomo-Umfrage. Weitere Kandidierende fehlen, bis sie in der Konfiguration ergänzt werden.',
    'Radio und TV zählen nur, wenn der Beitrag eine eigene Webseite hat (z. B. auf srf.ch oder telezueri.ch), die Google News findet und auf der der Name im Titel oder Text steht. Was nur in der Sendung gesagt wird, fehlt. Podcasts, Print ohne Online-Ausgabe und organische Social-Media-Beiträge fehlen ganz.',
    'Die Datenverfügbarkeit schränkt ein: Es gibt keine Zahlen dazu, wie oft Sprachmodelle wie ChatGPT nach den Kandidierenden gefragt werden.',
  ]],
  ['Wikipedia', [
    'Gezählt werden nur Aufrufe von Menschen. Bot- und Crawler-Aufrufe (Suchmaschinen, KI-Crawler, erkannte getarnte Bots) zeigt die Personenseite getrennt als Zusatzinfo. Welcher Bot zugreift, verrät die Statistik nicht; KI-Firmen laden Wikipedia zudem meist als Gesamtdownload. Die Zahl sagt darum nichts darüber, wie oft Sprachmodelle nach einer Person gefragt werden.',
    'Gezählt werden Aufrufe des deutschsprachigen Artikels ohne erkannte Bots. Nicht erkannte Bots und automatisierte Abrufe können Ausschläge erzeugen.',
    'Fünf Personen haben keinen Artikel (Galladé, Martin Huber, Nora Ernst, Scognamiglio, Melanie Berner). Sie zählen mit 0 und stehen in der Wikipedia-Liste am Schluss.',
    'Bisherige und national bekannte Personen (z. B. Nationalratsmitglieder) haben strukturell mehr Aufrufe, auch ohne Bezug zur Wahl.',
    'Aufrufe sagen nichts über den Grund des Interesses.',
  ]],
  ['Medien (Google News)', [
    'Google News bildet nicht alle Medien ab. Lokal- und Paywall-Medien sind untervertreten, die Auswahl der Quellen bestimmt Google.',
    'Google liefert pro Suche nur eine Auswahl und kann die Trefferliste nachträglich ändern. Treffer werden darum täglich gespeichert; verpasste Tage lassen sich nicht nachholen.',
    'Meldungen sind erst ab 15.11.2026 erfasst; davor gibt es nur Wikipedia-Werte.',
    'Gesucht wird nur der volle Name. Artikel, die nur den Nachnamen oder eine Funktion nennen («die Gesundheitsdirektorin»), fehlen.',
    'Jede Meldung zählt gleich, egal ob Porträt oder Randnotiz, ob NZZ oder kleines Portal. Agenturmeldungen, die mehrere Medien übernehmen, können mehrfach zählen, wenn Titel und Link abweichen.',
    'Eigene Medien-RSS-Feeds sind noch nicht eingebunden.',
  ]],
  ['Zuordnung und Textausschnitte', [
    'Martin Huber hat diverse Namensvettern, vom CSU-Politiker in Deutschland über Biathleten bis zu einem Journalisten des Tages-Anzeigers. Bei ihm muss deshalb ein Kontextbegriff vorkommen (FDP, Regierungsrat oder der Name einer anderen Kandidatur), in Titel, Anriss oder im Artikeltext direkt beim Namen. Meldungen ohne Kontextbegriff bleiben unter «Gefunden, aber nicht gezählt» sichtbar. Wird ein Artikel über eine andere Kandidatur gefunden und nennt er Martin Huber auch, zählt er ohne Kontextbegriff. Verwechslungen lassen sich so verringern, aber nicht ausschliessen.',
    'Gefundene Artikel werden geöffnet und allen darin voll genannten Personen zugeordnet. Hinter einer Paywall ist der Text oft nicht lesbar; dann fehlt der Ausschnitt und weitere Nennungen werden nicht erkannt. Solche Meldungen zählen weiter, weil Google den Namen gefunden hat, sind aber mit «Name nicht im frei lesbaren Text» gekennzeichnet.',
    'Gespeichert wird nur ein kurzer Ausschnitt um die erste Nennung, nie der ganze Artikel.',
    'Gezählt werden nur Artikel, die die Person im eigentlichen Text erwähnen. Kommt der Name bloss in Teasern, Linklisten, Randspalten oder Leserkommentaren vor, zählt die Seite nicht. Führt ein solcher Anriss zu einem Beitrag über die Person, den die Suche selbst nicht gefunden hat, zählt dieser Beitrag einmal. Kommt der Name im Artikel nicht vor, zählt er nur, wenn die Seite eine Paywall angibt und der Name im gesperrten Teil stehen kann; Google hat den Namen dann in einem Kasten neben dem Artikel gefunden. Derselbe Artikel unter mehreren Adressen zählt nur einmal. Medienmitteilungen von Kanton, Städten, Parteien und Kandidierenden zählen nicht, für alle gleich; greift ein Medium sie auf, zählt dieser Bericht. Beides bleibt unter «Gefunden, aber nicht gezählt» sichtbar.',
    'SRF-Videos (SRF Play) haben keinen Artikeltext. Sie zählen nur, wenn der Name in den Untertiteln vorkommt (oder im Titel bzw. in der Sendungsbeschreibung steht). Weil Live-Untertitel Namen oft verschreiben, wird unscharf gesucht; gezeigt werden Zeitstelle und Ausschnitt. Dasselbe Video unter mehreren Titeln zählt einmal. Nicht gezählte Treffer bleiben im Medien-Tab aufgeführt. SRF-Textbeiträge sind davon nicht betroffen.',
  ]],
  ['Bezahlte Werbung (Meta)', [
    'Erfasst seit 30.11.2026 (rückwirkend ab 1.11.2026), nur Anzeigen, die im Kanton Zürich ausgespielt wurden.',
    'Zugeordnet werden Anzeigen eigener Seiten (bisher nur Silberschmidt, Martin Huber, Kutter und Scognamiglio) sowie fremde Anzeigen, die den vollen Namen im Text nennen. Nennt eine fremde Anzeige mehrere Personen, wird sie aufgeteilt. Anzeigen von Parteiseiten ohne Namensnennung fehlen.',
    'Meta weist Ausgaben und Reichweite nur in Spannen aus und nur für Anzeigen, die als politisch deklariert sind. Gezeigt wird die Summe der Spannen aller Anzeigen, die in den letzten 30 Tagen liefen; bei länger laufenden Anzeigen ist das die Gesamtausgabe der Anzeige, nicht nur der Anteil dieser 30 Tage. Ausgaben werden nicht nach Region aufgeteilt, eine Anzeige zählt, sobald sie auch im Kanton Zürich lief.',
    'Werbung auf Google, YouTube, TikTok, Plakaten oder in Zeitungen ist nicht erfasst. Sie wird immer getrennt gezeigt.',
  ]],
  ['Umfrage (Sotomo)', [
    'Eine einzige Welle (Sotomo, Feldzeit 6. bis 24.10.2026, n = 1640, ±2,7 Prozentpunkte). Mehrfachnennungen möglich, die Werte ergeben darum nicht 100 %.',
    'Der Auftraggeber ist nicht eindeutig: laut Zürcher Handelskammer sie allein, laut TeleZüri gemeinsam mit TeleZüri und NZZ.',
    'Das absolute Mehr von 31 % ist eine Schätzung aus der Studie, ohne veröffentlichte Herleitung.',
    'Während der Feldzeit lagen noch nicht alle Kanäle vor. Die Tabelle stellt darum aktuelle Werte der Umfrage gegenüber, nicht den Stand zur Feldzeit.',
  ]],
]
