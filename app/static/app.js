// Oberfläche: Konstruktionen, Werkstoff, Lager und Lasten, Ergebnis
import { Buehne, SKALEN } from './buehne.js';
import { rechner, STAND } from './rechner.js';
import { werkstoffe } from './werkstoffe.js';
import { vorbereiten } from './vorbereiten.js';
import { dynamik } from './dynamik.js';
import { historie } from './historie.js';
import { admin } from './admin.js';
import { dfmea } from './dfmea.js';
import { SPRACHE, englisch, laden as spracheLaden, uebersetzen, t as tr } from './i18n.js';
import { einrichten as auswahlEinrichten, schliessen as auswahlZu } from './auswahl.js';

// Jeder neue Inhalt: erst übersetzen, dann Auswahllisten einrichten
await spracheLaden();
const beobachter = new MutationObserver((liste) => { for (const m of liste) { if (m.target.closest?.('#lineal,#kreuz,#marken')) continue; for (const n of m.addedNodes) { uebersetzen(n); auswahlEinrichten(n); } } });
uebersetzen(document.body); beobachter.observe(document.body, { childList: true, subtree: true });

const $ = (s, o = document) => o.querySelector(s);
const $$ = (s, o = document) => [...o.querySelectorAll(s)];
const h = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const zahl = (x, n = 1) => x.toLocaleString('de-DE', { maximumFractionDigits: n, minimumFractionDigits: 0 });
const stellen3 = (x) => x.toLocaleString('de-DE', { maximumSignificantDigits: 3 });
const lies = (t, still) => { // deutsche Schreibweise: 210.000 ist zweihundertzehntausend, 0.5 und 7.85 gehen trotzdem
  if (SPRACHE === 'en') { const s = String(t).trim().replace(/[\s,]/g, '').replace('−', '-'); return s && /^-?(\d+\.?\d*|\.\d+)$/.test(s) ? Number(s) : NaN; }
  const s = String(t).trim().replace(/\s/g, '').replace('−', '-');
  if (s.includes(',')) return /^-?[\d.]*,\d*$/.test(s) ? Number(s.replace(/\./g, '').replace(',', '.')) : NaN;
  if (!/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(s)) return s ? Number(s) : NaN;
  const z = Number(s.replace(/\./g, '')); if (!still) melde(`„${t}“ als ${zahl(z)} gelesen. Für Nachkommastellen nimm das Komma.`, true); return z;
};
const ACHSEN = { '+X': [1, 0, 0], '-X': [-1, 0, 0], '+Y': [0, 1, 0], '-Y': [0, -1, 0], '+Z': [0, 0, 1], '-Z': [0, 0, -1] };
const LAGER = {
  fest: ['Fest', 'Geschweißt oder satt verschraubt. Die Fläche bewegt sich gar nicht.'],
  gleitend: ['Gleitend', 'Liegt an und kann rutschen. Abheben wird nicht berücksichtigt, die Fläche hält auch auf Zug.'],
  bohrung: ['Bolzen', 'Bohrung sitzt auf einem Bolzen und kann sich um ihn drehen.'] };
const LASTEN = {
  kraft: ['Kraft', ''],
  druck: ['Druck', 'Wirkt überall senkrecht auf die Flächen, zum Beispiel Wasserdruck.'],
  moment: ['Moment', 'Verdreht die Flächen um ihren Schwerpunkt.'],
  gewicht: ['Eigengewicht', 'Das Teil belastet sich selbst durch die Schwerkraft.'],
  traegheit: ['Beschleunigung', 'Das Teil wird mitbeschleunigt, zum Beispiel auf einem Schlitten oder beim Bremsen. Seine eigene Masse drückt dagegen. Aufgespannte Massen als eigene Kraft ansetzen.'] };
const KOERPER = ['gewicht', 'traegheit'];
const WO = {
  flaeche: ['Auf der ganzen Fläche', 'Verteilt sich gleichmäßig auf die gewählten Flächen. <b>Klick jetzt die Flächen im Modell an.</b> Doppelklick wählt alle gleichen Bohrungen.'],
  punkt: ['An einer genauen Stelle', '<b>Klick die Stelle im Modell an</b> oder tipp die Koordinaten ein. Die Kraft verteilt sich auf eine kleine runde Druckstelle, denn auf einem einzelnen Punkt wäre die Spannung unendlich.'],
  abseits: ['Abseits, über Hebelarm', 'Die Kraft greift neben dem Teil an, zum Beispiel an einem Werkzeug. Tipp ihre Koordinaten ein und <b>klick die Fläche an, über die sie ins Teil geht.</b> Das Moment rechnet das Programm mit.'] };
const FEIN = { schnell: 'Schnell', normal: 'Normal', fein: 'Fein' };

const S = { bereich: 'teil', teile: [], werkstoffe: [], beispiele: {}, teil: null, aktiv: null, ansicht: 'modell', skala: 'bunt', bisMax: false, staerke: 1 };
const farbe = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

async function api(weg, art = 'GET', koerper) {
  const a = { method: art };
  if (koerper instanceof FormData) a.body = koerper;
  else if (koerper) { a.body = JSON.stringify(koerper); a.headers = { 'Content-Type': 'application/json' }; }
  let r;
  try { r = await fetch(`api/${weg}`, a); } catch { throw Error('Der Server antwortet nicht. Läuft der Container?'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(Array.isArray(j.detail) ? 'Eingabe prüfen: ' + j.detail.map((d) => d.msg.replace('Value error, ', '')).join(' ') : j.detail ?? `Fehler ${r.status}`);
  return j;
}
let meldeuhr;
function melde(text, gut) { const m = $('#meldung'); m.textContent = text; m.classList.toggle('gut', !!gut); clearTimeout(meldeuhr); meldeuhr = setTimeout(() => { m.textContent = ''; }, 9000); }
$('#meldung').onclick = () => { $('#meldung').textContent = ''; };
const sicher = (f) => async (...a) => { try { return await f(...a); } catch (e) { console.error(e); melde(e.message); } };

// Rückfrage im Fenster der App. Esc und „Abbrechen“ heißen nein.
function frage(titel, text, ja = 'Löschen') {
  const d = $('#frage'); d.innerHTML = `<form method="dialog"><h1 id="fragetitel">${h(titel)}</h1><p class="t2">${h(text)}</p><div class="reihe" style="justify-content:flex-end;margin-top:18px"><button value="" autofocus>Abbrechen</button><button value="ja" class="gefahr">${h(ja)}</button></div></form>`;
  d.returnValue = ''; d.showModal(); return new Promise((r) => d.addEventListener('close', () => r(d.returnValue === 'ja'), { once: true }));
}

// ---------------------------------------------------------------- Bühne
const infoFlaeche = (nr) => S.teil?.anzeige?.flaechen.find((f) => f.nr === nr);
function flaechenText(f) {
  const a = f.flaeche >= 1000 ? `${zahl(f.flaeche / 100)} cm²` : `${zahl(f.flaeche)} mm²`;
  return ({ ebene: 'Ebene Fläche', bohrung: `Bohrung Ø ${zahl(2 * (f.radius ?? 0), 2)}`, zapfen: `Zapfen Ø ${zahl(2 * (f.radius ?? 0), 2)}`,
    innenradius: `Innenradius R${zahl(f.radius ?? 0, 2)}`, aussenradius: `Außenradius R${zahl(f.radius ?? 0, 2)}`, freiform: 'Gewölbte Fläche' })[f.art] + `, ${a}`;
}
function tipp(html, e) {
  const t = $('#tipp'); t.hidden = !html; if (!html) return;
  t.innerHTML = html; t.style.left = `${Math.min(e.clientX + 16, innerWidth - t.offsetWidth - 8)}px`; t.style.top = `${Math.min(e.clientY + 16, innerHeight - t.offsetHeight - 8)}px`;
}
const aktivesStueck = () => S.aktiv && S.teil?.fall[S.aktiv.liste][S.aktiv.i];
const buehne = new Buehne($('#buehne canvas'), $('#marken'), {
  ueber: (nr, e, o) => !S.teil?.anzeige && S.teil?.ansicht ? tipp(nr != null && (() => { const x = S.teil.ansicht.teile.find((t) => t.nr === nr); return x && `<b translate="no">${h(x.name)}</b>${x.anzahl > 1 ? ` · ${x.anzahl} Stück` : ''}`; })(), e) : S.bereich === 'vorbereiten' ? tipp(o && `X ${zahl(o.x)} &nbsp;Y ${zahl(o.y)} &nbsp;Z ${zahl(o.z)} mm`, e) : tipp(nr != null && `${h(flaechenText(infoFlaeche(nr)))}<br>X ${zahl(o.x)} &nbsp;Y ${zahl(o.y)} &nbsp;Z ${zahl(o.z)} mm`, e),
  wert: (w, e) => tipp(w && (S.bereich === 'dynamik' ? DY.tipp(w) : `<b>${zahl(w.auslastung * 100, 0)} % ausgelastet</b><br>Spannung ${stellen3(w.spannung)} MPa<br>Verschiebung ${stellen3(w.weg)} mm${w.zone ? '<br>Rechnerische Spitze, Wert unsicher' : ''}`), e),
  gemalt: sicher(async (dreiecke) => { // Pinselstrich wird eine eigene Fläche und gehört zum offenen Lager oder zur offenen Last
    const x = aktivesStueck(); if (!x || !dreiecke.length) return modellFaerben(); const a = await api(`teile/${S.teil.id}/pinsel`, 'POST', { dreiecke });
    S.teil.anzeige = a.anzeige; buehne.flaechenTauschen(felder(await binaer('anzeige'), a.anzeige)); const da = new Set(a.anzeige.flaechen.map((f) => f.nr));
    for (const l of [...S.teil.fall.lager, ...S.teil.fall.lasten]) l.flaechen = l.flaechen.filter((n) => da.has(n)); x.flaechen = [...x.flaechen, a.nr]; geaendert();
  }),
  klick: (nr, ort) => {
    if (S.bereich === 'vorbereiten') return VB.klick(ort);
    if (!S.teil?.anzeige && S.teil?.ansicht) { S.ansichtNr = S.ansichtNr === nr ? null : nr; return zeichne(); } // Teil der Gesamtansicht wählen
    const x = aktivesStueck();
    if (S.bereich !== 'statik') return;
    if (!x || KOERPER.includes(x.art)) return melde('Wähle links zuerst ein Lager oder eine Last, dann die Fläche.');
    if (x.wo === 'punkt') { x.ort = ort.map((a) => Math.round(a * 10) / 10); return geaendert(); }
    if (x.art === 'bohrung' && !infoFlaeche(nr).achse) return melde('„Bolzen“ geht nur an runden Flächen.');
    x.flaechen = x.flaechen.includes(nr) ? x.flaechen.filter((n) => n !== nr) : [...x.flaechen, nr]; geaendert();
  },
  doppelt: (nr) => { // alle gleichen Bohrungen auf einmal
    const x = aktivesStueck(), f = infoFlaeche(nr);
    if (S.bereich !== 'statik' || !x || KOERPER.includes(x.art) || x.wo === 'punkt' || !f.radius) return;
    const gleich = S.teil.anzeige.flaechen.filter((g) => g.art === f.art && Math.abs(g.radius - f.radius) < 1e-3).map((g) => g.nr);
    x.flaechen = [...new Set([...x.flaechen, ...gleich])]; geaendert();
  },
});
$('#einpassen').onclick = () => buehne.einpassen();
// ---- Sprache und Zahnrad oben rechts
const FLAGGE = { de: '<svg viewBox="0 0 5 3" aria-hidden="true"><path fill="#000" d="M0 0h5v1H0z"/><path fill="#d00" d="M0 1h5v1H0z"/><path fill="#ffce00" d="M0 2h5v1H0z"/></svg>', en: '<svg viewBox="0 0 60 30" aria-hidden="true"><clipPath id="gb"><path d="M0 0v30h60V0z"/></clipPath><g clip-path="url(#gb)"><path d="M0 0v30h60V0z" fill="#012169"/><path d="M0 0l60 30m0-30L0 30" stroke="#fff" stroke-width="6"/><path d="M0 0l60 30m0-30L0 30" stroke="#C8102E" stroke-width="4"/><path d="M30 0v30M0 15h60" stroke="#fff" stroke-width="10"/><path d="M30 0v30M0 15h60" stroke="#C8102E" stroke-width="6"/></g></svg>' };
const SPRACHEN = { de: 'Deutsch', en: 'English' }, km = $('#kopfmenue');
$('#sprachknopf').innerHTML = `${FLAGGE[SPRACHE]}<span translate="no">${SPRACHE.toUpperCase()}</span><svg class="pfeil" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>`;
$('#sprachknopf').setAttribute('aria-label', SPRACHE === 'en' ? 'Language: English' : 'Sprache: Deutsch');
function kopfmenue(knopf, inhalt) {
  if (km.matches(':popover-open') && km.dataset.von === knopf.id) return km.hidePopover();
  auswahlZu(); km.dataset.von = knopf.id; km.innerHTML = inhalt; km.showPopover(); const r = knopf.getBoundingClientRect();
  Object.assign(km.style, { top: `${r.bottom + 8}px`, right: `${innerWidth - r.right}px`, left: 'auto', bottom: 'auto', maxHeight: 'none', minWidth: '190px' }); knopf.setAttribute('aria-expanded', 'true'); km.querySelector('[role^=menuitem]')?.focus();
}
km.addEventListener('toggle', (e) => { if (e.newState === 'closed') for (const k of $$('#sprachknopf,#zahnrad')) k.setAttribute('aria-expanded', 'false'); });
$('#sprachknopf').onclick = (e) => kopfmenue(e.currentTarget, Object.entries(SPRACHEN).map(([k, n]) => `<button role="menuitemradio" aria-checked="${k === SPRACHE}" data-sprache="${k}" translate="no">${FLAGGE[k]}<span>${n}</span>${k === SPRACHE ? '<svg class="haken" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>' : ''}</button>`).join(''));
$('#zahnrad').onclick = (e) => kopfmenue(e.currentTarget, '<button role="menuitem" data-bereich="admin"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12h6M9 15.5h4M9 8.5h6"/></svg><span>Administration</span></button><button role="menuitem" data-bereich="ueber"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg><span>Über</span></button>' + (S.appimage ? '<button role="menuitem" data-tat="beenden"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/></svg><span>KupKon beenden</span></button>' : ''));
km.addEventListener('click', (e) => {
  const s = e.target.closest('[data-sprache]');
  if (s) { km.hidePopover(); if (s.dataset.sprache !== SPRACHE) { localStorage.sprache = s.dataset.sprache; location.reload(); } }
  if (e.target.closest('[data-bereich]')) km.hidePopover();
});
km.addEventListener('keydown', (e) => { const p = [...km.querySelectorAll('[role^=menuitem]')], i = p.indexOf(document.activeElement); if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); p[(i + (e.key === 'ArrowDown' ? 1 : p.length - 1)) % p.length]?.focus(); } });

