// Auswahllisten im Glasdesign. Das echte <select> bzw. <input list> bleibt im Hintergrund und erhält die Wahl,
// deshalb funktioniert die übrige Bedienung unverändert. Die Liste liegt als Popover in der obersten Ebene, auch über Dialogen.
const HAKEN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>', PFEIL = '<svg class="pfeil" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
let offen = null, nr = 0;

function liste() {
  let l = document.getElementById('glasliste');
  if (!l) { l = Object.assign(document.createElement('div'), { id: 'glasliste', className: 'glasliste' }); l.setAttribute('popover', 'manual'); l.setAttribute('role', 'listbox'); document.body.append(l); }
  return l;
}

export function schliessen(fokus) {
  if (!offen) return; const o = offen; offen = null; const l = liste();
  if (l.matches(':popover-open')) l.hidePopover(); o.knopf.setAttribute('aria-expanded', 'false'); o.knopf.removeAttribute('aria-activedescendant'); if (fokus) o.knopf.focus();
}

function zeigen(o) {
  const l = liste(); offen = o; l.innerHTML = o.eintraege.length ? o.eintraege.map((x, i) => `<div role="option" id="gl${i}" class="${x.wert === o.wert ? 'gewaehlt' : ''}" aria-selected="${x.wert === o.wert}" data-i="${i}" ${x.translate ? '' : 'translate="no"'}><span>${x.html}</span>${x.zusatz ? `<small>${x.zusatz}</small>` : ''}${x.wert === o.wert ? HAKEN : ''}</div>`).join('') + (o.mehr ? `<div class="mehr">${o.mehr}</div>` : '') : `<div class="mehr">${o.leer}</div>`;
  if (!l.matches(':popover-open')) l.showPopover();
  const r = o.knopf.getBoundingClientRect(), unten = innerHeight - r.bottom - 12, oben = r.top - 12, nachOben = unten < 220 && oben > unten;
  Object.assign(l.style, { left: `${Math.max(8, Math.min(r.left, innerWidth - Math.max(r.width, 220) - 8))}px`, minWidth: `${Math.max(r.width, 200)}px`, maxWidth: `${Math.max(r.width, Math.min(460, innerWidth - 16))}px`, maxHeight: `${Math.min(360, nachOben ? oben : unten)}px`, top: nachOben ? 'auto' : `${r.bottom + 6}px`, bottom: nachOben ? `${innerHeight - r.top + 6}px` : 'auto' });
  o.knopf.setAttribute('aria-expanded', 'true'); markieren(o, Math.max(0, o.eintraege.findIndex((x) => x.wert === o.wert)));
}

function markieren(o, i) {
  const l = liste(), alt = l.querySelector('.aktiv'); alt?.classList.remove('aktiv'); o.aktiv = i; const e = l.querySelector(`[data-i="${i}"]`);
  if (e) { e.classList.add('aktiv'); e.scrollIntoView({ block: 'nearest' }); o.knopf.setAttribute('aria-activedescendant', e.id); }
}

function waehlen(o, i) {
  const x = o.eintraege[i]; if (!x) return; schliessen(true); o.uebernehmen(x.wert);
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

// ---- <select>
function auswahlKnopf(s) {
  s.dataset.glas = ++nr; s.classList.add('nativ'); s.tabIndex = -1; s.setAttribute('aria-hidden', 'true');
  const k = Object.assign(document.createElement('button'), { type: 'button', className: 'glaswahl', disabled: s.disabled });
  k.setAttribute('aria-haspopup', 'listbox'); k.setAttribute('aria-expanded', 'false'); k.setAttribute('aria-controls', 'glasliste');
  if (s.title) k.title = s.title;
  const name = s.getAttribute('aria-label') || s.closest('label')?.firstChild?.textContent?.trim(); if (name) k.setAttribute('aria-label', name);
  const text = () => s.options[s.selectedIndex]?.textContent ?? '';
  k.innerHTML = `<span${s.closest('[translate=no]') || s.hasAttribute('translate') ? ' translate="no"' : ''}>${esc(text())}</span>${PFEIL}`; s.after(k);
  const o = () => ({ knopf: k, wert: s.value, eintraege: [...s.options].map((x) => ({ wert: x.value, html: esc(x.textContent), translate: true })), uebernehmen: (w) => { s.value = w; k.firstChild.textContent = text(); s.dispatchEvent(new Event('change', { bubbles: true })); } });
  k.addEventListener('click', () => (offen?.knopf === k ? schliessen() : zeigen(o())));
  k.addEventListener('keydown', (e) => {
    if (offen?.knopf === k) return tasten(e);
    if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) { e.preventDefault(); zeigen(o()); }
  });
}

