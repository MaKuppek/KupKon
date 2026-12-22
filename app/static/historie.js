// Ablage: Historie nachlesen, vergleichen, wiederherstellen und Berichte erstellen
import { STAND } from './rechner.js';
import { GEBIET, SPRACHE } from './i18n.js';

const ZEICHEN = { statik: '▣', dynamik: '∿', stand: '✎', bericht: '▤', vorher: '↶' };

export function historie({ frage, S, $, h, api, zahl, stellen3, melde, sicher, zeichne, oeffnen, buehne, fotosMachen }) {
  const uhr = (z) => new Date(z).toLocaleTimeString(GEBIET, { hour: '2-digit', minute: '2-digit' }), tag = (z) => new Date(z).toLocaleDateString(GEBIET, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const abzeichen = (e) => `<span class="nr ${STAND[e.stand][0]}" title="${STAND[e.stand][2]}">${STAND[e.stand][1]}</span>`;
  async function laden() { S.historie = await api('historie'); }

  function seite() {
    if (!S.historie) { laden().then(zeichne, (e) => melde(e.message)); return '<section class="glas blatt"><div class="warten"></div></section>'; }
    const alle = S.historie.eintraege, nur = S.hnur && S.teil, q = (S.hsuche ?? '').toLowerCase(), liste = alle.filter((e) => (!nur || e.teil === S.teil.id) && `${e.name} ${e.notiz} ${e.werkstoff} ${e.titel} ${e.aenderungen.join(' ')}`.toLowerCase().includes(q));
    let letzter = ''; const tage = [];
    for (const e of liste) { const t = tag(e.zeit); if (t !== letzter) { tage.push([t, []]); letzter = t; } tage.at(-1)[1].push(e); }
    return `<section class="glas blatt"><div class="reihe aus"><h1>Ablage</h1><span class="reihe">${S.teil ? '<button data-tat="standsichern">Stand sichern</button><button class="haupt" data-tat="bericht">Bericht erstellen</button>' : ''}</span></div>
      <p class="t2">Jede Rechnung wird hier festgehalten, auch wenn du die Konstruktion später löschst. Berichte liegen als PDF im Ordner <b class="pfad" translate="no">${h(S.historie.ort)}</b>.</p>
      <div class="reihe" style="flex-wrap:nowrap"><input id="hsuche" type="search" placeholder="Name, Notiz, Werkstoff oder Änderung suchen" value="${h(S.hsuche ?? '')}" aria-label="Historie durchsuchen">${S.teil ? `<button class="mini ${S.hnur ? '' : 'an'}" data-tat="hnur" data-wert="">Alle</button><button class="mini ${S.hnur ? 'an' : ''}" style="white-space:nowrap" data-tat="hnur" data-wert="1">Nur ${h(S.teil.name)}</button>` : ''}</div></section>
      ${tage.map(([t, es]) => `<section class="glas blatt"><h2>${t}</h2>${es.map((e) => `<div class="eintrag"><button class="ebild" data-tat="heintrag" data-wert="${e.id}" aria-label="Eintrag ansehen">${e.bild ? `<img src="api/historie/${e.id}/bild.jpg" alt="" loading="lazy">` : `<span>${ZEICHEN[e.art]}</span>`}</button>
        <div class="etext"><div class="reihe">${abzeichen(e)}<button class="link" data-tat="heintrag" data-wert="${e.id}">${h(e.name)}</button><span class="t2 klein">${uhr(e.zeit)}, ${h(e.titel)}${e.vorhanden ? '' : ', Konstruktion gelöscht'}</span></div>
        <div class="klein">${[e.werkstoff, e.sicherheit != null && `Sicherheit <b>${zahl(e.sicherheit, 2)}</b>`, e.verformung != null && `Verschiebung ${stellen3(e.verformung)} mm`, e.dauer != null && `Dauerfestigkeit <b>${zahl(e.dauer, 2)}</b>`, e.rechnungen && `${e.rechnungen} ${e.rechnungen === 1 ? 'Berechnung' : 'Berechnungen'}`].filter(Boolean).map((x) => x.startsWith?.('Sich') || x.startsWith?.('Dauer') ? x : h(x)).join(' · ')}</div>
        ${e.aenderungen.length ? `<ul class="klein aend">${e.aenderungen.slice(0, 5).map((x) => `<li>${h(x)}</li>`).join('')}${e.aenderungen.length > 5 ? `<li class="t2">und ${e.aenderungen.length - 5} weitere</li>` : ''}</ul>` : ''}${e.notiz ? `<p class="klein notiz" translate="no">${h(e.notiz)}</p>` : ''}</div>
        <div class="reihe eknopf">${e.bericht ? `<a class="knopf mini" href="api/historie/${e.id}/bericht.pdf" target="_blank" rel="noopener">PDF</a>` : ''}<button class="weg" data-tat="hweg" data-wert="${e.id}" aria-label="Eintrag löschen">✕</button></div></div>`).join('')}</section>`).join('') || `<section class="glas blatt"><p>${q || nur ? 'Dazu gibt es keinen Eintrag.' : 'Noch leer. Nach der ersten Rechnung steht hier der erste Eintrag.'}</p></section>`}`;
  }

  // ---- Eintrag ansehen
  const eintrag = sicher(async (id) => {
    const e = await api(`historie/${id}`), kurz = S.historie.eintraege.find((x) => x.id === +id), d = $('#dialog'), s = e.statik, a = e.dynamik?.antwort, f = e.fall, zeile = (n, w) => w == null || w === '' ? '' : `<dt>${n}</dt><dd>${w}</dd>`;
    d.classList.add('gross-dialog');
    d.innerHTML = `<form><h1>${h(e.name)}</h1><p class="t2">${tag(e.zeit)}, ${uhr(e.zeit)} Uhr, ${h(e.titel)}</p><div class="reihe" style="margin-bottom:10px"><span class="nr ${STAND[e.urteil.stand][0]}">${STAND[e.urteil.stand][1]}</span><b>${STAND[e.urteil.stand][2]}</b>${e.urteil.massgebend ? `<span class="t2">am stärksten ausgelastet: ${h(e.urteil.massgebend.name)}, ${zahl(e.urteil.massgebend.auslastung * 100, 0)} %</span>` : ''}</div>
      ${kurz?.bild ? `<img class="hgross" src="api/historie/${id}/bild.jpg" alt="Ansicht zum Zeitpunkt der Rechnung">` : ''}
      <div class="zwei" style="align-items:start"><div><h2>Eingaben</h2><dl>${zeile('Werkstoff', h(f.werkstoff))}${zeile('Streckgrenze', e.werkstoff.Re && `${zahl(e.werkstoff.Re)} MPa`)}${zeile('Rohteildicke', `${zahl(f.dicke, 2)} mm`)}${zeile('Soll-Sicherheit', zahl(f.soll, 2))}${zeile('Lager', f.lager.length || '')}${zeile('Feinheit', e.modell && f.feinheit)}${zeile('Drehzahl', f.dynamik.drehzahl && `${zahl(f.dynamik.drehzahl)} 1/min`)}</dl></div>
      <div><h2>Ergebnis</h2><dl>${s ? `${zeile('Sicherheit', zahl(s.sicherheit, 2))}${zeile('Höchste Spannung', `${stellen3(s.spannung)} MPa`)}${zeile('Verschiebung', `${stellen3(s.verformung)} mm`)}${zeile('Gewicht', `${stellen3(s.masse_kg)} kg`)}` : '<dt>Keine gültige Statik</dt><dd></dd>'}${e.dynamik ? zeile('Erste Eigenfrequenz', `${stellen3(e.dynamik.hz[0])} Hz`) : ''}${a?.dauer ? zeile('Dauerfestigkeit', `Sicherheit ${zahl(a.dauer.sicherheit, 2)}`) : ''}</dl></div></div>
      ${e.lasten.length ? `<h2>Lasten</h2><div class="breit"><table><thead><tr><th>Last</th><th>Richtung</th><th>Wo</th><th>Verlauf</th></tr></thead><tbody>${e.lasten.map((l) => `<tr><td>${h(l.was)}</td><td>${h(l.richtung)}</td><td>${h(l.wo)}</td><td>${h(l.verlauf)}</td></tr>`).join('')}</tbody></table></div>` : ''}
      ${s?.stellen.length ? `<h2 style="margin-top:14px">Schwachstellen</h2><ul>${s.stellen.map((x) => `<li>${h(x.ursache)}: ${stellen3(x.spannung)} MPa, Sicherheit ${zahl(x.sicherheit, 2)}</li>`).join('')}</ul>` : ''}
      ${e.rechnungen.length ? `<h2 style="margin-top:14px">Berechnungen</h2><ul>${e.rechnungen.map((x) => `<li>${h(x.name)}${x.auslastung == null ? '' : `: ${zahl(x.auslastung * 100, 0)} % ausgelastet`}</li>`).join('')}</ul>` : ''}
      ${e.urteil.luecken.length ? `<h2 style="margin-top:14px">Damals offen</h2><ul>${e.urteil.luecken.map((x) => `<li>${h(x)}</li>`).join('')}</ul>` : ''}
      <label style="margin-top:14px">Notiz<textarea name="notiz" rows="2" maxlength="1000">${h(e.notiz)}</textarea></label>
      <div class="reihe" style="margin-top:16px"><button class="haupt">Notiz speichern</button>${kurz?.vorhanden ? '<button type="button" data-zurueck>Diesen Stand wiederherstellen</button>' : ''}${kurz?.bericht ? `<a class="knopf" href="api/historie/${id}/bericht.pdf" target="_blank" rel="noopener">PDF öffnen</a>` : ''}<button type="button" data-zu>Schließen</button></div></form>`;
    d.onchange = null; d.onclose = () => { d.onclick = d.onclose = null; d.classList.remove('gross-dialog'); };
    $('form', d).onsubmit = async (ev) => { ev.preventDefault(); try { await api(`historie/${id}`, 'PUT', { notiz: ev.target.notiz.value.trim() }); d.close(); await laden(); zeichne(); } catch (x) { melde(x.message); d.close(); } };
    d.onclick = async (ev) => {
      if ('zu' in ev.target.dataset) return d.close(); if (!('zurueck' in ev.target.dataset)) return;
      if (!await frage('Diesen Stand wiederherstellen?', 'Lager, Lasten, Einstellungen und Berechnungen werden ersetzt. Der jetzige Stand wird vorher in der Ablage gesichert. Danach musst du neu rechnen.', 'Wiederherstellen')) return;
      d.close(); try { const { teil } = await api(`historie/${id}/wiederherstellen`, 'POST'); S.historie = null; await oeffnen(teil); melde('Der Stand ist wiederhergestellt.', true); } catch (x) { melde(x.message); }
    };
    d.showModal(); d.scrollTop = 0;
  });

  // ---- Bericht
  function bericht() {
    const d = $('#dialog'), u = S.teil.urteil, offen = u.punkte.filter((p) => p.stand === 'offen');
    d.innerHTML = `<form><h1>Bericht erstellen</h1><p class="klein t2" id="bmeldung">Das PDF enthält Urteil, Bilder, Ergebnisse, Berechnungen und Annahmen. Es wird zusammen mit Modell und Daten abgelegt.</p>
      ${offen.length ? `<p class="hinweis"><b>Noch offen:</b> ${offen.map((p) => h(p.name)).join(', ')}. Veraltete Ergebnisse kommen nicht in den Bericht. Rechne sie vorher neu.</p>` : ''}
      <label>Titel<input name="titel" required maxlength="120" value="${h(S.teil.name)}"></label><label style="margin-top:10px">Bearbeitet von (freiwillig)<input name="bearbeiter" maxlength="80" value="${h(localStorage.bearbeiter ?? '')}"></label>
      <label style="margin-top:10px">Bemerkung<textarea name="bemerkung" rows="3" maxlength="4000" placeholder="Zweck, Zeichnungsnummer, Änderungsstand"></textarea></label>
      <label class="haken" style="margin:12px 0 0"><input type="checkbox" name="bilder" checked>Bilder aus der 3D-Ansicht</label><label class="haken" style="margin:6px 0 0"><input type="checkbox" name="wege" checked>Rechenwege der Berechnungen</label><label class="haken" style="margin:6px 0 16px"><input type="checkbox" name="dfmea" checked>DFMEA</label>
      <div class="reihe"><button class="haupt">Erstellen</button><button type="button" data-zu>Schließen</button></div></form>`;
    d.onchange = null; d.onclose = () => { d.onclick = d.onclose = null; }; d.onclick = (ev) => { if ('zu' in ev.target.dataset) d.close(); };
    $('form', d).onsubmit = async (ev) => {
      ev.preventDefault(); const f = ev.target, knopf = $('.haupt', f); knopf.disabled = true; knopf.textContent = 'Wird erstellt …'; localStorage.bearbeiter = f.bearbeiter.value.trim();
      try {
        const r = await api(`teile/${S.teil.id}/bericht`, 'POST', { titel: f.titel.value.trim(), bearbeiter: f.bearbeiter.value.trim(), bemerkung: f.bemerkung.value.trim(), rechenwege: f.wege.checked, dfmea: f.dfmea.checked, sprache: SPRACHE, bilder: f.bilder.checked ? fotosMachen() : {} });
        S.historie = null; f.innerHTML = `<h1>Bericht ist fertig</h1><p>Er liegt hier:</p><p class="pfad" translate="no">${h(r.ort)}</p><div class="reihe"><a class="knopf haupt" href="api/historie/${r.id}/bericht.pdf" target="_blank" rel="noopener">PDF öffnen</a><button type="button" data-zu>Schließen</button></div>`; if (S.bereich === 'ablage') zeichne();
      } catch (x) { const m = $('#bmeldung'); m.textContent = x.message; m.className = 'hinweis k'; knopf.disabled = false; knopf.textContent = 'Erstellen'; }
    };
    if (!d.open) d.showModal();
  }
  function sichern() {
    const d = $('#dialog'); d.innerHTML = `<form><h1>Stand sichern</h1><p class="t2">Hält Eingaben und Ergebnisse fest, damit du später vergleichen oder zurückkehren kannst.</p><label>Notiz<textarea name="notiz" rows="3" maxlength="1000" placeholder="Zum Beispiel: Entwurf mit 12 mm Blech" autofocus></textarea></label><div class="reihe" style="margin-top:16px"><button class="haupt">Sichern</button><button type="button" data-zu>Schließen</button></div></form>`;
    d.onchange = null; d.onclose = () => { d.onclick = d.onclose = null; }; d.onclick = (ev) => { if ('zu' in ev.target.dataset) d.close(); };
    $('form', d).onsubmit = async (ev) => { ev.preventDefault(); try { const { id } = await api(`teile/${S.teil.id}/historie`, 'POST', { notiz: ev.target.notiz.value.trim() }); d.close(); await bildDazu(id); await laden(); zeichne(); melde('Der Stand ist gesichert.', true); } catch (x) { d.close(); melde(x.message); } };
    d.showModal();
  }
  // Kleines Bild zum Eintrag; fehlt es, ist das kein Beinbruch
  async function bildDazu(id) { try { const f = fotosMachen(true), b = f.statik ?? f.dauer ?? f.modell; if (b) await api(`historie/${id}/bild`, 'POST', { bild: b }); } catch (x) { console.error(x); } }

  $('#werk').addEventListener('input', (e) => { if (e.target.id !== 'hsuche') return; S.hsuche = e.target.value; const p = e.target.selectionStart; zeichne(); const s = $('#hsuche'); s.focus(); s.setSelectionRange(p, p); });
  return { seite, bildDazu, TATEN: { heintrag: eintrag, bericht, standsichern: sichern, hnur: (w) => { S.hnur = !!w; zeichne(); }, hweg: sicher(async (w) => { if (!await frage('Eintrag löschen?', 'Er verschwindet aus der Historie. Dateien im Ablageordner bleiben liegen.')) return; await api(`historie/${w}`, 'DELETE'); await laden(); zeichne(); }) } };
}