buehne.kreuz = $('#kreuz'); buehne.lineal = $('#lineal'); buehne.skalaAn = localStorage.skala !== 'aus';
$('#skalaknopf').onclick = () => { buehne.skalaAn = !buehne.skalaAn; localStorage.skala = buehne.skalaAn ? 'an' : 'aus'; $('#skalaknopf').classList.toggle('an', buehne.skalaAn); buehne.male(); };
$('#skalaknopf').classList.toggle('an', buehne.skalaAn);
$('#kreuz').onpointerdown = (e) => { // nächstes Achsenende, denn das Kreuz wird laufend neu gezeichnet
  const r = e.currentTarget.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * 100 - 50, y = (e.clientY - r.top) / r.height * 100 - 50;
  const n = buehne.kreuzEnden.map((t) => [Math.hypot(t.x - x, t.y - y) - t.z * 4, t]).sort((a, b) => a[0] - b[0])[0]; if (n[0] < 20) buehne.blickAus(`${n[1].s > 0 ? '+' : '-'}${n[1].n}`);
};

// ---- Schnitt: Balken nach unten ziehen schneidet von der zugewandten Seite her
function schnittZeichnen() {
  const s = buehne.schnitt, p = $('#schnitt'), sichtbar = s.an && ['statik', 'dynamik'].includes(S.bereich) && !!S.teil?.anzeige; p.hidden = !sichtbar; $('#schnittknopf').classList.toggle('an', s.an); if (!sichtbar) return;
  p.style.right = innerWidth > 1100 && (S.bereich === 'dynamik' ? S.teil.dynamik : S.teil.ergebnis) ? '354px' : '12px'; const { min, max } = buehne.kasten, tief = s.oben ? 1 - s.anteil : s.anteil;
  p.innerHTML = `<b>Schnitt</b><div class="reihe achsen">${['x', 'y', 'z'].map((a) => `<button class="mini ${a === s.achse ? 'an' : ''}" data-schnittachse="${a}" aria-label="Schnitt quer zu ${a.toUpperCase()}">${a.toUpperCase()}</button>`).join('')}</div>
    <div class="schacht"><i style="height:${tief * 100}%"></i><div class="griff" style="top:${tief * 100}%" role="slider" tabindex="0" aria-label="Schnitttiefe" aria-orientation="vertical" aria-valuemin="${min[s.achse].toFixed(1)}" aria-valuemax="${max[s.achse].toFixed(1)}" aria-valuenow="${buehne.schnittLage().toFixed(1)}"></div></div>
    <label class="klein">${s.achse.toUpperCase()} in mm<input inputmode="decimal" id="schnittmass" value="${zahl(buehne.schnittLage(), 1)}"></label><button class="mini" id="schnittseite" title="Die andere Hälfte zeigen">Umdrehen</button>
    ${S.bereich === 'statik' && S.ansicht === 'ergebnis' && !buehne.feld?.tet ? '<span class="klein t2">Neu berechnen zeigt die Spannung im Inneren.</span>' : ''}`;
}
const schnittTiefe = (t) => { const s = buehne.schnitt, w = Math.min(0.999, Math.max(0.001, t)); buehne.schnittSetzen({ anteil: s.oben ? 1 - w : w }); const p = $('#schnitt'), y = `${w * 100}%`; $('.griff', p).style.top = y; $('.schacht i', p).style.height = y; $('.griff', p).setAttribute('aria-valuenow', buehne.schnittLage().toFixed(1)); $('#schnittmass').value = SPRACHE === 'en' ? englisch(zahl(buehne.schnittLage(), 1)) : zahl(buehne.schnittLage(), 1); };
// Weggeschnitten wird die Seite, auf der die Kamera steht, sonst sieht man die Schnittfläche nicht
const schnittAchse = (achse) => { const oben = buehne.kamera.position[achse] >= buehne.mitte[achse]; buehne.schnittSetzen({ an: true, achse, oben, anteil: oben ? 0.6 : 0.4 }); schnittZeichnen(); };
$('#schnittknopf').onclick = () => { if (buehne.schnitt.an) { buehne.schnittSetzen({ an: false }); schnittZeichnen(); } else schnittAchse(buehne.schnitt.achse); };
$('#schnitt').addEventListener('click', (e) => { const a = e.target.dataset.schnittachse; if (a) schnittAchse(a); else if (e.target.id === 'schnittseite') { buehne.schnittSetzen({ oben: !buehne.schnitt.oben }); schnittZeichnen(); } });
$('#schnitt').addEventListener('change', (e) => { if (e.target.id !== 'schnittmass') return; const z = lies(e.target.value, true), s = buehne.schnitt, a = buehne.kasten.min[s.achse], b = buehne.kasten.max[s.achse]; if (Number.isFinite(z)) schnittTiefe(s.oben ? (b - z) / (b - a) : (z - a) / (b - a)); else schnittZeichnen(); });
$('#schnitt').addEventListener('pointerdown', (e) => {
  const schacht = e.target.closest('.schacht'); if (!schacht) return; e.preventDefault(); $('.griff', schacht).focus(); const r = schacht.getBoundingClientRect(), zieh = (ev) => schnittTiefe((ev.clientY - r.top) / r.height); zieh(e);
  const ende = () => { removeEventListener('pointermove', zieh); removeEventListener('pointerup', ende); removeEventListener('pointercancel', ende); }; addEventListener('pointermove', zieh); addEventListener('pointerup', ende); addEventListener('pointercancel', ende);
});
$('#schnitt').addEventListener('keydown', (e) => { const d = { ArrowDown: 0.01, ArrowUp: -0.01, PageDown: 0.1, PageUp: -0.1 }[e.key]; if (!d || !e.target.matches('.griff')) return; e.preventDefault(); const s = buehne.schnitt; schnittTiefe((s.oben ? 1 - s.anteil : s.anteil) + d); });
buehne.heimMelden = (da) => { $('#einpassen').disabled = da; };

function felder(puffer, kopf) {
  return Object.fromEntries(Object.entries(kopf.felder).map(([k, [ort, n, t]]) => [k, new (t === 'u' ? Uint32Array : Float32Array)(puffer, ort, n)]));
}
const binaer = async (datei) => { const r = await fetch(`api/teile/${S.teil.id}/${datei}.bin`); if (!r.ok) throw Error('Die 3D-Daten fehlen.'); return r.arrayBuffer(); };

