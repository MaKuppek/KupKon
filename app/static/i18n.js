// Sprache. Deutsch ist die Quelle. Für Englisch übersetzt diese Schicht alles Angezeigte und schreibt Zahlen englisch.
// Was der Anwender selbst eingibt (Namen, Notizen, Werkstoffe), steht in Elementen mit translate="no" und bleibt, wie es ist.
export const SPRACHE = localStorage.sprache === 'en' ? 'en' : 'de';
export const GEBIET = SPRACHE === 'en' ? 'en-US' : 'de-DE';
const ZAHL = /\d{1,3}(?:[.\u202f]\d{3}(?!\d))+(?:,\d+)?|\d+(?:,\d+)?/g; // deutsche Schreibweise; 1.4301 bleibt, weil vier Ziffern folgen
const fest = new Map(), muster = [], fertig = new WeakSet();
const ATTRIBUTE = ['placeholder', 'title', 'aria-label', 'alt'];

export async function laden() {
  document.documentElement.lang = SPRACHE;
  if (SPRACHE === 'de') return;
  const woerter = await (await fetch('en.json')).json();
  for (const [k, v] of Object.entries(woerter)) {
    if (k.includes('{*}')) muster.push([new RegExp(`^${k.split('{*}').map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('(.+?)')}$`, 's'), v, k.replaceAll('{*}', '').length]);
    else fest.set(k, v);
  }
  muster.sort((a, b) => b[2] - a[2]); // genaue Muster (viel fester Text) vor allgemeinen
}

export const englisch = (z) => { const [g, d] = z.split(','); const ganz = g.replace(/[.\u202f]/g, ','); return d === undefined ? ganz : `${ganz}.${d}`; };

export function t(text) {
  if (SPRACHE === 'de' || !text) return text;
  const roh = text.trim(); if (!roh) return text;
  const eben = roh.replace(/[ \t\r\n]+/g, ' ');
  let aus;
  if (/[A-Za-zÄÖÜäöüß]/.test(roh)) {
    const zahlen = [], schluessel = eben.replace(ZAHL, (z) => `{${zahlen.push(z) - 1}}`);
    aus = fest.get(schluessel);
    if (aus !== undefined) aus = aus.replace(/\{(\d+)\}/g, (_, i) => englisch(zahlen[i]));
    else for (const [re, v] of muster) { const m = eben.match(re); if (m) { let i = 0; aus = v.replace(/\{\*\}/g, () => t(m[++i])); break; } }
    if (aus === undefined && eben.includes(', ')) { const roh2 = eben.split(', '), teile = roh2.map((x) => t(x)); if (teile.some((x, i) => x !== roh2[i])) aus = teile.join(', '); }
  }
  aus ??= roh.replace(ZAHL, englisch);
  const vorne = text.length - text.trimStart().length;
  return text.slice(0, vorne) + aus + text.slice(vorne + roh.length);
}

const frei = (n) => !n.closest?.('[translate=no],script,style,textarea');
function element(e) {
  for (const a of ATTRIBUTE) if (e.hasAttribute(a)) e.setAttribute(a, t(e.getAttribute(a)));
  if (e.matches('input[inputmode=decimal]') && e.value) e.value = e.value.replace(ZAHL, englisch);
}

// Neue Knoten übersetzen; läuft aus dem MutationObserver der App
export function uebersetzen(knoten) {
  if (SPRACHE === 'de') return;
  if (knoten.nodeType === 3) { if (!fertig.has(knoten) && knoten.parentElement && frei(knoten.parentElement)) { fertig.add(knoten); const n = t(knoten.data); if (n !== knoten.data) knoten.data = n; } return; }
  if (knoten.nodeType !== 1 || !frei(knoten)) return;
  element(knoten);
  for (const e of knoten.querySelectorAll('*')) if (frei(e)) element(e);
  const gang = document.createTreeWalker(knoten, NodeFilter.SHOW_TEXT, { acceptNode: (n) => frei(n.parentElement) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT });
  for (let n = gang.nextNode(); n; n = gang.nextNode()) if (!fertig.has(n)) { fertig.add(n); const x = t(n.data); if (x !== n.data) n.data = x; }
}