// ---- <input list>: Suchfeld mit Vorschlägen
function vorschlagsFeld(f) {
  const quelle = document.getElementById(f.getAttribute('list')); if (!quelle) return;
  f.dataset.glas = ++nr; const alle = [...quelle.options].map((x) => ({ wert: x.value, zusatz: x.textContent && x.textContent !== x.value ? esc(x.textContent) : '' }));
  f.removeAttribute('list'); f.setAttribute('role', 'combobox'); f.setAttribute('aria-autocomplete', 'list'); f.setAttribute('aria-expanded', 'false'); f.autocomplete = 'off';
  const o = () => {
    const q = f.value.trim().toLowerCase(), treffer = alle.filter((x) => x.wert.toLowerCase().includes(q)).sort((a, b) => a.wert.toLowerCase().startsWith(q) === b.wert.toLowerCase().startsWith(q) ? 0 : a.wert.toLowerCase().startsWith(q) ? -1 : 1);
    return { knopf: f, wert: null, eintraege: treffer.slice(0, 80).map((x) => ({ ...x, html: q ? esc(x.wert).replace(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'), (m) => `<mark>${m}</mark>`) : esc(x.wert) })), mehr: treffer.length > 80 ? `${treffer.length - 80} weitere, tippe weiter` : '', leer: 'Kein Treffer', uebernehmen: (w) => { f.value = w; f.dispatchEvent(new Event('change', { bubbles: true })); f.blur(); } };
  };
  f.addEventListener('focus', () => zeigen(o()));
  f.addEventListener('input', () => { zeigen(o()); markieren(offen, -1); });
  f.addEventListener('keydown', (e) => { if (offen?.knopf === f) tasten(e); else if (e.key === 'ArrowDown') { e.preventDefault(); zeigen(o()); } });
  f.addEventListener('blur', () => setTimeout(() => { if (offen?.knopf === f && !liste().matches(':hover')) schliessen(); }, 120));
}

let suche = '', suchUhr;
function tasten(e) {
  const o = offen, n = o.eintraege.length, feld = o.knopf.tagName === 'INPUT';
  const ziel = { ArrowDown: Math.min(n - 1, o.aktiv + 1), ArrowUp: Math.max(0, o.aktiv - 1), Home: 0, End: n - 1, PageDown: Math.min(n - 1, o.aktiv + 8), PageUp: Math.max(0, o.aktiv - 8) }[e.key];
  if (ziel !== undefined && !(feld && ['Home', 'End'].includes(e.key))) { e.preventDefault(); return markieren(o, ziel); }
  if (e.key === 'Enter' || (e.key === ' ' && !feld)) { if (o.aktiv >= 0) { e.preventDefault(); waehlen(o, o.aktiv); } return; }
  if (e.key === 'Escape' || e.key === 'Tab') { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); } return schliessen(e.key === 'Escape'); }
  if (!feld && e.key.length === 1) { // Anfangsbuchstaben tippen
    suche += e.key.toLowerCase(); clearTimeout(suchUhr); suchUhr = setTimeout(() => { suche = ''; }, 700);
    const i = o.eintraege.findIndex((x) => x.html.toLowerCase().startsWith(suche)); if (i >= 0) markieren(o, i);
  }
}

export function einrichten(wurzel) {
  if (wurzel.nodeType !== 1) return;
  for (const s of [...(wurzel.matches('select') ? [wurzel] : []), ...wurzel.querySelectorAll('select:not([data-glas])')]) if (!s.dataset.glas && !s.multiple) auswahlKnopf(s);
  for (const f of [...(wurzel.matches('input[list]') ? [wurzel] : []), ...wurzel.querySelectorAll('input[list]')]) vorschlagsFeld(f);
}

addEventListener('pointerdown', (e) => { if (offen && !liste().contains(e.target) && e.target !== offen.knopf) schliessen(); }, true);
addEventListener('click', (e) => { const z = e.target.closest?.('#glasliste [data-i]'); if (z && offen) waehlen(offen, +z.dataset.i); });
addEventListener('pointermove', (e) => { const z = e.target.closest?.('#glasliste [data-i]'); if (z && offen && +z.dataset.i !== offen.aktiv) markieren(offen, +z.dataset.i); });
addEventListener('resize', () => schliessen());
addEventListener('scroll', (e) => { if (offen && !liste().contains(e.target)) schliessen(); }, true);