function modellFaerben() {
  if (!S.teil?.anzeige && S.teil?.ansicht) return buehne.faerben((n) => (n === S.ansichtNr ? '#9a6bff' : null));
  if (!S.teil?.anzeige) return;
  const { lager, lasten } = S.teil.fall, karte = new Map(), statik = ['statik', 'dynamik'].includes(S.bereich);
  if (statik) { lasten.forEach((l) => l.wo !== 'punkt' && l.flaechen.forEach((n) => karte.set(n, farbe('--c2')))); lager.forEach((l) => l.flaechen.forEach((n) => karte.set(n, farbe('--c1')))); }
  if (S.bereich === 'statik' && S.koerperAn != null && S.teil.anzeige.koerper_liste) {
    const welche = String(S.koerperAn).split('-').map(Number);
    S.teil.anzeige.koerper_liste.filter((k) => welche.includes(k.nr)).forEach((k, i) => k.flaechen.forEach((n) => karte.set(n, i ? '#2fbf9b' : '#9a6bff')));
  }
  const x = S.bereich === 'statik' && aktivesStueck();
  if (x && x.wo !== 'punkt') x.flaechen.forEach((n) => karte.set(n, S.aktiv.liste === 'lager' ? '#12a5ff' : '#ff8c2e'));
  buehne.faerben((nr) => karte.get(nr) ?? null);
  const z = [], o = farbe('--c2');
  if (S.bereich === 'dynamik' ? !DY.zeigt() : statik && S.ansicht === 'modell') for (const l of lasten) {
    const r = Math.sign(l.kraft_N || l.moment_Nm || 1);
    if (KOERPER.includes(l.art)) { z.push({ art: 'pfeil', ort: buehne.mitte.toArray(), richtung: l.richtung, farbe: farbe('--rest') }); continue; }
    if (l.art === 'kraft' && l.wo === 'punkt') {
      const n = buehne.naechster(l.ort); z.push({ art: 'pfeil', ort: n.ort, richtung: (l.richtung === 'senkrecht' ? n.normale.map((a) => -a) : l.richtung).map((a) => a * r), farbe: o, fleck: l.fleck, normale: n.normale }); continue;
    }
    if (l.art === 'kraft' && l.wo === 'abseits') {
      z.push({ art: 'pfeil', ort: l.ort, richtung: l.richtung.map((a) => a * r), farbe: o }, ...l.flaechen.map(infoFlaeche).filter(Boolean).map((f) => ({ art: 'hebel', ort: l.ort, bis: f.mitte, farbe: o }))); continue;
    }
    for (const nr of l.flaechen) {
      const f = infoFlaeche(nr); if (!f) continue;
      if (l.art === 'moment') z.push({ art: 'dreh', ort: f.mitte, richtung: l.achse.map((a) => a * r), farbe: o });
      else if (l.art === 'druck' || l.richtung === 'senkrecht') { if (f.normale) z.push({ art: 'pfeil', ort: f.mitte, richtung: f.normale.map((a) => -a * (l.art === 'druck' ? Math.sign(l.druck_bar || 1) : r)), farbe: o }); }
      else z.push({ art: 'pfeil', ort: f.mitte, richtung: l.richtung.map((a) => a * r), farbe: o });
    }
  }
  buehne.zeichenSetzen(z);
}

// ---------------------------------------------------------------- Teile
const oeffnen = sicher(async (id, ziel) => {
  VB.beenden(); buehne.pinsel = { an: false, radius: 5, farbe: '#12a5ff' };
  const t = await api(`teile/${id}`);
  S.teil = t; S.aktiv = null; S.rechnung = null; S.ansicht = 'modell'; S.koerperAn = null;
  S.ansichtNr = null;
  if (t.anzeige) buehne.teilZeigen(t.anzeige, felder(await binaer('anzeige'), t.anzeige)); else if (t.ansicht) buehne.teilZeigen(t.ansicht, felder(await binaer('ansicht'), t.ansicht)); else buehne.leeren();
  DY.leeren(); S.feldStatik = null; if (t.ergebnis) await ergebnisLaden(); if (t.dynamik) await DY.laden();
  localStorage.teil = id; if (!t.anzeige && t.vorstufe && ziel !== 'rechner') await vorbereitenStarten(); else bereich(ziel ?? (t.anzeige || t.ansicht ? 'statik' : t.art === 'baugruppe' ? 'urteil' : 'rechner'));
  if (t.anzeige) { const s = await api(`teile/${id}/stand`); if (s.laeuft) verfolgen(); }
});
async function vorbereitenStarten() { S.bereich = 'vorbereiten'; await VB.starten(); zeichne(); }
async function ergebnisLaden() { S.feldStatik = felder(await binaer('ergebnis'), S.teil.ergebnis); buehne.ergebnisZeigen(S.feldStatik); S.ansicht = 'ergebnis'; S.staerke = 1; }
async function neuLaden() { Object.assign(S, await api('start')); }
const anlegen = sicher(async (f) => {
  const a = $('.ablage'); if (a) a.innerHTML = '<div class="warten"></div><span>Teil wird eingelesen …</span>';
  const uhr = setInterval(async () => {  // große Baugruppen brauchen Minuten: Fortschritt zeigen
    const s = await api('einlesen').catch(() => ({})), z = $('.ablage span');
    if (s.text && z) z.innerHTML = `${h(s.text)} <span translate="no">(${Math.round(100 * s.anteil)} %)</span>`;
  }, 1500);
  try {
    const aus = await f(); clearInterval(uhr); await neuLaden(); await oeffnen(aus.id);
    const z = aus.zerlegt;
    if (z) melde(`Baugruppe mit ${z.teile} Teilen aus ${z.koerper} Körpern angelegt.` + (z.fehler.length ? ` Ohne Modell, weil nicht vernetzbar: ${z.fehler.map((x) => x.name).join(', ')}.` : ''), !z.fehler.length);
  } finally { clearInterval(uhr); if (S.bereich === 'teil') zeichne(); }
});
const hochladen = (datei) => datei && anlegen(() => { const f = new FormData(); f.append('datei', datei); return api(S.teil && !S.teil.anzeige && S.dazu ? `teile?teil=${S.teil.id}` : 'teile', 'POST', f); });

function bereichTeil() {
  const leer = S.teil && !S.teil.anzeige && S.teil.art !== 'baugruppe';
  return `<h1>Teil laden</h1>${leer ? `<label class="haken" style="margin-bottom:10px"><input type="checkbox" id="dazu" ${S.dazu ? 'checked' : ''}>Modell zu „${h(S.teil.name)}“ hinzufügen</label>` : ''}
  <div class="ablage"><b>Datei hierher ziehen</b><span class="t2 klein"><b>CAD:</b> STEP, IGES<br><b>Scan:</b> STL, OBJ, PLY, 3MF<br><b>Zeichnung:</b> DXF, PDF, Foto</span>
    <button class="haupt" data-tat="datei">Datei wählen</button><input type="file" id="datei" accept=".step,.stp,.iges,.igs,.ipt,.iam,.f3d,.prt,.asm,.dwg,.dxf,.stl,.obj,.ply,.3mf,.pdf,.jpg,.jpeg,.png,.webp,.heic,.heif" hidden></div>
  <div class="reihe" style="margin:-4px 0 16px"><button class="mini" data-tat="konturneu">Kontur selbst zeichnen</button>${S.teil?.vorstufe ? `<button class="mini" data-tat="vorbereiten">${S.teil.vorstufe.art === 'scan' ? 'Scan' : 'Zeichnung'} von „${h(S.teil.name)}“ ${S.teil.anzeige ? 'ändern' : 'vorbereiten'}</button>` : ''}</div>
  <section class="schritt"><h2>Ohne 3D-Modell</h2><p class="klein t2">Nur rechnen, zum Beispiel für eine erste Vorgabe. Ein Modell kannst du später dazuladen.</p><div class="reihe"><button data-tat="leer">Neue Konstruktion</button><button data-tat="baugruppe">Neue Baugruppe</button></div><p class="klein t2" style="margin:8px 0 0">Eine Baugruppe fasst mehrere Konstruktionen zusammen: gemeinsames Urteil, DFMEA und Gewicht, dazu Rechnungen für die Verbindungen.</p></section>
  <section class="schritt"><h2>Beispiel ausprobieren</h2><div class="reihe">${Object.entries(S.beispiele).map(([k, n]) => `<button class="mini" data-tat="beispiel" data-wert="${k}">${h(n)}</button>`).join('')}</div></section>
  ${S.teile.length ? `<section class="schritt"><h2>Deine Konstruktionen</h2>${S.teile.map((t) => `<div class="zeile ${t.id === S.teil?.id ? 'an' : ''}"><button data-tat="oeffnen" data-wert="${t.id}">${t.art === 'baugruppe' ? '<span class="bgzeichen" title="Baugruppe">BG</span> ' : ''}<span translate="no">${h(t.name)}</span></button>${R.abzeichen(t.stand)}<button class="weg" data-tat="loeschen" data-wert="${t.id}" aria-label="${h(t.name)} löschen">✕</button></div>`).join('')}</section>` : ''}`;
}

// ---------------------------------------------------------------- Statik
function kennwerte(w, dicke) {
  if (!w?.stufen?.length) return w;
  const s = w.stufen.find(([bis]) => dicke <= bis); return s && { ...w, Re: s[1], Rm: s[2] };
}
const druckDabei = () => S.teil.fall.lasten.some((l) => l.art === 'druck');
const vollstaendig = (x) => x.art === 'gewicht' || (x.art === 'traegheit' && !!x.beschl_g) || ((x.flaechen.length || x.wo === 'punkt') && (x.art === 'kraft' ? x.kraft_N : x.art === 'druck' ? x.druck_bar : x.art === 'moment' ? x.moment_Nm : true));
const ohneGrenze = (f) => { const s = (x) => Array.isArray(x) ? x.map(s) : x && typeof x === 'object' ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, s(x[k])])) : x; return JSON.stringify(s({ ...f, verformung_max: null, dynamik: null, lasten: f.lasten.map((l) => ({ ...l, verlauf: null })) })); };
const veraltet = () => S.teil.ergebnis && ohneGrenze(S.teil.ergebnis.fall.eingabe) !== ohneGrenze(S.teil.fall);

