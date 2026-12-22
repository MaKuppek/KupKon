// Administration: Änderungsprotokoll (angelegt, geändert, gelöscht) und was gespeichert ist
import { GEBIET, t as tr } from './i18n.js';

const AKTION = { angelegt: 'Angelegt', geaendert: 'Geändert', geloescht: 'Gelöscht', wiederhergestellt: 'Wiederhergestellt' };
const ART = { konstruktion: 'Konstruktion', rechnung: 'Berechnung', werkstoff: 'Werkstoff', formel: 'Eigene Formel', stand: 'Gesicherter Stand', bericht: 'Bericht', dfmea: 'DFMEA', baugruppe: 'Baugruppe' };
const MAX = 400;

export function admin({ S, $, h, api, zahl, melde, zeichne }) {
  const zeit = (z) => new Date(z).toLocaleString(GEBIET, { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  const f = () => (S.pfilter ??= { suche: '', aktion: '', art: '' });
  const passend = () => {
    const { suche, aktion, art } = f(), q = suche.toLowerCase();
    return S.protokoll.eintraege.filter((e) => (!aktion || e.aktion === aktion) && (!art || e.art === art) && (!q || `${e.name} ${e.teilname ?? ''} ${e.inhalt}`.toLowerCase().includes(q)));
  };
  const speicher = (b) => b < 1e6 ? `${zahl(b / 1e3, 0)} kB` : b < 1e9 ? `${zahl(b / 1e6, 1)} MB` : `${zahl(b / 1e9, 2)} GB`;
  const kennzahl = (n, w) => `<div><b>${w}</b><span class="klein t2">${n}</span></div>`;
  const auswahl = (id, leer, liste, wert) => `<select id="${id}" aria-label="${leer}"><option value="">${leer}</option>${Object.entries(liste).map(([k, n]) => `<option value="${k}" ${k === wert ? 'selected' : ''}>${n}</option>`).join('')}</select>`;

  function seite() {
    if (!S.protokoll) { api('protokoll').then((p) => { S.protokoll = p; if (S.bereich === 'admin') zeichne(); }, (e) => melde(e.message)); return '<section class="glas blatt"><div class="warten"></div></section>'; }
    const z = S.protokoll.zahlen, liste = passend(), filter = f();
    return `<section class="glas blatt"><div class="reihe aus"><h1>Administration</h1><span class="reihe"><button data-tat="pneu">Aktualisieren</button><button data-tat="pcsv" ${liste.length ? '' : 'disabled'}>Als CSV</button></span></div>
      <p class="t2">Was angelegt, geändert und gelöscht wurde. Mehrere Änderungen am selben Eintrag innerhalb von 15 Minuten stehen in einer Zeile.</p>
      <div class="kennzahlen">${kennzahl('Konstruktionen', z.konstruktionen)}${kennzahl('Berechnungen', z.rechnungen)}${kennzahl('Einträge in der Ablage', z.historie)}${kennzahl('Eigene Werkstoffe', z.werkstoffe)}${kennzahl('Eigene Formeln', z.formeln)}${kennzahl('Speicher', speicher(z.speicher))}</div>
      <div class="reihe pfilter"><input id="psuche" type="search" placeholder="Name oder Details suchen" value="${h(filter.suche)}" aria-label="Protokoll durchsuchen">${auswahl('paktion', 'Alle Aktionen', AKTION, filter.aktion)}${auswahl('part', 'Alle Arten', ART, filter.art)}</div></section>
      <section class="glas blatt">${liste.length ? `<div class="breit"><table class="protokoll"><thead><tr><th>Zeit</th><th>Aktion</th><th>Art</th><th>Name</th><th>Konstruktion</th><th>Details</th></tr></thead><tbody>${liste.slice(0, MAX).map((e) => `<tr>
        <td class="t2">${zeit(e.zeit)}</td><td><span class="aktion ${e.aktion}">${AKTION[e.aktion] ?? h(e.aktion)}</span>${e.anzahl > 1 ? ` <span class="t2 klein">${e.anzahl}×</span>` : ''}</td><td>${ART[e.art] ?? h(e.art)}</td>
        <td translate="no">${h(e.name)}</td><td>${e.teil && e.art !== 'konstruktion' ? e.vorhanden ? `<button class="link" data-tat="oeffnen" data-wert="${h(e.teil)}" translate="no">${h(e.teilname)}</button>` : '<span class="t2">gelöscht</span>' : e.art === 'konstruktion' && e.vorhanden && e.aktion !== 'geloescht' ? `<button class="link" data-tat="oeffnen" data-wert="${h(e.teil)}">Öffnen</button>` : ''}</td>
        <td class="t2 klein">${h(e.inhalt)}</td></tr>`).join('')}</tbody></table></div>
        ${liste.length > MAX ? `<p class="klein t2" style="margin-top:8px">Die neuesten ${MAX} von ${liste.length}. Grenze die Suche ein oder lade alles als CSV.</p>` : ''}` : `<p>${filter.suche || filter.aktion || filter.art ? 'Dazu gibt es keinen Eintrag.' : 'Noch leer.'}</p>`}</section>`;
  }

  function csv() {
    const feld = (x) => `"${String(x ?? '').replace(/"/g, '""')}"`, kopf = ['Zeit', 'Aktion', 'Anzahl', 'Art', 'Name', 'Konstruktion', 'Details'].map(tr);
    const zeilen = passend().map((e) => [zeit(e.zeit), tr(AKTION[e.aktion] ?? e.aktion), e.anzahl, tr(ART[e.art] ?? e.art), e.name, e.art === 'konstruktion' ? '' : e.teilname ?? (e.teil ? tr('gelöscht') : ''), tr(e.inhalt)]);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\ufeff' + [kopf, ...zeilen].map((z) => z.map(feld).join(';')).join('\r\n')], { type: 'text/csv;charset=utf-8' }));
    a.download = `${tr('KupKon Protokoll')} ${new Date().toISOString().slice(0, 10)}.csv`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const werk = $('#werk');
  werk.addEventListener('input', (e) => {
    if (e.target.id !== 'psuche') return; f().suche = e.target.value; const p = e.target.selectionStart; zeichne(); const s = $('#psuche'); s.focus(); s.setSelectionRange(p, p);
  });
  werk.addEventListener('change', (e) => { if (e.target.id === 'paktion') { f().aktion = e.target.value; zeichne(); } else if (e.target.id === 'part') { f().art = e.target.value; zeichne(); } });
  return { seite, TATEN: { pneu: () => { S.protokoll = null; zeichne(); }, pcsv: csv } };
}
