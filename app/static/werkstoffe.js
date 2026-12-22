// Werkstoffdatenbank: suchen, bearbeiten, ergänzen, zurücksetzen
const NAMEN = { Re: 'Streckgrenze', Rm: 'Zugfestigkeit', E: 'E-Modul', nu: 'Querkontraktion', dichte: 'Dichte' };
const FILTER = { alle: 'Alle', voll: 'Vollständig', richt: 'Richtwerte', luecke: 'Unvollständig', meine: 'Von mir' };

export function werkstoffe({ frage, S, $, h, api, zahl, lies, melde, sicher, zeichne, geaendert, auffrischen }) {
  const meins = (w) => w.eigen || w.geaendert, quelle = (w) => w.quelle || 'eigene Eingabe, ungeprüft';
  const spanne = (w, i, k) => { if (!w.stufen?.length) return w[k] ? zahl(w[k]) : '–'; const a = w.stufen.map((s) => s[i]).filter(Boolean); if (!a.length) return '–'; const u = Math.min(...a), o = Math.max(...a); return u === o ? zahl(o) : `${zahl(o)} bis ${zahl(u)}`; };

  function seite() {
    const q = (S.wsuche ?? '').toLowerCase(), f = S.wfilter ?? 'alle';
    const liste = S.werkstoffe.filter((w) => `${w.name} ${w.quelle ?? ''}`.toLowerCase().includes(q) && (f === 'alle' || (f === 'voll' ? !w.fehlt.length && !w.richtwert : f === 'richt' ? w.richtwert : f === 'luecke' ? w.fehlt.length : meins(w))));
    return `<section class="glas blatt"><div class="reihe aus"><h1>Werkstoffe</h1><button class="haupt" data-tat="werkstoffneu">+ Neuer Werkstoff</button></div>
      <p class="t2">Jeden Werkstoff kannst du ändern. Das Original bleibt erhalten.</p>
      <div class="reihe" style="flex-wrap:nowrap"><input id="wsuche" type="search" placeholder="Nummer oder Name suchen, zum Beispiel 1.4404" value="${h(S.wsuche ?? '')}" aria-label="Werkstoff suchen">${Object.entries(FILTER).map(([k, n]) => `<button class="mini ${k === f ? 'an' : ''}" style="white-space:nowrap" data-tat="werkstofffilter" data-wert="${k}">${n}</button>`).join('')}</div></section>
    <section class="glas blatt"><p class="klein t2">${liste.length} von ${S.werkstoffe.length}. Klick auf eine Zeile zum Bearbeiten.</p><div class="breit"><table class="wtafel"><thead><tr><th>Werkstoff</th><th class="r">Streckgrenze<br>MPa</th><th class="r">Zugfestigkeit<br>MPa</th><th class="r">E-Modul<br>MPa</th><th class="r">Querkon-<br>traktion</th><th class="r">Dichte<br>kg/dm³</th><th>Stand</th></tr></thead><tbody>${liste.map((w) => `<tr data-tat="werkstoffauf" data-wert="${h(w.name)}"><td><button class="link">${h(w.name)}</button>${w.name === S.teil?.fall.werkstoff ? ' <span class="klein t2">in Benutzung</span>' : ''}</td><td class="r zahl">${w.sproede && !spanneDa(w) ? 'spröde' : spanne(w, 1, 'Re')}</td><td class="r zahl">${spanne(w, 2, 'Rm')}</td><td class="r zahl">${w.E ? zahl(w.E) : '–'}</td><td class="r zahl">${w.nu != null ? zahl(w.nu, 3) : '–'}</td><td class="r zahl">${w.dichte ? zahl(w.dichte, 2) : '–'}</td><td><span class="punkt ${w.fehlt.length ? 'w' : w.richtwert ? 'r' : 'g'}">${w.fehlt.length ? `${w.fehlt.length} ${w.fehlt.length === 1 ? 'Wert fehlt' : 'Werte fehlen'}` : w.richtwert ? 'Richtwert, ungeprüft' : 'vollständig'}</span>${meins(w) ? `<br><span class="klein t2">${w.eigen ? 'eigener' : 'von dir geändert'}</span>` : ''}</td></tr>`).join('')}</tbody></table></div>${liste.length ? '' : '<p>Dazu gibt es keinen Werkstoff.</p>'}</section>`;
  }
  const spanneDa = (w) => w.Re > 0 || w.stufen?.some((s) => s[1] > 0);

  function dialog(name) {
    const w = S.werkstoffe.find((x) => x.name === name), d = $('#dialog'), vor = { ...Object.fromEntries(Object.entries(w ?? {}).filter(([, v]) => v != null)) };
    const x = { stufen: (w?.stufen ?? []).map((s) => [...s]), sproede: !!w?.sproede }, t = (v) => v == null || v === 0 ? '' : h(zahl(v, 4));
    const feld = (k, n, p) => `<label class="${w && vor[k] == null && w.fehlt.includes(k) ? 'luecke' : ''}">${n}<input name="${k}" inputmode="decimal" placeholder="${p}" value="${k === 'nu' && vor.nu === 0 ? '0' : t(vor[k])}"></label>`;
    const fest = () => x.stufen.length ? `<div class="stufe klein t2"><span>bis Dicke in mm</span><span>Streckgrenze in MPa</span><span>Zugfestigkeit in MPa</span><span></span></div>${x.stufen.map((s, i) => `<div class="stufe">${s.map((v, j) => `<input inputmode="decimal" data-stufe="${i}.${j}" value="${t(v)}" aria-label="${['bis Dicke', 'Streckgrenze', 'Zugfestigkeit'][j]} Stufe ${i + 1}">`).join('')}<button type="button" class="weg" data-stufeweg="${i}" aria-label="Stufe entfernen">✕</button></div>`).join('')}<button type="button" class="mini" data-stufeneu>+ Dicke</button>`
      : `<div class="zwei">${feld('Re', 'Streckgrenze in MPa', x.sproede ? 'bei spröde nicht nötig' : '355')}${feld('Rm', 'Zugfestigkeit in MPa', '470')}</div><button type="button" class="mini" data-stufeneu>Werte je nach Dicke eintragen</button>`;
    d.innerHTML = `<form><h1>${w ? 'Werkstoff bearbeiten' : 'Neuer Werkstoff'}</h1><p class="klein t2" id="wmeldung">${w?.fehlt.length ? `Es fehlt noch: ${w.fehlt.map((k) => NAMEN[k]).join(', ')}. ${h(w.hinweis ?? '')} Du kannst auch mit Lücken speichern.` : w?.richtwert ? `<b>Das sind übliche Mindestwerte, noch nicht geprüft.</b> Vergleiche sie mit Datenblatt oder Zeugnis und trag die Quelle ein. Speichern bestätigt die Werte. ${h(w.hinweis ?? '')}` : 'Nimm Mindestwerte aus Datenblatt oder Zeugnis.'}</p>
      <label style="margin-bottom:10px">Name<input name="name" required maxlength="120" value="${h(w?.name ?? '')}" placeholder="z. B. 1.8714 Hardox 450" ${w ? 'readonly' : ''}></label>
      <h2>Festigkeit</h2><div id="festigkeit">${fest()}</div>
      <h2 style="margin-top:16px">Weitere Werte</h2><div class="zwei">${feld('E', 'E-Modul in MPa', '210.000')}${feld('nu', 'Querkontraktion', '0,3')}${feld('dichte', 'Dichte in kg/dm³', '7,85')}${feld('Rd', 'Druckfestigkeit in MPa (nur spröde)', 'leer = wie Zug')}</div>
      <label class="haken" style="margin-bottom:10px"><input type="checkbox" name="sproede" ${x.sproede ? 'checked' : ''}>Spröde, zum Beispiel Grauguss</label>
      <label>Quelle<input name="quelle" maxlength="300" value="${h(w && !w.richtwert && !w.fehlt.length ? w.quelle ?? '' : '')}" placeholder="Datenblatt, Zeugnis, Norm" ${w?.richtwert ? 'required' : ''}></label>${w?.richtwert ? `<p class="klein t2" style="margin:6px 0 0">Bisher: ${h(w.quelle)}</p>` : w && !meins(w) ? '<p class="klein t2" style="margin:6px 0 0">Änderst du Werte, passe bitte auch die Quelle an.</p>' : ''}
      <div class="reihe" style="margin-top:18px"><button class="haupt">${w?.richtwert ? 'Geprüft, speichern' : 'Speichern'}</button>${S.teil && w && w.name !== S.teil.fall.werkstoff ? '<button type="button" data-nehmen>Für die Konstruktion nehmen</button>' : ''}${w && meins(w) ? `<button type="button" data-zurueck>${w.eigen ? 'Löschen' : 'Auf Original zurücksetzen'}</button>` : ''}<button type="button" data-zu>Schließen</button></div></form>`;
    const merken = () => { for (const k of ['Re', 'Rm']) { const e = $(`[name=${k}]`, d); if (e) vor[k] = e.value.trim() ? lies(e.value, true) : null; } };
    const fehler = (e) => { const m = $('#wmeldung'); m.textContent = e.message; m.className = 'hinweis k'; d.scrollTop = 0; };
    const fertig = async () => { if (S.teil) await auffrischen(); d.close(); zeichne(); };
    d.onclose = () => { d.onclick = d.onchange = d.onclose = null; };
    d.onchange = (e) => {
      const s = e.target.dataset.stufe; if (s) { const [i, j] = s.split('.'); x.stufen[i][j] = e.target.value.trim() ? lies(e.target.value, true) : 0; }
      if (e.target.name === 'sproede') { merken(); x.sproede = e.target.checked; $('#festigkeit').innerHTML = fest(); }
    };
    d.onclick = async (e) => {
      const { stufeweg, stufeneu, zu, zurueck, nehmen } = e.target.dataset;
      if (zu !== undefined) d.close();
      else if (stufeneu !== undefined) { merken(); x.stufen.push(x.stufen.length ? [0, 0, 0] : [16, vor.Re || 0, vor.Rm || 0]); $('#festigkeit').innerHTML = fest(); }
      else if (stufeweg !== undefined) { const [s] = x.stufen.splice(+stufeweg, 1); if (!x.stufen.length) { vor.Re = s[1]; vor.Rm = s[2]; } $('#festigkeit').innerHTML = fest(); }
      else if (nehmen !== undefined) { S.teil.fall.werkstoff = w.name; d.close(); geaendert(); melde(`${w.name} gilt jetzt für „${S.teil.name}“.`, true); }
      else if (zurueck !== undefined) { if (!await (w.eigen ? frage(`„${w.name}“ löschen?`, 'Der Werkstoff verschwindet aus deiner Liste.') : frage('Auf Original zurücksetzen?', `Deine Änderungen an „${w.name}“ gehen verloren.`, 'Zurücksetzen'))) return; try { S.werkstoffe = await api(`werkstoffe/${encodeURIComponent(w.name)}`, 'DELETE'); await fertig(); } catch (f) { fehler(f); } }
    };
    $('form', d).onsubmit = async (e) => {
      e.preventDefault();
      try {
        const g = Object.fromEntries(new FormData(e.target)), neu = { name: g.name.trim(), quelle: g.quelle.trim(), sproede: !!g.sproede, stufen: [...x.stufen].sort((a, b) => a[0] - b[0]) };
        if (!w && S.werkstoffe.some((y) => y.name.toLowerCase() === neu.name.toLowerCase())) throw Error('Diesen Namen gibt es schon. Nimm einen anderen oder bearbeite den vorhandenen Werkstoff.');
        for (const k of ['Re', 'Rm', 'E', 'nu', 'dichte', 'Rd']) if (g[k]?.trim()) { neu[k] = lies(g[k], true); if (!Number.isFinite(neu[k])) throw Error(`${NAMEN[k] ?? 'Druckfestigkeit'}: „${g[k]}“ ist keine Zahl.`); }
        if (neu.stufen.some((s) => s.some((v) => !Number.isFinite(v)))) throw Error('In den Werten je Dicke steht etwas, das keine Zahl ist.');
        S.werkstoffe = await api('werkstoffe', 'PUT', neu); await fertig();
      } catch (f) { fehler(f); }
    };
    if (!d.open) d.showModal();
  }
  $('#werk').addEventListener('input', (e) => { if (e.target.id !== 'wsuche') return; S.wsuche = e.target.value; const p = e.target.selectionStart; zeichne(); const s = $('#wsuche'); s.focus(); s.setSelectionRange(p, p); });
  return { seite, TATEN: { werkstoff: () => dialog(S.teil?.fall.werkstoff), werkstoffneu: () => dialog(), werkstoffauf: (w) => dialog(w), werkstofffilter: (w) => { S.wfilter = w; zeichne(); } } };
}