function richtungsFeld(x, feld, senkrecht) {
  const r = x[feld], name = r === 'senkrecht' ? 'senkrecht' : Object.keys(ACHSEN).find((k) => ACHSEN[k].every((a, i) => a === r[i])) ?? 'frei';
  return `<label>${feld === 'achse' ? 'Drehachse' : 'Richtung'}<select data-feld="${feld}">${[...(senkrecht ? ['senkrecht'] : []), ...Object.keys(ACHSEN), 'frei'].map((k) => `<option value="${k}" ${k === name ? 'selected' : ''}>${k === 'senkrecht' ? 'Senkrecht auf die Fläche' : k === 'frei' ? 'Frei (X, Y, Z)' : k.replace('-', '−')}</option>`).join('')}</select></label>
  ${name === 'frei' ? `<div class="drei">${['X', 'Y', 'Z'].map((a, i) => `<label>${a}<input inputmode="decimal" data-teil="${feld}.${i}" value="${zahl(r[i], 4)}"></label>`).join('')}</div>` : ''}`;
}
const wertFeld = (feld, name, x) => `<label>${name}<input inputmode="decimal" data-zahl="${feld}" value="${x[feld] ? String(x[feld]).replace('.', ',') : ''}" placeholder="0"></label>`;
function karte(liste, x, i) {
  const [name, hilfe] = (liste === 'lager' ? LAGER : LASTEN)[x.art], an = S.aktiv?.liste === liste && S.aktiv.i === i;
  const wert = { kraft: `${zahl(x.kraft_N ?? 0)} N`, druck: `${zahl(x.druck_bar ?? 0, 2)} bar`, moment: `${zahl(x.moment_Nm ?? 0)} Nm`, traegheit: `${zahl(x.beschl_g ?? 0, 2)} g` }[x.art] ?? '';
  const ort = x.art === 'kraft' && x.wo !== 'flaeche', wo = KOERPER.includes(x.art) ? '' : x.wo === 'punkt' ? `bei ${x.ort.map((a) => zahl(a)).join(' / ')}` : x.flaechen.length ? `${x.flaechen.length} ${x.flaechen.length === 1 ? 'Fläche' : 'Flächen'}` : 'noch keine Fläche';
  return `<div class="karte ${liste === 'lager' ? 'lager' : 'last'} ${an ? 'an' : ''}" data-tat="waehle" data-liste="${liste}" data-i="${i}">
    <div class="reihe aus"><button class="weg" style="padding-left:0;color:inherit" aria-expanded="${an}"><b>${name}</b> ${wert}</button><span class="klein t2">${wo} <button class="weg" data-tat="entferne" data-liste="${liste}" data-i="${i}" aria-label="${name} entfernen">✕</button></span></div>
    ${an ? `<div class="inhalt"><span class="klein t2">${x.art === 'kraft' ? WO[x.wo][1] : hilfe}${['gewicht', 'traegheit', 'kraft'].includes(x.art) ? '' : ' <b>Klick jetzt die Flächen im Modell an.</b> Doppelklick wählt alle gleichen Bohrungen.'}</span>
      ${x.art === 'kraft' ? `<label>Wo wirkt sie?<select data-wo>${Object.entries(WO).map(([k, [n]]) => `<option value="${k}" ${k === x.wo ? 'selected' : ''}>${n}</option>`).join('')}</select></label>${ort ? `<div><span class="klein t2">Koordinaten in mm, wie auf der Skala</span><div class="drei">${['X', 'Y', 'Z'].map((a, j) => `<label>${a}<input inputmode="decimal" data-teil="ort.${j}" value="${String(x.ort[j]).replace('.', ',')}"></label>`).join('')}</div></div>` : ''}${x.wo === 'punkt' ? wertFeld('fleck', 'Durchmesser der Druckstelle in mm', x) : ''}${wertFeld('kraft_N', 'Kraft in N', x)}${richtungsFeld(x, 'richtung', x.wo !== 'abseits')}` : ''}${x.art === 'druck' ? wertFeld('druck_bar', 'Überdruck in bar', x) : ''}
      ${x.art === 'moment' ? wertFeld('moment_Nm', 'Moment in Nm', x) + richtungsFeld(x, 'achse') : ''}${x.art === 'traegheit' ? wertFeld('beschl_g', 'Beschleunigung in g (1 g = 9,81 m/s²)', x) : ''}${KOERPER.includes(x.art) ? richtungsFeld(x, 'richtung') : ''}
      ${S.teil.anzeige.netz && !KOERPER.includes(x.art) && x.wo !== 'punkt' ? `<div class="reihe"><button class="mini ${buehne.pinsel.an ? 'an' : ''}" data-tat="pinsel">Pinsel</button>${buehne.pinsel.an ? `<label style="flex:1">Größe Ø ${zahl(2 * buehne.pinsel.radius, 0)} mm<input type="range" data-pinsel min="0.5" max="${(buehne.mass / 6).toFixed(1)}" step="0.5" value="${buehne.pinsel.radius}"></label>` : '<span class="klein t2">Fläche selbst anmalen</span>'}</div>` : ''}${x.art === 'bohrung' ? `<label class="haken"><input type="checkbox" data-axial ${x.axial ? 'checked' : ''}>Auch in Bolzenrichtung halten</label>` : ''}</div>` : ''}</div>`;
}
function kopfTeil(nr) {
  const f = S.teil.fall, w = S.werkstoffe.find((x) => x.name === f.werkstoff), k = w && !w.fehlt.length ? kennwerte(w, f.dicke) : null, a = S.teil.anzeige, m = a?.kasten[1].map((x, i) => x - a.kasten[0][i]);
  const NAMEN = { Re: 'Streckgrenze', Rm: 'Zugfestigkeit', E: 'E-Modul', nu: 'Querkontraktion', dichte: 'Dichte' };
  return [k, `<section class="schritt"><h2>${nr(1, true)}<input class="titel" data-name value="${h(S.teil.name)}" aria-label="Name der Konstruktion"></h2><p class="klein t2">${a ? `${m.map((x) => zahl(x)).join(' × ')} mm${k ? `, ${stellen3(a.volumen * k.dichte * 1e-6)} kg` : ''}` : S.teil.art === 'baugruppe' ? `Baugruppe aus ${S.teil.glieder.length} ${S.teil.glieder.length === 1 ? 'Teil' : 'Teilen'}, ohne eigenes 3D-Modell.` : 'Ohne 3D-Modell.'}</p>
    ${a?.grob ? `<p class="hinweis"><b>Grobeinschätzung.</b> Das Modell stammt aus ${a.herkunft === 'scan' ? 'einem Scan' : 'einem Foto oder PDF'}. Miss wichtige Maße nach, Hohlräume im Inneren sieht ein Scan nicht.</p>` : ''}${a?.bericht?.length ? `<p class="klein t2">${a.bericht.map(h).join('. ')}.</p>` : ''}
    ${S.teil.in?.length ? `<p class="klein t2">Gehört zu ${S.teil.in.map((b) => `<button class="link" data-tat="oeffnen" data-wert="${b.id}" translate="no">${h(b.name)}</button>`).join(', ')}</p>` : ''}
    ${a?.koerper > 1 ? `<p class="hinweis">${a.koerper} Körper gefunden. ${a.koerper_liste ? 'Werkstoff je Körper und die Verbindung an den Fugen stellst du unter Statik ein.' : 'Sie werden wie ein Stück aus demselben Werkstoff gerechnet, also fest verbunden.'}</p>` : ''}</section>
  ${S.teil.art === 'baugruppe' ? glieder() : ''}<section class="schritt"><h2>${nr(2, k)}Werkstoff${S.teil.art === 'baugruppe' ? ' für Verbindungen' : ''}</h2>
    <div class="reihe" style="flex-wrap:nowrap;margin-bottom:10px"><input id="werkstoff" list="werkstoffe" value="${h(f.werkstoff)}" aria-label="Werkstoff suchen" autocomplete="off"><datalist id="werkstoffe">${S.werkstoffe.map((x) => `<option value="${h(x.name)}">${x.fehlt.length ? 'unvollständig' : x.richtwert ? 'Richtwerte, ungeprüft' : 'vollständig'}</option>`).join('')}</datalist><button class="mini" data-tat="werkstoff">${w?.fehlt.length ? 'Ergänzen' : w?.richtwert ? 'Prüfen' : 'Bearbeiten'}</button></div>
    <div class="zwei"><label title="Die Festigkeit sinkt bei dickem Ausgangsmaterial">Rohteildicke in mm<input inputmode="decimal" data-fallzahl="dicke" value="${zahl(f.dicke, 2)}"></label><label>Soll-Sicherheit<input inputmode="decimal" data-fallzahl="soll" value="${zahl(f.soll, 2)}"></label></div>
    ${w?.fehlt.length ? `<p class="hinweis"><b>Es fehlt noch:</b> ${w.fehlt.map((x) => NAMEN[x]).join(', ')}. ${h(w.hinweis ?? '')} Trag die Werte über „Ergänzen“ ein.</p>` : `<p class="klein t2">${k ? `${k.sproede ? `Zugfestigkeit ${zahl(k.Rm)} MPa. Spröde: bewertet wird die größte Zug- oder Druckspannung gegen Bruch. Wähle dafür eine höhere Soll-Sicherheit.` : `Streckgrenze ${zahl(k.Re)} MPa, Zugfestigkeit ${zahl(k.Rm)} MPa.`}<br>${w.richtwert ? '<b>Richtwerte, noch nicht geprüft.</b> ' : `Quelle: ${h(k.quelle || 'eigene Eingabe, ungeprüft')}`}` : 'Für diese Dicke sind keine Kennwerte hinterlegt.'}</p>`}</section>`];
}
const nr = (n, ok) => `<i class="${ok ? 'ok' : ''}">${ok ? '✓' : n}</i>`;
function glieder() { // Stückliste der Baugruppe
  const g = S.teil.glieder, frei = S.teile.filter((x) => x.id !== S.teil.id && !g.some((y) => y.teil === x.id));
  return `<section class="schritt"><h2>Teile der Baugruppe</h2>${g.map((x) => `<div class="zeile glied ${x.teil === S.teil.ansicht?.teile.find((t) => t.nr === S.ansichtNr)?.teil ? 'an' : ''}"><button data-tat="oeffnen" data-wert="${x.teil}">${x.art === 'baugruppe' ? '<span class="bgzeichen" title="Baugruppe">BG</span> ' : ''}<span translate="no">${h(x.name)}</span></button><input inputmode="numeric" data-glied="${x.teil}" value="${x.anzahl}" aria-label="Anzahl von ${h(x.name)}" title="Anzahl">${R.abzeichen(x.stand)}<button class="weg" data-tat="gliedweg" data-wert="${x.teil}" aria-label="${h(x.name)} aus der Baugruppe nehmen">✕</button></div>`).join('') || '<p class="klein t2">Noch keine Teile.</p>'}
    ${frei.length ? `<select id="glieddazu" aria-label="Teil hinzufügen"><option value="">+ Teil hinzufügen</option>${frei.map((x) => `<option value="${x.id}">${h(x.name)}${x.art === 'baugruppe' ? ' (Baugruppe)' : ''}</option>`).join('')}</select>` : '<p class="klein t2">Lege weitere Konstruktionen an, um sie hier aufzunehmen.</p>'}
    <p class="klein t2" style="margin-top:8px">${S.teil.masse_kg != null ? `Gesamtgewicht ${stellen3(S.teil.masse_kg)} kg` : g.some((x) => x.masse_kg != null) ? `Gesamtgewicht mindestens ${stellen3(g.reduce((a, x) => a + (x.masse_kg ?? 0) * x.anzahl, 0))} kg; ${g.filter((x) => x.masse_kg == null).length} Teile ohne Modell oder Werkstoff sind nicht mitgezählt.` : g.length ? 'Gesamtgewicht: nicht alle Teile haben ein Modell mit Werkstoff.' : ''}</p></section>`;
}
const gliederSichern = sicher(async (liste) => { const r = await api(`teile/${S.teil.id}/glieder`, 'PUT', { glieder: liste }); Object.assign(S.teil, { glieder: r.glieder, urteil: r.urteil, masse_kg: r.masse_kg }); await neuLaden(); zeichne(); });
function ansichtLinks() { // eingelesene Baugruppe: Gesamtansicht, Klick wählt ein Teil
  const a = S.teil.ansicht, x = a.teile.find((t) => t.nr === S.ansichtNr);
  const k = kopfTeil(nr)[1];
  return `${k.slice(0, k.indexOf('</section>') + 10)}<section class="schritt"><h2>Gesamtansicht</h2>
    ${x ? `<div class="hinweis"><b translate="no">${h(x.name)}</b> · ${x.anzahl} Stück${x.teil ? `<div class="reihe" style="margin-top:8px"><button class="mini" data-tat="oeffnen" data-wert="${x.teil}">Teil öffnen</button><button class="mini" data-tat="ansichtweg">Auswahl aufheben</button></div>` : '<br>Ohne Modell.'}</div>` : '<p class="klein t2">Klick im Modell auf ein Teil, um es auszuwählen und zu öffnen.</p>'}
    <p class="klein t2">${a.teile.length} verschiedene Teile, ${a.teile.reduce((s, t) => s + t.anzahl, 0)} Stück. Nur zum Anschauen; gerechnet wird je Teil.</p></section>${glieder()}`;
}
function bereichStatik() {
  if (!S.teil?.anzeige && S.teil?.ansicht) return ansichtLinks();
  if (!S.teil?.anzeige) return '<h1>Statik</h1><p>Lade zuerst ein Teil oder nimm ein Beispiel.</p><button class="haupt" data-tat="bereich" data-wert="teil">Zum Teil</button>';
  const { fall: f, schaetzung } = S.teil, [k, kopf] = kopfTeil(nr), [knoten, gb] = schaetzung[f.feinheit];
  const lagerOk = f.lager.length && f.lager.every(vollstaendig), lastOk = f.lasten.length && f.lasten.every(vollstaendig);
  return `${kopf}${koerperTeil()}
  <section class="schritt"><h2>${nr(3, lagerOk && lastOk)}Lager und Lasten</h2>
    <p class="klein t2">Wo wird das Teil gehalten?</p>${f.lager.map((x, i) => karte('lager', x, i)).join('')}
    <div class="reihe">${Object.entries(LAGER).map(([k2, [n]]) => `<button class="mini" data-tat="neu" data-liste="lager" data-wert="${k2}">+ ${n}</button>`).join('')}</div>
    <p class="klein t2" style="margin-top:14px">Was drückt oder zieht?</p>${f.lasten.map((x, i) => karte('lasten', x, i)).join('')}
    <div class="reihe">${Object.entries(LASTEN).map(([k2, [n]]) => `<button class="mini" data-tat="neu" data-liste="lasten" data-wert="${k2}">+ ${n}</button>`).join('')}</div>
    ${druckDabei() ? '<p class="hinweis" style="margin:12px 0 0"><b>Druck:</b> Das Ergebnis ist eine Vorauslegung und ersetzt keinen Nachweis nach dem geltenden Regelwerk. Prüfst du mit Gas statt Wasser, steckt ein Vielfaches an Energie im Teil. Ein Bruch wirkt dann wie eine Explosion.</p>' : ''}</section>
  <section class="schritt"><h2>${nr(4, S.teil.ergebnis && !veraltet())}Ergebnis</h2>
    <div class="reihe" style="margin-bottom:8px">${Object.entries(FEIN).map(([k2, n]) => `<button class="mini ${f.feinheit === k2 ? 'an' : ''}" data-tat="feinheit" data-wert="${k2}">${n}</button>`).join('')}</div>
    <p class="klein t2">Das Teil wird in kleine Stücke zerlegt, je feiner, desto genauer: rund ${zahl(Math.round(knoten / 1000) * 1000, 0)} Messpunkte, etwa ${zahl(gb)} GB Arbeitsspeicher.</p>
    ${gb > 6.5 ? '<p class="hinweis">Das wird knapp, dem Container stehen 8 GB zur Verfügung. Nimm eine gröbere Stufe.</p>' : ''}
    <label style="margin-bottom:12px">Höchstens erlaubte Verschiebung in mm (freiwillig)<input inputmode="decimal" data-grenze value="${f.verformung_max ? zahl(f.verformung_max, 4) : ''}" placeholder="keine Vorgabe"></label>
    <button class="haupt" style="width:100%" data-tat="rechnen" ${k && lagerOk && lastOk && !S.laeuft ? '' : 'disabled'}>${S.teil.ergebnis ? 'Neu berechnen' : 'Berechnen'}</button></section>`;
}

