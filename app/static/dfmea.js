// DFMEA: Vorschläge aus den Rechnungen, Bewertung und Maßnahmen durch den Anwender
import { GEBIET, SPRACHE, t as tr } from './i18n.js';

const SPALTEN = { folge: 'Fehlerfolge', ursache: 'Fehlerursache', vermeidung: 'Vermeidung', entdeckung: 'Entdeckung', massnahme: 'Maßnahme' };
const BUCHSTABE = SPRACHE === 'en' ? { B: 'S', A: 'O', E: 'D' } : { B: 'B', A: 'A', E: 'E' }; // Severity, Occurrence, Detection
// Name aus der Konstruktion bleibt, wie er ist; Texte der App werden übersetzt
const eigenerName = (r) => r.eigen || (r.fremd ? r.eigener_name : typeof r.ziel === 'number');
const KLASSE = { CC: 'CC, kritisch', SC: 'SC, signifikant', '': 'kein besonderes Merkmal' };

export function dfmea({ S, $, h, api, zahl, melde, sicher, zeichne, frage }) {
  let uhr, laufend = Promise.resolve();
  const d = () => S.dfmea;
  const ein = () => (d().eingaben ??= {});
  const zeileVon = (s) => d().zeilen.find((z) => z.schluessel === s);
  const neuId = () => `eigen:${Math.random().toString(36).slice(2, 12)}`;
  const vor = (x) => h(tr(x ?? ''));

  function laden() {
    const nr = S.teil.id;
    api(`teile/${nr}/dfmea`).then((x) => { if (S.teil?.id !== nr) return; S.dfmea = x; S.dfmeaVon = nr; if (S.bereich === 'dfmea') zeichne(); }, (e) => melde(e.message));
  }

  // Speichern nach einer kurzen Pause, die Antwort enthält die neu bewertete Tabelle
  function sichern(sofort) {
    clearTimeout(uhr); const nr = S.teil.id;
    uhr = setTimeout(() => { laufend = laufend.then(sicher(async () => { const x = await api(`teile/${nr}/dfmea`, 'PUT', ein()); if (S.teil?.id !== nr) return; S.dfmea = x; neuZeichnen(); })); }, sofort ? 0 : 350);
  }
  function neuZeichnen() { // Fokus und Cursor bleiben, wo sie waren
    const a = document.activeElement, merk = a?.closest('#werk') && a.dataset ? { sel: Object.entries(a.dataset).map(([k, v]) => `[data-${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}="${CSS.escape(v)}"]`).join(''), p: a.selectionStart } : null;
    if (S.bereich !== 'dfmea') return; zeichne();
    if (merk?.sel) { const n = $(`#werk ${merk.sel}`); if (n) { n.focus(); if (merk.p != null && n.setSelectionRange) n.setSelectionRange(merk.p, merk.p); } }
  }

  const wahl = (z, k) => {
    const eigen = z[`${k}_eigen`], v = z.vorschlag?.[k];
    return `<span class="note"><b translate="no">${BUCHSTABE[k]}</b><select class="note ${eigen ? '' : 'vorschlag'}" data-dw="${k}" data-ds="${h(z.schluessel)}" aria-label="${{ B: 'Bedeutung', A: 'Auftreten', E: 'Entdeckung' }[k]}" title="${h((z.grund?.[k] ?? []).map(tr).join(' '))}">
      ${z.eigen ? `<option value="" ${z[k] ? '' : 'selected'}>–</option>` : `<option value="" ${eigen ? '' : 'selected'}>${v ?? '–'} (Vorschlag)</option>`}
      ${Array.from({ length: 10 }, (_, i) => i + 1).map((n) => `<option value="${n}" ${eigen && z[k] === n ? 'selected' : ''}>${n}</option>`).join('')}</select></span>`;
  };
  // Texte: eigener Eintrag im Feld, sonst der Vorschlag als Platzhalter
  const feld = (z, k, zeilen = 2) => {
    const e = z.eigen ? z[k] : ein().zeilen?.[z.schluessel]?.[k];
    const v = z.eigen ? tr(SPALTEN[k]) : vorText(z, k);
    return `<textarea rows="${zeilen}" data-dt="${k}" data-ds="${h(z.schluessel)}" placeholder="${h(v ?? '')}" aria-label="${SPALTEN[k] ?? k}" translate="no">${h(e ?? '')}</textarea>`;
  };
  // Zeilen aus den Teilen einer Baugruppe: nur lesen, bearbeitet wird im Teil
  const lesen = (z, k) => { const eigen = z[k] && z[k] !== z.texte?.[k]; return `<span class="lesen ${eigen ? '' : 'vorschlag'}" translate="no">${h((eigen ? z[k] : vorText(z, k)) || '–')}</span>`; };
  const note = (z, k) => `<span class="note"><b translate="no">${BUCHSTABE[k]}</b><span class="${z[`${k}_eigen`] ? '' : 'vorschlag'}">${z[k] ?? '–'}</span></span>`;
  // Vorschlag in der Sprache der Oberfläche; Ursachen kommen als Liste, damit kein Übersetzungsmuster über „;“ greift
  const vorText = (z, k) => k === 'ursache' && z.ursache_teile ? z.ursache_teile.map(tr).join('; ') : tr(z.texte?.[k] ?? '');
  const ap = (x) => x ? `<span class="ap ${x}" title="${{ H: 'Hohe Priorität: Maßnahme nötig oder begründen', M: 'Mittlere Priorität: Maßnahme sollte festgelegt werden', L: 'Niedrige Priorität' }[x]}">${x}</span>` : '<span class="ap">–</span>';
  const gehe = (z) => z.ziel == null ? '' : String(z.ziel).startsWith('teil:') ? `data-tat="oeffnen" data-wert="${h(z.ziel.slice(5))}" data-ziel="dfmea"` : `data-tat="${['statik', 'dynamik'].includes(z.ziel) ? 'bereich' : 'rechnung'}" data-wert="${h(z.ziel)}"`;
  const elementHtml = (r) => (r.fremd ? `<span translate="no">${h(r.teilname)}</span>: ` : '') + (eigenerName(r) ? `<span translate="no">${h(r.fremd ? r.element_roh : r.element)}</span>` : `<span>${h(r.fremd ? r.element_roh : r.element)}</span>`);
  const elementText = (r) => (r.fremd ? `${r.teilname}: ` : '') + (eigenerName(r) ? (r.fremd ? r.element_roh : r.element) : tr(r.fremd ? r.element_roh : r.element));
  const merkmalHtml = (m) => (m.fremd ? `<span translate="no">${h(m.teilname)}</span>: ` : '') + (m.eigener_text ? `<span translate="no">${h(m.merkmal_roh)}</span>` : `<span>${h(m.fremd ? m.merkmal_roh : m.merkmal)}</span>`) + (m.rechnung ? ` <span class="t2" translate="no">(${h(m.rechnung)})</span>` : '');
  const merkmalText = (m) => (m.fremd ? `${m.teilname}: ` : '') + (m.eigener_text ? m.merkmal_roh : tr(m.fremd ? m.merkmal_roh : m.merkmal)) + (m.rechnung ? ` (${m.rechnung})` : '');
  const kennzahl = (n, w, k = '') => `<div class="${k}"><b>${w}</b><span class="klein t2">${n}</span></div>`;

  // Eine Zeile je Fehler: Priorität, Fehler mit Ursache, Bedeutung zum Wählen. Alles Übrige klappt auf.
  function fehlerZeile(r) {
    const auf = S.dfmeaOffen === r.schluessel, titel = r.eigen ? (r.fehlerart || tr('Neue Zeile')) : r.fehlerart;
    const unter = [elementText(r), r.ursache ? (r.ursache !== r.texte?.ursache ? r.ursache : vorText(r, 'ursache')) : ''].filter(Boolean).join(' · ');
    return `<div class="fz ${auf ? 'auf' : ''}">
      <span class="${r.B_eigen ? '' : 'vorl'}" title="${r.B_eigen ? '' : tr('vorläufig, die Bedeutung ist noch nicht bewertet')}">${ap(r.ap)}</span>
      <button class="ftext" data-tat="dauf" data-wert="${h(r.schluessel)}" aria-expanded="${auf}"><b ${r.eigen ? 'translate="no"' : ''}>${h(titel)}</b><span class="klein t2" translate="no">${h(unter)}</span></button>
      <span class="fb">${r.fremd ? note(r, 'B') : wahl(r, 'B')}</span>
      <span class="fae klein t2"><span translate="no">${BUCHSTABE.A}</span> <i class="${r.A_eigen ? '' : 'vorschlag'}">${r.A ?? '–'}</i> · <span translate="no">${BUCHSTABE.E}</span> <i class="${r.E_eigen ? '' : 'vorschlag'}">${r.E ?? '–'}</i>${r.massnahme ? ' · ✎' : ''}</span>
      <button class="mini fpfeil" data-tat="dauf" data-wert="${h(r.schluessel)}" aria-label="${auf ? 'Zuklappen' : 'Details'}">${auf ? '▴' : '▾'}</button></div>
      ${auf ? detail(r) : ''}`;
  }
  function detail(r) {
    const s = h(r.schluessel), lbl = (k, inhalt) => `<label>${SPALTEN[k]}${inhalt}</label>`;
    if (r.fremd) return `<div class="fdetail"><p class="klein"><button class="link" ${gehe(r)}>${elementHtml(r)}</button> · <span>Ändern im Teil</span></p>
      <div class="zwei">${['folge', 'ursache', 'vermeidung', 'entdeckung', 'massnahme'].map((k) => lbl(k, lesen(r, k))).join('')}</div>
      <p class="klein t2">${note(r, 'A')} ${note(r, 'E')}</p></div>`;
    return `<div class="fdetail">
      ${r.eigen ? `<div class="zwei"><label>Element<input data-dt="element" data-ds="${s}" value="${h(r.element)}" placeholder="${tr('Element')}" translate="no"></label><label>Fehlerart<input data-dt="fehlerart" data-ds="${s}" value="${h(r.fehlerart)}" placeholder="${tr('Fehlerart')}" translate="no"></label></div>`
        : `<p class="klein"><button class="link" ${gehe(r)}>${elementHtml(r)}</button>${r.auslastung != null ? ` · <span class="t2">Auslastung ${zahl(r.auslastung * 100, 0)} %</span>` : ''}</p>`}
      <div class="zwei">${lbl('folge', feld(r, 'folge'))}${lbl('ursache', feld(r, 'ursache'))}${lbl('vermeidung', feld(r, 'vermeidung'))}${lbl('entdeckung', feld(r, 'entdeckung'))}</div>
      <div class="reihe fwahl">${wahl(r, 'A')}${wahl(r, 'E')}<span class="klein t2">${h(['A', 'E'].flatMap((k) => r.grund?.[k] ?? []).map(tr).join(' '))}</span></div>
      <div class="zwei">${lbl('massnahme', feld(r, 'massnahme', 1))}<div class="zwei"><label>Wer<input data-dt="wer" data-ds="${s}" value="${h(r.wer ?? '')}" maxlength="80" translate="no"></label><label>Bis wann<input type="date" data-dt="bis" data-ds="${s}" value="${h(r.bis ?? '')}"></label></div></div>
      ${r.eigen ? `<button class="mini gefahr" data-tat="dzeileweg" data-wert="${s}">Zeile entfernen</button>` : ''}</div>`;
  }

  function seite() {
    if (!S.teil) return '<section class="glas blatt"><h1>DFMEA</h1><p>Öffne zuerst eine Konstruktion.</p></section>';
    if (!d() || S.dfmeaVon !== S.teil.id) { laden(); return '<section class="glas blatt"><div class="warten"></div></section>'; }
    const x = d(), k = x.eingaben?.kopf ?? {}, z = x.zahlen, merkmale = x.merkmale.filter((m) => !m.annahme), annahmen = x.merkmale.filter((m) => m.annahme);
    const gruppen = [['H', 'Hohe Priorität', 'kh'], ['M', 'Mittlere Priorität', 'km'], ['L', 'Niedrige Priorität', 'kl'], [null, 'Ohne Priorität', '']].map(([ap_, n, c]) => [ap_, n, c, x.zeilen.filter((r) => r.ap === ap_)]).filter((g) => g[3].length);
    return `<section class="glas blatt"><div class="reihe aus"><h1>DFMEA</h1><span class="reihe"><button class="mini" data-tat="dzeile">+ Eigene Zeile</button><button class="mini" data-tat="dcsv" ${x.zeilen.length ? '' : 'disabled'}>Als CSV</button><button class="mini" data-tat="dneu">Aktualisieren</button></span></div>
      <div class="dsumme"><span class="kh"><b>${z.H}</b> hoch</span><span class="km"><b>${z.M}</b> mittel</span><span class="kl"><b>${z.L}</b> niedrig</span>${z.offen_b ? `<span class="koffen"><b>${z.offen_b}</b> noch zu bewerten</span>` : '<span class="kl">✓ alles bewertet</span>'}<span><b>${z.merkmale}</b> besondere Merkmale</span></div>
      <p class="klein t2">Die App findet die Fehler in deinen Rechnungen und schlägt Bewertungen vor (kursiv). Du wählst je Zeile nur die <b>Bedeutung ${BUCHSTABE.B}</b> von 1 bis 10. Ein Klick auf eine Zeile zeigt Folge, Ursache und Maßnahme.</p>
      ${S.teil.art === 'baugruppe' ? '<p class="hinweis klein">Zeilen der Teile stehen mit ihrem Namen davor und werden im Teil bewertet.</p>' : ''}</section>
    <section class="glas blatt">${x.zeilen.length ? gruppen.map(([ap_, n, c, liste]) => {
      const zu = ap_ === 'L' && !S.dfmeaNiedrig && liste.every((r) => r.schluessel !== S.dfmeaOffen);
      return `<div class="fgruppe"><h2 class="${c}">${n} <span class="t2">${liste.length}</span>${ap_ === 'L' ? `<button class="mini" data-tat="dniedrig">${zu ? 'Anzeigen' : 'Ausblenden'}</button>` : ''}</h2>
        ${zu ? '' : `<div class="fkopfzeile klein t2"><span></span><span>Fehler und Ursache</span><span>Bedeutung ${BUCHSTABE.B}</span><span>${BUCHSTABE.A}, ${BUCHSTABE.E}</span><span></span></div>${liste.map(fehlerZeile).join('')}`}</div>`;
    }).join('') : '<p>Noch keine Zeilen. Rechne die Statik oder lege im Rechner eine Berechnung mit Nachweis an, dann füllt sich die Liste von selbst.</p>'}</section>
    <section class="glas blatt"><div class="reihe aus"><h2>Besondere Merkmale</h2><button class="mini" data-tat="dmerkmal">+ Eigenes Merkmal</button></div>
      ${merkmale.length ? `<div class="breit"><table class="dmerk"><thead><tr><th>Merkmal</th><th>Jetzt</th><th>Grenze</th><th>Klasse</th><th></th></tr></thead><tbody>${merkmale.map((m) => m.eigen ? `<tr>
        <td><input data-dm="merkmal" data-ds="${h(m.schluessel)}" value="${h(m.merkmal)}" placeholder="${tr('Merkmal')}" aria-label="${tr('Merkmal')}" translate="no"></td><td><input data-dm="wert" data-ds="${h(m.schluessel)}" value="${h(m.wert)}" placeholder="${tr('Wert')}" aria-label="${tr('Wert')}" translate="no"></td><td><input data-dm="grenze" data-ds="${h(m.schluessel)}" value="${h(m.grenze)}" placeholder="${tr('Grenze')}" aria-label="${tr('Grenze')}" translate="no"></td>
        <td><select data-dm="klasse" data-ds="${h(m.schluessel)}" aria-label="Klasse">${Object.entries(KLASSE).map(([w, n]) => `<option value="${w}" ${w === m.klasse ? 'selected' : ''}>${n}</option>`).join('')}</select></td><td><button class="weg" data-tat="dmerkmalweg" data-wert="${h(m.schluessel)}" aria-label="Merkmal entfernen">✕</button></td></tr>`
        : m.fremd ? `<tr><td>${merkmalHtml(m)}</td><td class="zahl">${h(m.wert)}</td><td>${h(m.grenze)}</td><td>${m.klasse ? KLASSE[m.klasse] : 'kein besonderes Merkmal'}</td><td></td></tr>`
        : `<tr><td>${merkmalHtml(m)}</td><td class="zahl">${h(m.wert)}</td><td>${h(m.grenze)}</td>
        <td><select class="${x.eingaben?.merkmale?.[m.schluessel] ? '' : 'vorschlag'}" data-dk="${h(m.schluessel)}" aria-label="Klasse"><option value="" ${x.eingaben?.merkmale?.[m.schluessel] ? '' : 'selected'}>${m.vorschlag ? `${m.vorschlag} (Vorschlag)` : 'kein (Vorschlag)'}</option>${Object.entries(KLASSE).map(([w, n]) => `<option value="${w || '-'}" ${x.eingaben?.merkmale?.[m.schluessel] === (w || '-') ? 'selected' : ''}>${n}</option>`).join('')}</select></td><td></td></tr>`).join('')}</tbody></table></div>
        <p class="klein t2">Auf der Zeichnung kennzeichnen und in der Prüfung erfassen.</p>` : '<p class="t2">Noch keine.</p>'}</section>
    <section class="glas blatt dmehr">
      <details><summary>Angaben zur DFMEA${k.funktion ? `: <span translate="no">${h(k.funktion)}</span>` : ''}</summary><div class="drei">${[['funktion', 'Funktion der Konstruktion', 'Wozu dient das Teil?'], ['team', 'Team', 'Wer hat bewertet?'], ['verantwortlich', 'Verantwortlich', 'Name']].map(([n, l, p]) => `<label>${l}<input data-dkopf="${n}" value="${h(k[n] ?? '')}" placeholder="${h(tr(p))}" maxlength="300" translate="no"></label>`).join('')}</div></details>
      ${annahmen.length ? `<details><summary>Annahmen, die gelten müssen <span class="t2">${annahmen.length}</span></summary><p class="klein t2">Lasten mit starkem Einfluss. Wird eine davon im Betrieb überschritten, gilt die Bewertung nicht mehr.</p><ul>${annahmen.map((m) => `<li>${merkmalHtml(m)}: <b>${h(m.wert)}</b></li>`).join('')}</ul></details>` : ''}
      <details><summary>So schlägt die App vor</summary><ul class="klein">
      <li><b>Auftreten (A)</b> aus der Auslastung: über 150 % 10, über 100 % 9, über 90 % 6, über 70 % 4, über 50 % 3, sonst 2. Nicht nachgewiesen 8. Je einen Punkt mehr für Richtwerte beim Werkstoff, ein Modell aus Scan oder Foto und netzabhängige Spannung. Ohne Versuch nie besser als 2.</li>
      <li><b>Entdeckung (E)</b> aus der Nachweisart: Formel nach Norm oder FEM mit zwei Netzen 5, eigenes Rechenblatt oder netzabhängige FEM 6, nicht bewertbare Ecke 8, nicht gerechnet 9. Mit einem Versuch am Bauteil trag einen kleineren Wert selbst ein.</li>
      <li><b>Ursachen</b>: die Eingaben, auf die der Nachweis am stärksten reagiert. Bei Maßen steht die Grenze dabei, ab der der Nachweis nicht mehr erfüllt ist.</li>
      <li>Besondere Merkmale: Vorschlag CC bei Bedeutung 9 bis 10, SC bei Bedeutung 5 bis 8 und Auftreten ab 4. Aufgabenpriorität nach AIAG-VDA.</li></ul></details></section>`;
  }

  function csv() {
    const x = d(), feld = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`, txt = (r, k) => (r.eigen ? r[k] : r[k] !== r.texte?.[k] ? r[k] : '') || vorText(r, k);
    const kopf = ['AP', 'Element', 'Funktion', 'Fehlerfolge', BUCHSTABE.B, 'Fehlerart', 'Fehlerursache', 'Vermeidung', BUCHSTABE.A, 'Entdeckung', BUCHSTABE.E, 'Maßnahme', 'Wer', 'Bis wann', 'Bewertet'].map((x) => x.length > 1 ? tr(x) : x);
    const zeilen = x.zeilen.map((r) => [r.ap ?? '', elementText(r), tr(r.funktion), txt(r, 'folge'), r.B, tr(r.fehlerart), txt(r, 'ursache'), txt(r, 'vermeidung'), r.A, txt(r, 'entdeckung'), r.E, txt(r, 'massnahme'), r.wer ?? '', r.bis ?? '', tr(r.B_eigen ? 'ja' : 'Vorschlag')]);
    const merk = [[], [tr('Besondere Merkmale')], ['Merkmal', 'Jetzt', 'Grenze', 'Klasse'].map(tr), ...x.merkmale.filter((m) => !m.annahme).map((m) => [merkmalText(m), tr(m.wert), tr(m.grenze), m.klasse])];
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\ufeff' + [[`DFMEA ${S.teil.name}`, new Date().toLocaleDateString(GEBIET)], kopf, ...zeilen, ...merk].map((z) => z.map(feld).join(';')).join('\r\n')], { type: 'text/csv;charset=utf-8' }));
    a.download = `DFMEA ${S.teil.name.replace(/[\\/:*?"<>|]/g, '_')} ${new Date().toISOString().slice(0, 10)}.csv`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const werk = $('#werk');
  werk.addEventListener('change', (e) => {
    if (S.bereich !== 'dfmea' || !d()) return;
    const t = e.target, ds = t.dataset, w = t.value.trim(), e2 = ein();
    if (ds.dkopf) { e2.kopf = { ...e2.kopf, [ds.dkopf]: w }; return sichern(); }
    if (ds.dk) { e2.merkmale = { ...e2.merkmale }; if (w) e2.merkmale[ds.dk] = w; else delete e2.merkmale[ds.dk]; return sichern(true); }
    if (ds.dm) { const m = e2.eigene_merkmale.find((x) => x.schluessel === ds.ds); if (m) m[ds.dm] = w; return sichern(ds.dm === 'klasse'); }
    const k = ds.dw ?? ds.dt; if (!k) return;
    const r = zeileVon(ds.ds), wert = ds.dw ? (w ? +w : null) : w;
    if (r?.eigen) { const x = e2.eigene.find((y) => y.schluessel === ds.ds); x[k] = wert; if (wert === null || wert === '') delete x[k]; }
    else { e2.zeilen = { ...e2.zeilen }; const z = { ...e2.zeilen[ds.ds] }; if (wert === null || wert === '') delete z[k]; else z[k] = wert; if (Object.keys(z).length) e2.zeilen[ds.ds] = z; else delete e2.zeilen[ds.ds]; }
    sichern(!!ds.dw);
  });

  const TATEN = {
    dneu: () => { S.dfmea = null; zeichne(); },
    dauf: (w) => { S.dfmeaOffen = S.dfmeaOffen === w ? null : w; zeichne(); },
    dniedrig: () => { S.dfmeaNiedrig = !S.dfmeaNiedrig; zeichne(); },
    dcsv: csv,
    dzeile: () => { const e = ein(), s = neuId(); e.eigene = [...(e.eigene ?? []), { schluessel: s, element: S.teil.name.slice(0, 120) }]; S.dfmeaOffen = s; sichern(true); },
    dzeileweg: sicher(async (w) => { const e = ein(), z = zeileVon(w); if ((z?.fehlerart || z?.ursache) && !await frage('Zeile entfernen?', 'Die eigene Zeile mit ihren Bewertungen geht verloren.', 'Entfernen')) return; e.eigene = e.eigene.filter((x) => x.schluessel !== w); sichern(true); }),
    dmerkmal: () => { const e = ein(); e.eigene_merkmale = [...(e.eigene_merkmale ?? []), { schluessel: neuId(), merkmal: '', wert: '', grenze: '', klasse: 'SC' }]; sichern(true); },
    dmerkmalweg: (w) => { const e = ein(); e.eigene_merkmale = e.eigene_merkmale.filter((x) => x.schluessel !== w); sichern(true); },
  };
  return { seite, TATEN, vergessen: () => { S.dfmea = null; } };
}