// Baugruppenmodell: Werkstoff je Körper und Verbindung an den Fugen
const schaft = (k) => k.flaechen.some((n) => infoFlaeche(n)?.art === 'zapfen'); // nur runde Körper lassen sich vorspannen
function koerperTeil() {
  const a = S.teil.anzeige, f = S.teil.fall; if (!(a.koerper > 1)) return '';
  if (!a.koerper_liste) return '<section class="schritt"><h2>Körper und Fugen</h2><p class="hinweis">Dieses Modell wurde vor der Baugruppenrechnung geladen. Lade die Datei noch einmal, dann kannst du je Körper einen Werkstoff und je Fuge die Verbindung wählen.</p></section>';
  const name = (n) => a.koerper_liste.find((k) => k.nr === n)?.name ?? `Körper ${n}`;
  return `<section class="schritt"><h2>Körper und Fugen</h2><p class="klein t2">Werkstoff je Körper, leer heißt: wie die Konstruktion. Ein Klick auf den Namen zeigt den Körper im Modell.</p>
    ${a.koerper_liste.map((k) => `<div class="zeile koerper ${S.koerperAn === k.nr ? 'an' : ''}"><button data-tat="koerperzeigen" data-wert="${k.nr}" translate="no">${h(k.name)}</button><input list="werkstoffe" data-koerperstoff="${k.nr}" value="${h(f.koerper[k.nr] ?? '')}" placeholder="${h(f.werkstoff)}" aria-label="Werkstoff von ${h(k.name)}" autocomplete="off" translate="no"></div>${schaft(k) ? `<label class="vorsp klein">Vorspannkraft in N<input inputmode="decimal" data-vorspannung="${k.nr}" value="${f.schrauben[k.nr] ? zahl(f.schrauben[k.nr], 0) : ''}" placeholder="keine" aria-label="Vorspannkraft von ${h(k.name)} in N"></label>` : ''}`).join('')}
    ${a.fugen?.length ? `<p class="klein t2" style="margin-top:12px">Wo zwei Körper aneinanderliegen:</p>${a.fugen.map((x) => { const g = f.fugen[x.paar] ?? { art: 'fest', mu: 0.15 }; return `<div class="fuge ${S.koerperAn === x.paar ? 'an' : ''}"><button class="link" data-tat="koerperzeigen" data-wert="${x.paar}"><span translate="no">${h(name(x.koerper[0]))}</span> und <span translate="no">${h(name(x.koerper[1]))}</span>, ${zahl(x.flaeche / 100)} cm²</button>
      <div class="reihe"><select data-fuge="${x.paar}" aria-label="Verbindung"><option value="fest" ${g.art === 'fest' ? 'selected' : ''}>Fest verbunden</option><option value="kontakt" ${g.art === 'kontakt' ? 'selected' : ''}>Kontakt</option></select>${g.art === 'kontakt' ? `<label class="mu">µ<input inputmode="decimal" data-fugemu="${x.paar}" value="${zahl(g.mu, 2)}" aria-label="Reibwert"></label>` : ''}</div></div>`; }).join('')}
      <p class="klein t2">Schrauben: Kopfauflage und Mutter als Kontakt, das Gewinde fest verbunden, Vorspannkraft am Körper der Schraube eintragen. Sie wird zuerst aufgebracht, danach die Lasten.</p>
      <p class="klein t2">Fest verbunden heißt geschweißt, geklebt oder satt verspannt. Kontakt: Die Körper können abheben und bis zur Reibgrenze rutschen. Das rechnet in Schritten und dauert deutlich länger. Typische Reibwerte: Stahl auf Stahl trocken 0,15, geölt 0,1.</p>` : ''}</section>`;
}
const klasse = (auslastung, soll) => auslastung <= 1.0005 ? 'g' : auslastung <= soll ? 'w' : 'k';
const sicherheitText = (x) => x == null ? '–' : x > 99 ? '> 99' : zahl(x, 2);
function bereichErgebnis() {
  const e = S.teil.ergebnis, soll = e.fall.soll, k = klasse(e.auslastung, soll), sproede = e.fall.werkstoff.sproede;
  const satz = { g: 'Soll-Sicherheit erreicht', w: 'Unter der Soll-Sicherheit', k: sproede ? 'Bruch zu erwarten' : 'Verformt sich bleibend' }[k];
  const schwankt = e.abweichung_spannung > 0.1;
  return `${veraltet() ? '<p class="hinweis">Du hast seitdem etwas geändert. Rechne neu, damit das Ergebnis wieder passt.</p>' : ''}
  <div class="reihe" style="margin-bottom:12px"><button class="mini ${S.ansicht === 'ergebnis' ? 'an' : ''}" data-tat="ansicht" data-wert="ergebnis">Ergebnis</button><button class="mini ${S.ansicht === 'modell' ? 'an' : ''}" data-tat="ansicht" data-wert="modell">Modell</button></div>
  <div class="gross"><span class="t2 klein">Sicherheit gegen ${sproede ? 'Bruch' : 'bleibende Verformung'}</span><b>${sicherheitText(e.sicherheit)}</b><span class="punkt ${k}">${satz} (Soll ${zahl(soll, 2)})</span></div>
  ${e.spitzen.some((s) => s.ecke) ? '<p class="hinweis" style="margin-top:10px"><b>Gilt nicht für die scharfe Innenecke.</b> Dort ist die Spannung in echt höher als hier angezeigt. Zeichne den wirklichen Radius ein, dann wird auch diese Stelle bewertet.</p>' : ''}
  <dl><dt>Höchste Spannung</dt><dd>${stellen3(e.spannung)} MPa</dd><dt>Größte Verschiebung</dt><dd>${stellen3(e.verformung)} mm</dd><dt>Gewicht</dt><dd>${stellen3(e.masse_kg)} kg</dd><dt>Netzvergleich</dt><dd>± ${zahl(e.abweichung_spannung * 100)} %</dd>${e.kontakt ? '<dt>Fugen</dt><dd>mit Kontakt gerechnet</dd>' : ''}${e.vorspannung ? '<dt>Schrauben</dt><dd>vorgespannt</dd>' : ''}</dl>
  ${schwankt ? '<p class="hinweis">Grobes und feines Netz liegen bei der Spannung noch über 10 % auseinander. Rechne mit einer feineren Stufe.</p>' : ''}
  ${k === 'k' ? '<p class="hinweis">Oberhalb der Werkstoffgrenze rechnet das Programm weiter, als wäre das Teil elastisch. Echte Verformungen sind dort größer.</p>' : ''}
  ${e.grosse_verformung ? '<p class="hinweis">Die Verformung ist groß gegenüber der Wandstärke. Diese Rechnung gilt nur für kleine Verformungen und ist hier ungenau.</p>' : ''}
  <h2>Schwachstellen</h2>${e.stellen.map((s, i) => `<button class="stelle" data-tat="stelle" data-wert="${i}"><span class="nr ${klasse(s.auslastung, soll)}">${i + 1}</span><span><b>${h(s.ursache)}</b>${stellen3(s.spannung)} MPa ${s.seite}, Sicherheit ${sicherheitText(s.sicherheit)}${s.orte.length > 1 ? `, ähnlich an ${s.orte.length} Stellen` : ''}${s.dicke ? `<br>Hier ${zahl(s.dicke)} mm stark, nötig rund <strong>${zahl(Math.max(s.dicke_min, 0.1))} mm</strong>` : ''}<br><span class="t2 klein">${h(s.vorschlag)}</span></span></button>`).join('')}
  ${e.spitzen.length ? `<h2 style="margin-top:14px">Rechnerische Spitzen</h2><p class="klein t2">Hier steigt die Spannung mit jedem feineren Netz weiter, ein echter Wert lässt sich nicht angeben. Deshalb zählen diese gestreiften Stellen nicht mit.</p>${e.spitzen.map((s, i) => `<button class="stelle" data-tat="spitze" data-wert="${i}"><span class="nr s">${'ABC'[i]}</span><span class="klein">${h(s.text)}</span></button>`).join('')}` : ''}
  <details><summary>Was bedeuten die Werte?</summary><p style="margin-top:8px"><b>${e.groesse}:</b> ${sproede ? 'größte Zug- oder Druckspannung an einem Punkt. Sprödes Material bricht danach.' : 'fasst Zug, Druck und Schub zu einem Wert zusammen, den man mit der Streckgrenze vergleicht.'}</p><p><b>Netzvergleich:</b> Das Teil wird zweimal gerechnet, grob (${zahl(e.knoten_grob, 0)} Punkte) und fein (${zahl(e.knoten, 0)}). Kleine Unterschiede bedeuten, dass das Ergebnis nicht mehr vom Netz abhängt. Über falsch gewählte Lager oder Lasten sagt das nichts. Verschiebung: ± ${zahl(e.abweichung_verformung * 100)} %.</p><p><b>Aufgebrachte Last:</b> X ${zahl(e.lastsumme[0])} N, Y ${zahl(e.lastsumme[1])} N, Z ${zahl(e.lastsumme[2])} N.</p><p><b>Auflagerkräfte:</b><br>${e.auflager.map((a, i) => `${i + 1}. ${LAGER[e.fall.lager[i].art][0]}: X ${zahl(a[0], 0)} N, Y ${zahl(a[1], 0)} N, Z ${zahl(a[2], 0)} N`).join('<br>')}</p><p><b>Nötige Stärke:</b> Faustregel für die Stelle. Bei Biegung sinkt die Spannung mit dem Quadrat der Dicke, sonst einfach. Danach im CAD ändern und neu rechnen, denn Verformung und Nachbarstellen ändern sich mit.</p><p><b>Nicht geprüft:</b> Schrauben, Schweißnähte, Knicken, Wechsellast.</p></details>`;
}

function skalaZeichnen() {
  const e = S.teil.ergebnis, ende = S.bisMax ? Math.max(e.auslastung, 1e-9) : 1, s = SKALEN[S.skala];
  buehne.skala(S.skala, ende);
  const auto = 0.06 * buehne.mass / Math.max(e.verformung, 1e-12);
  buehne.staerke = auto * S.staerke; if (!buehne.schwingen) buehne.verformen(buehne.staerke);
  $('#skala').innerHTML = `<div class="reihe aus"><b>Auslastung</b><span class="reihe"><button class="mini ${S.bisMax ? 'an' : ''}" data-tat="bismax" title="Farben bis zum höchsten Wert strecken">Kontrast</button><button class="mini ${S.skala === 'blind' ? 'an' : ''}" data-tat="blind" title="Farben für Farbfehlsichtige">Farbsicht</button></span></div>
  <div class="balken" style="background:linear-gradient(90deg,${s.farben.map((f, i) => `${f} ${i * 23}%`).join(',')},${s.drueber} 92%)"></div>
  <div class="marken"><span>0 %</span><span>${zahl(ende * 50, 0)} %</span><span style="margin-right:2%">${zahl(ende * 100, 0)} %${S.bisMax ? '' : ' = Soll'} | darüber</span></div>
  <div class="reihe" style="flex-wrap:nowrap;margin-top:6px"><span style="white-space:nowrap" id="faktor">Verformung × ${stellen3(auto * S.staerke)}</span><input type="range" id="staerke" min="0" max="2" step="0.02" value="${S.staerke}" aria-label="Überhöhung der Verformung"><button class="mini ${buehne.schwingen ? 'an' : ''}" data-tat="bewegen">Bewegen</button></div>`;
}

function zeichne() {
  document.querySelectorAll('nav [data-bereich]').forEach((b) => b.classList.toggle('an', b.dataset.bereich === (S.bereich === 'vorbereiten' ? 'teil' : S.bereich)));
  const l = $('#links'), y = l.scrollTop, statik = S.bereich === 'statik', scanVor = S.bereich === 'vorbereiten' && VB.istScan(), werk = ['rechner', 'urteil', 'dfmea', 'werkstoffe', 'ablage', 'ueber', 'admin'].includes(S.bereich) || (S.bereich === 'vorbereiten' && !scanVor), gezeigt = !!S.teil?.anzeige || (statik && !!S.teil?.ansicht) || scanVor, e = statik && S.teil?.ergebnis, dyn = S.bereich === 'dynamik', zeigenD = dyn && DY.zeigt(), zeigen = !!e && S.ansicht === 'ergebnis';
  l.innerHTML = S.bereich === 'vorbereiten' ? VB.links() : dyn ? DY.links() : statik ? bereichStatik() : !werk ? bereichTeil() : S.teil ? kopfTeil(nr)[1] + R.liste() : ['werkstoffe', 'ablage', 'ueber', 'admin'].includes(S.bereich) ? '<h1>Keine Konstruktion offen</h1><p>Werkstoffe und Ablage kannst du trotzdem ansehen.</p>' : '<h1>Rechner</h1><p>Wähle rechts eine Berechnung. Sie legt automatisch eine neue Konstruktion an.</p>'; l.scrollTop = y;
  const w = $('#werk'), wy = w.scrollTop; w.hidden = !werk; $('#buehne').hidden = werk; $('#kreuz').toggleAttribute('hidden', werk || !gezeigt); $('#einpassen').hidden = $('#skalaknopf').hidden = werk || !gezeigt; $('#schnittknopf').hidden = werk || !S.teil?.anzeige || scanVor;
  if (werk) { w.innerHTML = S.bereich === 'vorbereiten' ? VB.flaeche() : S.bereich === 'ueber' ? ueberSeite() : S.bereich === 'admin' ? AD.seite() : S.bereich === 'dfmea' ? FM.seite() : S.bereich === 'ablage' ? HI.seite() : S.bereich === 'werkstoffe' ? W.seite() : S.bereich === 'rechner' ? R.blatt() : S.teil ? R.urteilSeite() : '<section class="glas blatt"><h1>Noch keine Konstruktion</h1><p>Lade ein Teil oder lege im Rechner eine Berechnung an.</p></section>'; w.scrollTop = wy; R.nachher(); } else w.innerHTML = '';
  titel(); schnittZeichnen();
  const r = $('#rechts'), rda = e || (dyn && S.teil?.dynamik); r.hidden = !rda; if (rda) { const ry = r.scrollTop; r.innerHTML = e ? bereichErgebnis() : DY.rechts(); r.scrollTop = ry; if (dyn) DY.diagramm(); }
  $('#skala').hidden = !(zeigen || zeigenD) || !!S.laeuft;
  const breit = innerWidth > 1100, rand = breit ? { l: 352, r: rda ? 342 : 0, o: 76, u: zeigen || zeigenD ? 140 : 0 } : {};
  if (JSON.stringify(rand) !== JSON.stringify(buehne.rand)) { buehne.rand = rand; buehne.groesse(); if (gezeigt) buehne.einpassen(); }
  const feld = zeigen ? S.feldStatik : zeigenD ? DY.feld() : null; if (feld && buehne.feld !== feld) { buehne.schwingen = 0; buehne.ergebnisZeigen(feld); } if (zeigen && buehne.beidseitig) { buehne.beidseitig = false; buehne.schwingen = 0; }
  buehne.modus(zeigen || zeigenD); modellFaerben();
  if (buehne.pinsel) { buehne.pinsel.an &&= statik && !!S.aktiv && S.ansicht === 'modell' && !!S.teil?.anzeige?.netz; buehne.pinsel.farbe = S.aktiv?.liste === 'lasten' ? '#ff8c2e' : '#12a5ff'; buehne.canvas.style.cursor = buehne.pinsel.an ? 'crosshair' : ''; }
  if (zeigen) {
    skalaZeichnen();
    const weg = (ort) => wegAn(ort);
    buehne.markenBauen([...e.stellen.flatMap((s, i) => s.orte.slice(0, 12).map((ort) => ({ text: i + 1, ort, weg: weg(ort), klasse: klasse(s.auslastung, e.fall.soll), titel: s.ursache, klick: () => buehne.zeigeStelle(ort) }))),
      ...e.spitzen.map((s, i) => ({ text: 'ABC'[i], ort: s.ort, weg: weg(s.ort), klasse: 's', titel: s.text, klick: () => buehne.zeigeStelle(s.ort) }))]);
  } else if (zeigenD) {
    DY.skala(); const k = DY.kopfVon(), soll = S.dyn.ansicht === 'dauer' ? S.teil.dynamik.fall.dynamik.soll : S.teil.dynamik.fall.soll;
    buehne.markenBauen(k ? k.stellen.flatMap((s, i) => s.orte.slice(0, 12).map((ort) => ({ text: i + 1, ort, weg: wegAn(ort), klasse: klasse(s.auslastung, soll), titel: s.ursache, klick: () => buehne.zeigeStelle(ort) }))) : []);
  } else buehne.markenBauen([]);
}
function wegAn(o) { // Verschiebung der nächsten Ecke, damit Marken der Verformung folgen
  const { ecken: p, weg } = buehne.feld; let nah = Infinity, j = 0;
  for (let i = 0; i < p.length; i += 3) { const d = (p[i] - o[0]) ** 2 + (p[i + 1] - o[1]) ** 2 + (p[i + 2] - o[2]) ** 2; if (d < nah) { nah = d; j = i; } }
  return [weg[j], weg[j + 1], weg[j + 2]];
}
function ueberSeite() {
  const u = S.ueber; if (!u) return '<section class="glas blatt"><div class="warten"></div></section>';
  const gruppen = [...new Set(u.pakete.map((p) => p.gruppe))];
  return `<section class="glas blatt ueber"><img src="symbol.svg" alt="" width="64" height="64"><div><h1 translate="no">KupKon</h1><p class="t2"><span>Version</span> <span translate="no">${h(u.version)}</span> · <span translate="no">${h(u.stand)}</span></p></div></section>
  <section class="glas blatt"><h2>Was es ist</h2><p>Festigkeitsberechnung für Konstruktion und Vorrichtungsbau: Statik mit der Finite-Elemente-Methode, Dynamik, Rechner mit gängigen Nachweisen und ein Gesamturteil.</p>
    <p>Alles läuft auf diesem Rechner. Die App lädt nichts aus dem Internet und sendet keine Daten nach außen.</p><p>Ergebnisse sind eine Vorauslegung und ersetzen keinen Nachweis nach geltendem Regelwerk.</p>
    <dl><dt>Daten im Programm</dt><dd class="pfad" translate="no">Docker-Volume kupkon_daten</dd><dt>Berichte</dt><dd class="pfad" translate="no">${h(u.ablage)}</dd></dl></section>
  <section class="glas blatt"><h2>Verwendete Programme und Lizenzen</h2><p class="klein t2">Die Lizenztexte liegen den Paketen bei. Programme unter GPL dürfen nur zusammen mit ihrem Quelltext weitergegeben werden.</p>
    ${gruppen.map((g) => `<h3>${h(g)}</h3><div class="breit"><table class="lizenzen"><thead><tr><th>Name</th><th>Version</th><th>Lizenz</th><th>Wofür</th></tr></thead><tbody>${u.pakete.filter((p) => p.gruppe === g).map((p) => `<tr><td translate="no">${p.link ? `<a href="${h(p.link)}" target="_blank" rel="noopener noreferrer">${h(p.name)}</a>` : h(p.name)}</td><td translate="no">${h(p.version)}</td><td translate="no">${h(p.lizenz)}</td><td class="t2">${h(p.zweck)}</td></tr>`).join('')}</tbody></table></div>`).join('')}</section>`;
}
function titel() { const u = S.teil?.urteil, t = $('#titel'); t.innerHTML = S.teil ? `<span class="tname" translate="no">${h(S.teil.name)}</span>${u.stand === 'leer' ? '' : ` <button class="mini stand ${STAND[u.stand][0]}" data-bereich="urteil">${STAND[u.stand][1]} <span>${STAND[u.stand][2]}</span></button>`}` : ''; }
document.addEventListener('urteil', () => { titel(); $('#links').innerHTML = kopfTeil(nr)[1] + R.liste(); });
function bereich(b) { if (b === 'ablage') S.historie = null; if (b === 'admin') S.protokoll = null; if (b === 'dfmea') S.dfmea = null; if (b === 'ueber' && !S.ueber) api('ueber').then((u) => { S.ueber = u; if (S.bereich === 'ueber') zeichne(); }, (e) => melde(e.message)); S.bereich = b; $('#meldung').textContent = ''; zeichne(); }

let sichern;
function geaendert(neu = true) {
  if (S.ansicht === 'ergebnis' && S.bereich !== 'dynamik') S.ansicht = 'modell';
  const t = S.teil; clearTimeout(sichern); sichern = setTimeout(sicher(async () => { await api(`teile/${t.id}/fall`, 'PUT', t.fall); if (S.teil !== t) return; await R.auffrischen(); if (['statik', 'dynamik'].includes(S.bereich)) titel(); else zeichne(); }), ['statik', 'dynamik'].includes(S.bereich) ? 500 : 0);
  if (neu) zeichne();
}

// ---------------------------------------------------------------- Rechnen
const rechnen = sicher(async () => {
  clearTimeout(sichern); await api(`teile/${S.teil.id}/rechnen`, 'POST', S.teil.fall); await verfolgen();
});
async function verfolgen() {
  let neu = null; const id = S.teil.id, l = $('#lauf'); S.laeuft = id; l.hidden = false; zeichne();
  l.innerHTML = `<div class="reihe aus"><b>Rechnung läuft</b><button class="mini" data-tat="abbrechen">Abbrechen</button></div><div class="fortschritt"><i style="width:2%"></i></div><span class="klein t2"></span>`;
  try {
    for (;;) {
      const s = await api(`teile/${id}/stand`);
      if (!s.laeuft) {
        if (s.fehler) throw Error(s.fehler);
        if (!s.abgebrochen && S.teil?.id === id) { S.teil = { ...await api(`teile/${id}`), fall: S.teil.fall }; if (S.teil.ergebnis) await ergebnisLaden(); if (S.teil.dynamik) await DY.laden(); S.aktiv = null; neu = s.eintrag; }
        break;
      }
      $('i', l).style.width = `${Math.max(2, s.anteil * 100)}%`; $('.t2', l).textContent = s.text;
      await new Promise((r) => setTimeout(r, 600));
    }
  } finally { S.laeuft = null; l.hidden = true; zeichne(); neuLaden(); }
  if (neu && S.teil?.id === id) await HI.bildDazu(neu);
}

// ---------------------------------------------------------------- Bedienung
const R = rechner({ frage, S, $, h, api, zahl, stellen3, lies, melde, sicher, zeichne, neuLaden, oeffnen });
const VB = vorbereiten({ S, $, h, api, zahl, lies, melde, sicher, zeichne, oeffnen, neuLaden, buehne, felder, binaer });
const DY = dynamik({ S, $, h, zahl, stellen3, lies, melde, sicher, zeichne, geaendert, api, verfolgen, buehne, kopfTeil, nr, klasse, sicherheitText, LASTEN, fertig: vollstaendig, felder, binaer, sichernStoppen: () => clearTimeout(sichern) });
// Bilder für Bericht und Historie; klein: nur eines fürs Vorschaubild
function fotosMachen(klein) {
  const t = S.teil, aus = {}; if (!t.anzeige) return aus; const merk = [S.bereich, S.ansicht, S.aktiv, S.dyn.ansicht, S.dyn.form], mass = klein ? { breite: 640, hoehe: 430 } : {}, dyn = t.dynamik;
  const marken = (k, soll, feld) => { const alt = buehne.feld; buehne.feld = feld; const m = k.stellen.flatMap((s, i) => s.orte.slice(0, 8).map((ort) => ({ text: i + 1, ort, weg: wegAn(ort), farbe: { g: '#0a8a1c', w: '#b07800', k: '#c62f30' }[klasse(s.auslastung, soll)] }))); buehne.feld = alt; return m; };
  try {
    buehne.skala('bunt', 1); S.aktiv = null;
    const statik = S.feldStatik && t.ergebnis && !veraltet();
    if (!klein || !statik) { S.bereich = 'statik'; S.ansicht = 'modell'; buehne.modus(false); modellFaerben(); aus.modell = buehne.foto(mass); }
    if (statik) { buehne.zeichenSetzen([]); const k = { feld: S.feldStatik, faktor: 0.06 * buehne.mass / Math.max(t.ergebnis.verformung, 1e-12), marken: klein ? [] : marken(t.ergebnis, t.ergebnis.fall.soll, S.feldStatik), ...mass }; aus.statik = buehne.foto(k); if (!klein) aus.statik_hinten = buehne.foto({ ...k, blick: [-0.62, 0.95, 0.5] }); }
    if (!klein && dyn && !DY.veraltet()) {
      buehne.zeichenSetzen([]); S.dyn.form = 0; S.dyn.ansicht = 'formen'; aus.form = buehne.foto({ feld: DY.feld(), faktor: 0.06 * buehne.mass });
      const w = dyn.antwort?.dauer ? 'dauer' : dyn.antwort ? 'spitze' : null; if (w) { S.dyn.ansicht = w; const f = DY.feld(), k = dyn.antwort[w]; aus[w] = buehne.foto({ feld: f, faktor: 0.06 * buehne.mass / Math.max(dyn.antwort.weg, 1e-12), marken: marken(k, w === 'dauer' ? dyn.fall.dynamik.soll : dyn.fall.soll, f) }); }
    }
  } finally { [S.bereich, S.ansicht, S.aktiv, S.dyn.ansicht, S.dyn.form] = merk; zeichne(); }
  return aus;
}
const HI = historie({ frage, S, $, h, api, zahl, stellen3, melde, sicher, zeichne, oeffnen, buehne, fotosMachen });
const AD = admin({ S, $, h, api, zahl, melde, zeichne });
const FM = dfmea({ S, $, h, api, zahl, melde, sicher, zeichne, frage });
const W = werkstoffe({ frage, S, $, h, api, zahl, lies, melde, sicher, zeichne, geaendert, auffrischen: R.auffrischen });
const TATEN = {
  ...R.TATEN, ...W.TATEN, ...AD.TATEN, ...FM.TATEN, ...DY.TATEN, ...HI.TATEN, vorbereiten: sicher(vorbereitenStarten),
  konturneu: sicher(async () => { const { id } = await api('zeichnung', 'POST'); await neuLaden(); await oeffnen(id); }),
  koerperzeigen: (w) => { const n = /^\d+$/.test(w) ? +w : w; S.koerperAn = S.koerperAn === n ? null : n; S.aktiv = null; S.ansicht = 'modell'; zeichne(); },
  pinsel: () => { buehne.pinsel.an = !buehne.pinsel.an; zeichne(); },
  ansichtweg: () => { S.ansichtNr = null; zeichne(); },
  beenden: sicher(async () => {
    if (!await frage('KupKon beenden?', 'Deine Daten sind gespeichert. Zum Weiterarbeiten startest du KupKon einfach wieder.')) return;
    await api('beenden', 'POST'); document.body.innerHTML = `<p style="margin:40vh auto;text-align:center;font:16px system-ui">${tr('KupKon ist beendet. Du kannst dieses Fenster schließen.')}</p>`;
  }),
  leer: sicher(async () => { const { id } = await api('konstruktionen', 'POST', { name: tr('Neue Konstruktion') }); await neuLaden(); await oeffnen(id, 'rechner'); $('[data-name]').select(); }),
  baugruppe: sicher(async () => { const { id } = await api('baugruppen', 'POST', { name: tr('Neue Baugruppe') }); await neuLaden(); await oeffnen(id, 'urteil'); $('[data-name]')?.select(); }),
  gliedweg: (w) => gliederSichern(S.teil.glieder.filter((x) => x.teil !== w).map(({ teil, anzahl }) => ({ teil, anzahl }))),
  bereich: (w) => bereich(w), datei: () => $('#datei').click(), oeffnen: (w, d) => oeffnen(w, d?.ziel), rechnen,
  beispiel: (w) => anlegen(() => api(`beispiele/${w}`, 'POST')),
  loeschen: sicher(async (w) => {
    const t = S.teile.find((x) => x.id === w); if (!await frage(`„${t.name}“ löschen?`, (t.eigene ? `Die ${t.eigene} aus der Datei eingelesenen Teile werden mit gelöscht. ` : '') + 'Modell, Lasten, Ergebnis und alle Berechnungen dieser Konstruktion gehen verloren. Historie und Berichte in der Ablage bleiben.')) return;
    await api(`teile/${w}`, 'DELETE'); await neuLaden(); if (S.teil?.id === w) { S.teil = null; buehne.leeren(); } zeichne();
  }),
  waehle: (_, d) => { const i = +d.i; S.aktiv = S.aktiv?.liste === d.liste && S.aktiv.i === i ? null : { liste: d.liste, i }; S.ansicht = 'modell'; zeichne(); },
  entferne: (_, d) => { S.teil.fall[d.liste].splice(+d.i, 1); S.aktiv = null; geaendert(); },
  neu: (w, d) => {
    const x = d.liste === 'lager' ? { art: w, flaechen: [], axial: true } : { art: w, flaechen: [], richtung: w === 'kraft' ? 'senkrecht' : [0, 0, -1], achse: [0, 0, 1], kraft_N: 0, wo: 'flaeche', ort: S.teil.anzeige.kasten[0].map((a, j) => Math.round((a + S.teil.anzeige.kasten[1][j]) * 5) / 10), fleck: Math.max(2, Math.round(buehne.mass * 0.06)), druck_bar: 0, moment_Nm: 0, verlauf: 'ruhend', beschl_g: 1 };
    S.teil.fall[d.liste].push(x); S.aktiv = { liste: d.liste, i: S.teil.fall[d.liste].length - 1 }; geaendert(); $('.karte.an input')?.focus();
  },
  feinheit: (w) => { S.teil.fall.feinheit = w; const a = S.ansicht; geaendert(false); S.ansicht = a; zeichne(); },
  ansicht: (w) => { S.ansicht = w; zeichne(); },
  stelle: (w) => zeigStelle(S.teil.ergebnis.stellen[w]), spitze: (w) => zeigStelle(S.teil.ergebnis.spitzen[w]),
  bismax: () => { S.bisMax = !S.bisMax; unten(); }, blind: () => { S.skala = S.skala === 'blind' ? 'bunt' : 'blind'; unten(); },
  bewegen: () => {
    if (S.bereich === 'dynamik') { S.dyn.bewegt = !S.dyn.bewegt; return DY.skala(); } buehne.schwingen = buehne.schwingen ? 0 : performance.now(); skalaZeichnen(); buehne.male(); },
  abbrechen: sicher(() => api(`teile/${S.laeuft}/abbrechen`, 'POST')),
};
const unten = () => S.bereich === 'dynamik' ? DY.skala() : skalaZeichnen();
function zeigStelle(s) { if (S.ansicht !== 'ergebnis') { S.ansicht = 'ergebnis'; zeichne(); } buehne.zeigeStelle(s.ort ?? s.orte[0]); }

document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-bereich]'); if (b) return bereich(b.dataset.bereich);
  if (e.target.closest('.karte .inhalt') && !e.target.closest('.inhalt [data-tat]')) return;
  const t = e.target.closest('[data-tat]'); if (t && !t.disabled) TATEN[t.dataset.tat](t.dataset.wert, t.dataset);
});
$('#skala').addEventListener('input', (e) => { if (e.target.id === 'staerke') { S.staerke = +e.target.value; if (S.bereich === 'dynamik') { buehne.staerke = 0.06 * buehne.mass / (S.dyn.ansicht === 'formen' ? 1 : Math.max(S.teil.dynamik.antwort.weg, 1e-12)) * S.staerke; if (!buehne.schwingen) buehne.verformen(buehne.staerke); return; } const a = 0.06 * buehne.mass / Math.max(S.teil.ergebnis.verformung, 1e-12) * S.staerke; buehne.staerke = a; if (!buehne.schwingen) buehne.verformen(a); $('#faktor').textContent = `Verformung × ${stellen3(a)}`; } });
function ortPruefen(x) { // Eingetippte Stelle liegt selten genau auf der Oberfläche
  if (x.wo !== 'punkt') return; const n = buehne.naechster(x.ort); if (n.weit < 0.06) return;
  const neu = n.ort.map((a) => Math.round(a * 10) / 10); melde(`Dort ist keine Oberfläche. Nächster Punkt auf dem Teil: ${neu.map((a) => zahl(a)).join(' / ')} mm, ${zahl(n.weit)} mm entfernt.`, true); x.ort = neu;
}
$('#links').addEventListener('change', (e) => {
  const d = e.target.dataset, x = aktivesStueck(), f = S.teil?.fall;
  if (e.target.id === 'datei') { hochladen(e.target.files[0]); e.target.value = ''; return; }
  if ('pinsel' in d) { buehne.pinsel.radius = +e.target.value; return zeichne(); }
  if (e.target.id === 'dazu') { S.dazu = e.target.checked; return; }
  if ('koerperstoff' in d) {
    const v = e.target.value.trim(), w = v && S.werkstoffe.find((y) => y.name.toLowerCase() === v.toLowerCase());
    if (v && !w) { melde('Diesen Werkstoff gibt es nicht. Wähle einen aus der Liste oder lege ihn unter „Werkstoffe“ an.'); return zeichne(); }
    if (w && w.name !== f.werkstoff) f.koerper[d.koerperstoff] = w.name; else delete f.koerper[d.koerperstoff]; geaendert(false); return setTimeout(zeichne);
  }
  if ('vorspannung' in d) { const v = e.target.value.trim(), z = v ? lies(v) : 0; if (v && !(z > 0 && z <= 1e7)) { melde('Die Vorspannkraft muss größer als 0 sein.'); return zeichne(); } if (z) f.schrauben[d.vorspannung] = z; else delete f.schrauben[d.vorspannung]; geaendert(false); return setTimeout(zeichne); }
  if ('fuge' in d) { if (e.target.value === 'kontakt') f.fugen[d.fuge] = { art: 'kontakt', mu: f.fugen[d.fuge]?.mu ?? 0.15 }; else delete f.fugen[d.fuge]; geaendert(false); return setTimeout(zeichne); }
  if ('fugemu' in d) { const z = lies(e.target.value); if (!(z >= 0.05 && z <= 0.8)) { melde('Der Reibwert muss zwischen 0,05 und 0,8 liegen.'); return zeichne(); } f.fugen[d.fugemu].mu = z; geaendert(false); return setTimeout(zeichne); }
  if (e.target.id === 'glieddazu') { if (e.target.value) gliederSichern([...S.teil.glieder.map(({ teil, anzahl }) => ({ teil, anzahl })), { teil: e.target.value, anzahl: 1 }]); return; }
  if ('glied' in d) { const n = Math.round(lies(e.target.value)); if (!(n >= 1 && n <= 10000)) { melde('Die Anzahl muss eine ganze Zahl ab 1 sein.'); return zeichne(); } return gliederSichern(S.teil.glieder.map((x) => ({ teil: x.teil, anzahl: x.teil === d.glied ? n : x.anzahl }))); }
  if (e.target.id === 'werkstoff') {
    if (!e.target.value) return; const w = S.werkstoffe.find((y) => y.name.toLowerCase() === e.target.value.trim().toLowerCase());
    if (!w) { melde('Diesen Werkstoff gibt es nicht. Wähle einen aus der Liste oder lege ihn unter „Werkstoffe“ an.'); return zeichne(); } f.werkstoff = w.name;
  } else if ('name' in d) {
    const n = e.target.value.trim().slice(0, 80); if (!n) return zeichne(); S.teil.name = n; sicher(() => api(`teile/${S.teil.id}/name`, 'PUT', { name: n }).then(neuLaden))(); return titel();
  } else if ('grenze' in d) {
    const z = e.target.value.trim() ? lies(e.target.value) : null; if (z !== null && !(z > 0)) { melde('Die Grenze muss größer als 0 sein.'); return zeichne(); } f.verformung_max = z; const a = S.ansicht; geaendert(false); S.ansicht = a; return;
  } else if ('axial' in d) x.axial = e.target.checked;
  else if ('wo' in d) {
    x.wo = e.target.value; if (x.wo === 'abseits' && x.richtung === 'senkrecht') x.richtung = [0, 0, -1];
    if (x.wo === 'punkt') x.ort = buehne.naechster([x.ort[0], x.ort[1], S.teil.anzeige.kasten[1][2]]).ort.map((a) => Math.round(a * 10) / 10);
  } else if (d.feld) x[d.feld] = e.target.value === 'senkrecht' ? 'senkrecht' : ACHSEN[e.target.value] ? [...ACHSEN[e.target.value]] : [1, 0, 1];
  else {
    const z = lies(e.target.value); if (!Number.isFinite(z)) { melde('Das ist keine Zahl.'); return zeichne(); }
    if (d.fallzahl) { if (z <= 0 || (d.fallzahl === 'soll' && z < 1)) { melde(d.fallzahl === 'soll' ? 'Die Soll-Sicherheit muss mindestens 1 sein.' : 'Die Dicke muss größer als 0 sein.'); return zeichne(); } f[d.fallzahl] = z; }
    else if (d.zahl) { if (d.zahl === 'fleck' && z <= 0) { melde('Der Durchmesser muss größer als 0 sein.'); return zeichne(); } x[d.zahl] = z; }
    else if (d.teil) { const [k, i] = d.teil.split('.'), neu = [...x[k]]; neu[i] = z; if (k === 'ort') { x.ort = neu; ortPruefen(x); geaendert(false); return setTimeout(zeichne); } if (!neu.some(Boolean)) { melde('Eine Richtung darf nicht 0/0/0 sein.'); return zeichne(); } x[k] = neu; }
  }
  geaendert(false); setTimeout(zeichne); // erst den Fokus wechseln lassen
});
addEventListener('resize', () => S.teil?.anzeige && !S.laeuft && ['statik', 'dynamik'].includes(S.bereich) && zeichne());
$('#links').addEventListener('focusin', (e) => { if (e.target.id === 'werkstoff') { e.target.placeholder = e.target.value; e.target.value = ''; } });
$('#links').addEventListener('focusout', (e) => { if (e.target.id === 'werkstoff' && !e.target.value) e.target.value = e.target.placeholder; });
addEventListener('dragover', (e) => { e.preventDefault(); if (!['teil', 'vorbereiten'].includes(S.bereich)) bereich('teil'); $('.ablage')?.classList.add('da'); });
addEventListener('dragleave', (e) => { if (!e.relatedTarget) $('.ablage')?.classList.remove('da'); });
addEventListener('drop', (e) => { e.preventDefault(); hochladen(e.dataTransfer.files[0]); });
matchMedia('(prefers-color-scheme:dark)').addEventListener('change', () => zeichne());

await sicher(async () => {
  await neuLaden(); zeichne();
  const zuletzt = localStorage.teil;  // auch ein Teil einer eingelesenen Baugruppe, das nicht in der Liste steht
  if (/^[0-9a-f]{32}$/.test(zuletzt ?? '') && (S.teile.some((t) => t.id === zuletzt) || await fetch(`api/teile/${zuletzt}`).then((r) => r.ok, () => false))) await oeffnen(zuletzt);
})();
window.kupkon = { S, buehne };
