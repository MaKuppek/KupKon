// Rechner und Gesamturteil: Formelsammlung, Rechenblatt, Suche nach Maßen, eigene Formeln
import { skizze, SKIZZEN } from './skizzen.js';
import { SPRACHE, t as tr } from './i18n.js';

const GRIECH = { alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', eta: 'η', theta: 'θ', kappa: 'κ', mu: 'µ', nu: 'ν', rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', psi: 'ψ', omega: 'ω', Delta: 'Δ', Phi: 'Φ', Omega: 'Ω', lam: 'λ', pi: 'π' };
export const STAND = { passt: ['g', '✓', 'Passt'], nicht: ['k', '✕', 'Passt nicht'], offen: ['w', '!', 'Noch offen'], info: ['s', 'i', 'Ohne Nachweis'], leer: ['s', '–', 'Noch nichts gerechnet'] };

export function rechner({ frage, S, $, h, api, zahl, stellen3, lies, melde, sicher, zeichne, neuLaden, oeffnen }) {
  const sym = (n) => { const [a, ...b] = n.split('_'); return `<i>${h(GRIECH[a] ?? a)}</i>${b.length ? `<sub>${h(b.join(','))}</sub>` : ''}`; };
  const prozent = (x) => x == null ? '–' : x > 9.99 ? '> 999 %' : `${zahl(x * 100, x < 0.1 ? 1 : 0)} %`;
  const LEER = { id: 'blatt', name: 'Rechenblatt', text: '', quelle: '', eingaben: [], schritte: [], nachweise: [] };
  const vorlage = (id) => id === 'blatt' ? aktuell()?.blattvorlage ?? LEER : S.vorlagen.find((v) => v.id === id);
  const aktuell = () => S.teil?.rechnungen.find((r) => r.id === S.rechnung);
  const weg = (r, rest = '') => `teile/${S.teil.id}/rechnungen/${r.id}${rest}`;
  const abzeichen = (stand) => `<span class="nr ${STAND[stand][0]}" title="${STAND[stand][2]}">${STAND[stand][1]}</span>`;
  const standVon = (r) => S.teil.urteil.punkte.find((p) => p.ziel === r.id) ?? { stand: 'offen', auslastung: null };
  const balken = (a, stand) => a == null ? '' : `<span class="messung" title="Auslastung ${prozent(a)}"><i class="${STAND[stand][0]}" style="width:${Math.min(a, 1.25) / 1.25 * 100}%"></i></span>`;

  // ---- Liste links
  const liste = () => `<section class="schritt"><h2>Berechnungen</h2>${S.teil.rechnungen.map((r) => { const p = standVon(r); return `<div class="zeile ${r.id === S.rechnung ? 'an' : ''}"><button data-tat="rechnung" data-wert="${r.id}">${h(r.name)}</button><span class="klein t2 zahl">${p.auslastung == null ? '' : prozent(p.auslastung)}</span>${abzeichen(p.stand)}</div>`; }).join('') || '<p class="klein t2">Noch keine.</p>'}
    <button class="${S.rechnung ? '' : 'an'}" style="width:100%;margin-top:10px" data-tat="sammlung">+ Berechnung</button></section>`;

  const SCHNELL = [['halteblech', 'Blechdicke auf Biegung'], ['zugstab', 'Querschnitt auf Zug'], ['platte_kraft', 'Plattendicke, Einzelkraft'], ['kreisplatte', 'Plattendicke, Druck'], ['traeger', 'Trägerhöhe'], ['welle', 'Wellendurchmesser'], ['bolzen', 'Bolzendurchmesser'], ['schraube', 'Schraubengröße'], ['kehlnaht', 'Nahtdicke']];

  // ---- Formelsammlung
  function sammlung() {
    const q = (S.suche ?? '').toLowerCase(), passt = S.vorlagen.filter((v) => `${v.name} ${v.gruppe} ${v.text}`.toLowerCase().includes(q)), gruppen = [...new Set(passt.map((v) => v.gruppe))];
    return `<section class="glas blatt"><div class="reihe aus"><h1>Was möchtest du berechnen?</h1><span class="reihe"><button class="haupt" data-tat="anlegen" data-wert="blatt" title="Frei rechnen wie auf Papier, mit Einheiten">+ Rechenblatt</button><button data-tat="blattladen" title="Ein gespeichertes Rechenblatt öffnen (Textdatei)">Rechenblatt laden</button><input type="file" id="blattdatei" accept=".txt,text/plain" hidden><button data-tat="eigene" data-wert="neu">+ Eigene Formel</button></span></div><input id="suche" type="search" placeholder="Suchen, zum Beispiel Schraube oder Platte" value="${h(S.suche ?? '')}" aria-label="Berechnung suchen"></section>
    ${q ? '' : `<section class="glas blatt"><h2>Rechenblätter zum Anfangen</h2><p class="klein t2">Freie Zeilen wie auf Papier, mit Einheiten. Öffnen, Werte ändern, fertig.</p><div class="kacheln">${STARTBLAETTER[SPRACHE].map(([n], i) => `<div class="kachel"><button data-tat="startblatt" data-wert="${i}"><span class="skizze leer">∑</span><b translate="no">${h(n)}</b></button></div>`).join('')}</div></section>`}
    ${q ? '' : `<section class="glas blatt"><h2>Kraft bekannt, Mindeststärke gesucht</h2><p class="klein t2">Trag nur Kraft und Abmessungen ein. Das Mindestmaß steht sofort oben im Ergebnis.</p><div class="kacheln">${SCHNELL.map(([id, n]) => { const v = vorlage(id); return `<div class="kachel"><button data-tat="anlegen" data-wert="${id}">${skizze(v.skizze)}<b>${n}</b></button></div>`; }).join('')}</div></section>`}
    ${gruppen.map((g) => `<section class="glas blatt"><h2>${h(g)}</h2><div class="kacheln">${passt.filter((v) => v.gruppe === g).map((v) => `<div class="kachel"><button data-tat="anlegen" data-wert="${v.id}">${skizze(v.skizze, null, v.bild) || '<span class="skizze leer">ƒ</span>'}<b>${h(v.name)}</b></button>${v.eigen ? `<span class="reihe"><button class="weg klein" data-tat="eigene" data-wert="${v.id}">Bearbeiten</button><button class="weg klein" data-tat="eigeneweg" data-wert="${v.id}">Löschen</button></span>` : ''}</div>`).join('')}</div></section>`).join('') || '<section class="glas blatt"><p>Dazu gibt es keine Vorlage. Lege mit „Eigene Formel“ selbst eine an.</p></section>'}`;
  }

  // ---- Rechenblatt
  function ergebnisKasten(r) {
    const v = vorlage(r.vorlage), p = standVon(r), letzte = r.schritte.filter((s) => s.wert != null && !s.versteckt);
    const lueck = Object.values(r.fehlt), ausWerkstoff = v.eingaben.some((e) => r.fehlt[e.id] && e.aus);
    return `${r.fehler ? `<p class="hinweis k">${h(r.fehler)}</p>` : ''}${lueck.length ? `<p class="hinweis"><b>Es fehlt noch:</b> ${h(lueck.join(', '))}.${ausWerkstoff ? ` Für ${h(S.teil.fall.werkstoff)} ist das nicht hinterlegt. <button class="mini" data-tat="werkstoff">Werkstoff ergänzen</button>` : ''}</p>` : ''}
      <div class="reihe" style="margin-bottom:12px">${abzeichen(p.stand)}<b style="font-size:19px">${STAND[p.stand][2]}</b></div>
      ${r.nachweise.map(nachweis).join('')}
      <dl>${letzte.map((s) => `<dt>${s.name === s.id ? sym(s.id) : h(s.name)}</dt><dd>${stellen3(s.wert)} ${h(s.einheit)}</dd>`).join('')}</dl>`;
  }
  function nachweis(n) {
    const st = n.auslastung == null ? 'offen' : n.auslastung <= 1.0005 ? 'passt' : 'nicht';
    return `<div class="nachweis"><div class="reihe aus"><span translate="${aktuell()?.vorlage === 'blatt' ? 'no' : 'yes'}">${h(n.name)}</span><b class="zahl">${prozent(n.auslastung)}</b></div>${balken(n.auslastung, st)}<span class="klein t2 zahl">${sym(n.ist)} = ${n.istwert ? `${stellen3(n.istwert[0])} ${h(n.istwert[1])}` : '?'} ${n.min ? '≥' : '≤'} ${sym(n.grenze)} = ${n.grenzwert ? `${stellen3(n.grenzwert[0])} ${h(n.grenzwert[1])}` : '?'}</span></div>`;
  }
  // Maß suchen: gleiche Bedienung für Vorlagen und Rechenblatt
  function suchKasten(r, felder, ziele) {
    if (!felder.length || !ziele.length) return '';
    const such = S.such?.id === r.id ? S.such : (S.such = { id: r.id, groesse: (felder.find((e) => e.reihe) ?? felder[0]).id, ziel: ziele[0][0], soll: '' });
    if (!felder.some((e) => e.id === such.groesse)) such.groesse = felder[0].id;
    if (!ziele.some(([k]) => k === such.ziel)) such.ziel = ziele[0][0];
    return `<section class="glas blatt nodruck"><h2>Maß suchen</h2><div class="suchzeile"><label>Gesucht<select data-such="groesse">${felder.map((e) => `<option value="${e.id}" ${e.id === such.groesse ? 'selected' : ''}>${h(e.name)}</option>`).join('')}</select></label><label>so, dass<select data-such="ziel">${ziele.map(([k, n]) => `<option value="${k}" ${k === such.ziel ? 'selected' : ''}>${h(n)}</option>`).join('')}</select></label>${such.ziel === 'auslastung' ? '' : `<label>Wert in ${h(r.schritte.find((s) => s.id === such.ziel)?.einheit || '1')}<input inputmode="decimal" data-such="soll" value="${h(such.soll)}"></label>`}<button class="haupt" data-tat="suchen">Suchen</button></div><div id="fund"></div><div id="diagramm"></div></section>`;
  }

  // ---- Freies Rechenblatt: getippte Zeilen links, gerechnetes Blatt rechts
  // Rechenblätter zum Anfangen, je Sprache
  const STARTBLAETTER = {
    de: [
      ['Lasche auf Zug', '# Lasche auf Zug\nF = 12,5 kN\nb = 40 mm   # Breite\nt = 8 mm    # Dicke\nd = 13 mm   # Bohrung\n\nA = (b - d)*t\nsigma = F/A -> MPa\nsigma <= Re/S   # Spannung im Restquerschnitt'],
      ['Träger IPE', '# Einfeldträger, Einzellast in der Mitte\nF = 8 kN\nL = 2 m\nI = IPE_Iy(160)\nW = IPE_Wy(160)\n\nM = F*L/4 -> kNm\nsigma = M/W -> MPa\nsigma <= Re/S   # Biegung\nf = F*L^3/(48*E*I) -> mm\nf <= L/300   # Durchbiegung L/300\n\ndiagramm(f; L; 1 m; 4 m)   # Durchbiegung über Stützweite'],
      ['Schraube auf Zug', '# Schraube 8.8 auf Zug, ohne Vorspannung\nF = 20 kN\nd = 10; 12; 16 mm   # Gewinde M10, M12, M16\nA_s = gewinde_As(d)\nR_p = 640 MPa   # Streckgrenze 8.8\n\nsigma = F/A_s -> MPa\nsigma <= R_p/S   # Zug in der Schraube'],
      ['Welle auf Torsion', '# Welle aus Leistung und Drehzahl\nP = 5,5 kW\nn = 1450 1/min\nd = 30 mm\n\nM_t = P/(2*pi*n) -> Nm\nW_t = pi*d^3/16 -> mm³\ntau = M_t/W_t -> MPa\ntau <= Re/(wurzel(3)*S)   # Schub nach Gestaltänderungshypothese'],
    ],
    en: [
      ['Plate in tension', '# Plate in tension\nF = 12.5 kN\nb = 40 mm   # width\nt = 8 mm    # thickness\nd = 13 mm   # hole\n\nA = (b - d)*t\nsigma = F/A -> MPa\nsigma <= Re/S   # stress in net section'],
      ['IPE beam', '# Simply supported beam, point load at mid-span\nF = 8 kN\nL = 2 m\nI = IPE_Iy(160)\nW = IPE_Wy(160)\n\nM = F*L/4 -> kNm\nsigma = M/W -> MPa\nsigma <= Re/S   # bending\nf = F*L^3/(48*E*I) -> mm\nf <= L/300   # deflection L/300\n\ndiagramm(f; L; 1 m; 4 m)   # deflection over span'],
      ['Bolt in tension', '# Bolt 8.8 in tension, no preload\nF = 20 kN\nd = 10; 12; 16 mm   # thread M10, M12, M16\nA_s = gewinde_As(d)\nR_p = 640 MPa   # yield strength 8.8\n\nsigma = F/A_s -> MPa\nsigma <= R_p/S   # tension in the bolt'],
      ['Shaft in torsion', '# Shaft from power and speed\nP = 5.5 kW\nn = 1450 1/min\nd = 30 mm\n\nM_t = P/(2*pi*n) -> Nm\nW_t = pi*d^3/16 -> mm³\ntau = M_t/W_t -> MPa\ntau <= Re/(wurzel(3)*S)   # shear, von Mises'],
    ],
  };
  const BEISPIEL = '# Lasche auf Zug\nF = 12,5 kN\nb = 40 mm   # Breite\nt = 8 mm    # Dicke\nd = 13 mm   # Bohrung\n\nA = (b - d)*t\nsigma = F/A -> MPa\nsigma <= Re/S   # Spannung im Restquerschnitt';
  function blattAusgabe(r) {
    const sch = Object.fromEntries(r.schritte.map((s) => [s.id, s])), ein = Object.fromEntries(r.eingaben.map((e) => [e.id, e]));
    return (r.reihen ?? []).map((z) => zeilenNr(z, (() => {
      if (z.art === 'leer') return '<div class="bz leer"></div>';
      if (z.art === 'text') return `<p class="bz text" translate="no">${h(z.text)}</p>`;
      if (z.art === 'fehler') return `<div class="bz fehler"><span><b>Zeile ${z.zeile}:</b> ${h(z.text)}</span><code translate="no">${h(z.quelle)}</code></div>`;
      if (z.art === 'eingabe') {
        const e = ein[z.id], woher = z.aus ? (e?.woher === 'werkstoff' ? (z.id === 'S' ? 'aus Konstruktion' : 'aus Werkstoff') : 'fehlt') : '';
        if (z.varianten) return `<div class="bz ein"><math><mrow>${sym2(z.id)}<mo>=</mo><mn>${z.varianten.map(stellen3).join('; ')}</mn>${z.einheit ? `<mspace width="0.17em"/><mtext>${h(z.einheit)}</mtext>` : ''}</mrow></math><span class="klein t2">Varianten, oben gerechnet mit dem ersten Wert</span></div>`;
        return `<div class="bz ein"><math><mrow>${sym2(z.id)}<mo>=</mo>${e?.wert == null ? '<mi>?</mi>' : `<mn>${stellen3(e.wert)}</mn>${z.einheit ? `<mspace width="0.17em"/><mtext>${h(z.einheit)}</mtext>` : ''}`}</mrow></math><span class="klein t2"${woher ? '' : ' translate="no"'}>${woher || (z.name !== z.id ? h(z.name) : '')}</span></div>`;
      }
      if (z.art === 'schritt') { const s = sch[z.id]; return `<div class="bz schritt"><div>${s?.voll ?? s?.formel ?? ''}</div>${s?.name && s.name !== s.id ? `<span class="klein t2" translate="no">${h(s.name)}</span>` : ''}</div>`; }
      if (z.art === 'nachweis' && r.nachweise[z.nr]) return `<div class="bz nw">${nachweis(r.nachweise[z.nr])}</div>`;
      if (z.art === 'diagramm') return `<div class="bz dia">${linienbild(z, ein[z.x]?.wert)}</div>`;
      return '';
    })())).join('') + variantenTafel(r) || '<p class="klein t2">Noch leer. Schreib links die erste Zeile.</p>';
  }
  // Diagramm im Rechenblatt: Linie mit Raster, Punkte zeigen beim Darüberfahren ihren Wert
  const klar = (n) => { const [a, ...b] = n.split('_'); return (GRIECH[a] ?? a) + (b.length ? `_${b.join(',')}` : ''); };
  const teilung = (a, b) => { const g = (b - a) / 5 || 1, e = 10 ** Math.floor(Math.log10(Math.abs(g))), w = [1, 2, 5, 10].find((f) => f * e >= g) * e; return Array.from({ length: 7 }, (_, i) => (Math.ceil(a / w - 1e-9) + i) * w).filter((t) => t <= b + 1e-12); };
  function linienbild(z, jetzt) {
    const titel = z.name ? `<span translate="no">${h(z.name)}</span>` : `${sym(z.y)} über ${sym(z.x)}`, pkt = (z.xs ?? []).map((x, i) => [x, z.ys[i]]).filter((p) => p[1] != null && Number.isFinite(p[1]));
    if (pkt.length < 2) return `<h3>${titel}</h3><p class="klein t2">In diesem Bereich gibt es kein Ergebnis.</p>`;
    const B = 460, H = 206, l = 56, o = 12, u = 42, x0 = z.von, x1 = z.bis;
    let y0 = Math.min(0, ...pkt.map((p) => p[1])), y1 = Math.max(0, ...pkt.map((p) => p[1])) * 1.06; if (y1 <= y0) y1 = y0 + 1;
    const X = (x) => l + (x - x0) / (x1 - x0) * (B - l - 12), Y = (y) => H - u - (y - y0) / (y1 - y0) * (H - u - o);
    return `<h3>${titel}</h3><div class="bild"><svg viewBox="0 0 ${B} ${H}" role="img" aria-label="${h(klar(z.y))} über ${h(klar(z.x))}">
      ${teilung(y0, y1).map((y) => `<line class="gitter" x1="${l}" x2="${B - 12}" y1="${Y(y)}" y2="${Y(y)}"/><text x="${l - 7}" y="${Y(y) + 4}" text-anchor="end">${stellen3(y)}</text>`).join('')}
      ${teilung(x0, x1).map((x) => `<text x="${X(x)}" y="${H - 24}" text-anchor="middle">${stellen3(x)}</text>`).join('')}
      <text x="${(l + B - 12) / 2}" y="${H - 2}" text-anchor="middle">${h(klar(z.x))} in ${h(z.einheit_x || '1')}</text><text x="4" y="${o + 2}" text-anchor="start">${h(z.einheit_y)}</text>
      <path class="linie" d="${pkt.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('')}"/>
      ${jetzt != null && jetzt >= x0 && jetzt <= x1 ? (() => { const n = pkt.reduce((a, p) => Math.abs(p[0] - jetzt) < Math.abs(a[0] - jetzt) ? p : a); return `<circle class="jetzt" cx="${X(n[0]).toFixed(1)}" cy="${Y(n[1]).toFixed(1)}" r="5"><title>eingetragen: ${h(klar(z.x))} = ${stellen3(jetzt)} ${h(z.einheit_x)}</title></circle>`; })() : ''}
      ${pkt.map((p) => `<circle class="punkt" cx="${X(p[0]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="7"><title>${h(klar(z.y))} = ${stellen3(p[1])} ${h(z.einheit_y)} bei ${h(klar(z.x))} = ${stellen3(p[0])} ${h(z.einheit_x)}</title></circle>`).join('')}</svg></div>`;
  }
  function variantenTafel(r) {
    const v = r.varianten; if (!v) return '';
    const zelle = (a) => `<td class="r zahl"><span class="va ${a == null ? '' : a <= 1.0005 ? 'g' : 'k'}">${prozent(a)}</span></td>`;
    return `<div class="varianten"><h3>Varianten von ${sym(v.id)}</h3><div class="breit"><table><thead><tr><th></th>${v.werte.map((x) => `<th class="r zahl">${stellen3(x)} ${h(v.einheit)}</th>`).join('')}</tr></thead><tbody>
      ${v.zeilen.map((z) => `<tr><td>${z.name === z.id ? sym(z.id) : `<span translate="no">${h(z.name)}</span>`}</td>${z.werte.map((x) => `<td class="r zahl">${x == null ? '–' : `${stellen3(x)} ${h(z.einheit)}`}</td>`).join('')}</tr>`).join('')}
      ${v.nachweise.map((n) => `<tr><td translate="no">${h(n.name)}</td>${n.auslastung.map(zelle).join('')}</tr>`).join('')}
      ${v.nachweise.length > 1 ? `<tr class="summe"><td>alles passt</td>${v.gesamt.map(zelle).join('')}</tr>` : ''}</tbody></table></div></div>`;
  }
  // Zeilennummern neben dem Editor: rot bei Fehlern, beim Nachweis grün oder rot
  function nummern(r, text) {
    const art = {};
    for (const z of r.reihen ?? []) {
      if (z.art === 'fehler') art[z.zeile] = 'f';
      else if (z.art === 'nachweis' && !art[z.zeile]) { const a = r.nachweise[z.nr]?.auslastung; art[z.zeile] = a == null ? 'w' : a <= 1.0005 ? 'g' : 'f'; }
    }
    const n = Math.max(14, text.split('\n').length + 2);
    return Array.from({ length: n }, (_, i) => art[i + 1] ? `<span class="${art[i + 1]}">${i + 1}</span>` : `${i + 1}`).join('\n');
  }
  // Ein Klick auf eine Zeile des gerechneten Blatts springt im Editor zu ihr
  const zeilenNr = (z, html) => z.zeile && html ? html.replace(/^<(div|p) class="bz ([^"]*)"/, `<$1 class="bz $2" data-zeile="${z.zeile}" title="Zeile ${z.zeile}"`) : html;
  function zurZeile(n) {
    const t = $('#blatttext'); if (!t) return; const z = t.value.split('\n'), a = z.slice(0, n - 1).reduce((s, x) => s + x.length + 1, 0);
    t.focus(); t.setSelectionRange(a, a + (z[n - 1]?.length ?? 0));
  }
  const sym2 = (n) => { const [a, ...b] = n.split('_'), m = `<mi>${h(GRIECH[a] ?? a)}</mi>`; return b.length ? `<msub>${m}<mtext>${h(b.join(','))}</mtext></msub>` : m; };
  function freiesBlatt(r) {
    const v = vorlage(r.vorlage), felder = v.eingaben.filter((e) => !e.aus && r.eingaben.some((x) => x.id === e.id)), zeilen = (r.blatt ?? '').split('\n').length;
    const ziele = [...(r.nachweise.length ? [['auslastung', 'alles passt']] : []), ...r.schritte.filter((s) => !s.versteckt).map((s) => [s.id, `${s.name} =`])];
    return `<section class="glas blatt"><div class="reihe aus"><input class="titel" data-blatt="name" value="${h(r.name)}" aria-label="Name der Berechnung"><span class="reihe nodruck"><button data-tat="kopie">Kopieren</button><button data-tat="blattspeichern" title="Als Textdatei speichern, zum Weitergeben oder für später">Als Datei</button><button data-tat="drucken">PDF</button><button class="weg" data-tat="rechnungweg">Löschen</button></span></div><p class="t2" style="margin:4px 0 0">Schreib Zeile für Zeile wie auf Papier. Das Blatt rechnet sofort mit, Einheiten rechnet es selbst um.</p></section>
    <div class="zweispaltig blattseite"><div class="nodruck"><section class="glas blatt"><div class="editor"><pre class="nummern" aria-hidden="true">${nummern(r, r.blatt ?? '')}</pre><textarea id="blatttext" class="blatteditor" spellcheck="false" autocomplete="off" translate="no" aria-label="Zeilen des Rechenblatts" rows="${Math.max(14, zeilen + 2)}">${h(r.blatt ?? '')}</textarea></div>
      <details class="hilfe"${r.blatt ? '' : ' open'}><summary>So schreibst du</summary><table class="klein"><tbody>
        <tr><td><code translate="no">F = 2500 N</code></td><td>Eingabe mit Einheit</td></tr>
        <tr><td><code translate="no">A = b*t</code></td><td>Formel, die Einheit ergibt sich</td></tr>
        <tr><td><code translate="no">sigma = F/A -> MPa</code></td><td>Ergebnis in gewünschter Einheit</td></tr>
        <tr><td><code translate="no">= F/A -> MPa</code></td><td>nur ausrechnen und zeigen, ohne Namen</td></tr>
        <tr><td><code translate="no">sigma <= Re/S</code></td><td>Nachweis, auch &gt;= für mindestens</td></tr>
        <tr><td><code translate="no">sigma_zul, σ_zul</code></td><td>Namen: Buchstaben und Ziffern, Index nach _, griechisch ausgeschrieben oder direkt</td></tr>
        <tr><td><code translate="no"># Text</code></td><td>Überschrift oder Bemerkung, hinter einer Zeile ihr Name</td></tr>
        <tr><td><code translate="no">Re, Rm, E, nu, S</code></td><td>kommen aus Werkstoff und Soll-Sicherheit, wenn du sie nicht festlegst</td></tr>
        <tr><td><code translate="no">wurzel() sin() min(a; b) wenn(a &gt; b; x; y)</code></td><td>Funktionen, Winkel in ° oder rad</td></tr>
        <tr><td>Einheiten</td><td><span translate="no">µm mm cm dm m · g kg t · ms s min h Hz · N kN MN · Pa bar MPa GPa · Nm Nmm kNm · J kJ W kW · K · ° rad % · l</span><br>kombiniert, zum Beispiel <span translate="no">N/mm², kg/dm³, m/s², 1/min</span></td></tr>
        <tr><td><code translate="no">b = 20; 30; 40 mm</code></td><td>Varianten: das Blatt rechnet jeden Wert durch und zeigt eine Tabelle</td></tr>
        <tr><td><code translate="no">diagramm(sigma; b; 20 mm; 60 mm)</code></td><td>Diagramm: ein Ergebnis über einer Eingabe</td></tr>
        <tr><td><code translate="no">IPE_Wy(200)</code></td><td>Profile IPE 80 bis 600, HEA und HEB 100 bis 500, jeweils <span translate="no">_A _Iy _Iz _Wy _Wz _h _b _tw _tf _m</span> (m in kg/m)</td></tr>
        <tr><td><code translate="no">gewinde_As(12 mm)</code></td><td>Regelgewinde M1,6 bis M64: auch gewinde_P, gewinde_d2, gewinde_d3</td></tr></tbody></table></details>
      <label style="margin-top:14px">Notiz<textarea data-blatt="notiz" rows="2" translate="no">${h(r.notiz)}</textarea></label></section></div>
    <div><section class="glas blatt" id="ergebnis">${ergebnisKasten(r)}</section><section class="glas blatt"><div id="blattaus" class="blattaus">${blattAusgabe(r)}</div></section>${suchKasten(r, felder, ziele)}</div></div>`;
  }
  // Gefundenen Wert ins Blatt schreiben: die Zahl in der Zeile „name = …“ ersetzen
  function insBlatt(r, id, x) {
    const zahlText = String(Number(x.toPrecision(4))).replace('.', ',');
    r.blatt = (r.blatt ?? '').split('\n').map((z) => z.replace(new RegExp(`^(\\s*${id}\\s*=\\s*-?)\\d+(?:[.,]\\d+)?(?:[eE][-+]?\\d+)?`), (_, a) => a + zahlText)).join('\n');
  }
  const rechenweg = (r) => r.schritte.map((s) => `<div class="weg-schritt"><span class="klein t2">${h(s.name)}</span><div>${s.formel}</div>${s.eingesetzt ? `<div class="t2">${s.eingesetzt}</div>` : ''}</div>`).join('');
  function blatt() {
    const r = aktuell(); if (!r) return sammlung();
    if (r.vorlage === 'blatt') return freiesBlatt(r);
    const v = vorlage(r.vorlage), da = Object.fromEntries(r.eingaben.map((e) => [e.id, e])), felder = v.eingaben.filter((e) => da[e.id]);
    const ziele = [...(r.nachweise.length ? [['auslastung', 'alles passt']] : []), ...r.schritte.map((s) => [s.id, `${s.name} =`])];
    return `<section class="glas blatt"><div class="reihe aus"><input class="titel" data-blatt="name" value="${h(r.name)}" aria-label="Name der Berechnung"><span class="reihe nodruck">${v.last && S.teil.anzeige ? '<button data-tat="alslast" title="Legt die Kraft als neue Last am Modell an">Als Last ans Modell</button>' : ''}${r.modell ? '<button data-tat="modell" title="Baut das Teil mit denselben Lasten als 3D-Modell">Am 3D-Modell gegenprüfen</button>' : ''}<button data-tat="kopie">Kopieren</button><button data-tat="alsblatt" title="Alle Formeln und Werte als frei änderbares Rechenblatt öffnen">Als Rechenblatt</button>${v.eigen ? '' : '<button data-tat="abwandeln">Als eigene Formel</button>'}<button data-tat="drucken">PDF</button><button class="weg" data-tat="rechnungweg">Löschen</button></span></div><p class="t2" style="margin:4px 0 0">${h(v.text)}</p></section>
    <div class="zweispaltig"><div><section class="glas blatt">${skizze(v.skizze, r.auswahl, v.bild)}
      ${(v.auswahl ?? []).map((a) => `<label style="margin-bottom:10px">${h(a.name)}<select data-auswahl="${a.id}">${Object.keys(a.optionen).map((o) => `<option ${o === r.auswahl[a.id] ? 'selected' : ''}>${h(o)}</option>`).join('')}</select></label>`).join('')}
      <div class="eingaben">${felder.map((e) => { const x = da[e.id]; return `<label for="e-${e.id}"><span>${h(e.name)} <span class="zeichen">${sym(e.id)}</span></span></label><span class="feld ${x.woher === 'fehlt' ? 'fehlt' : ''}"><input id="e-${e.id}" inputmode="decimal" data-ein="${e.id}" value="${x.wert == null ? '' : h(zahl(x.wert, 6))}" placeholder="fehlt"><span class="einheit">${h(e.einheit)}</span></span><span class="klein t2">${x.woher === 'werkstoff' ? (e.aus === 'soll' ? 'aus Konstruktion' : 'aus Werkstoff') : x.woher === 'eigen' && e.aus ? `<button class="weg klein" data-tat="zurueck" data-wert="${e.id}" title="Wieder den Wert der Konstruktion nehmen">zurücksetzen</button>` : ''}</span>`; }).join('')}</div>
      <label style="margin-top:14px">Notiz<textarea data-blatt="notiz" rows="2" translate="no">${h(r.notiz)}</textarea></label></section>
      <p class="klein quelle">Quelle: ${h(v.quelle || 'eigene Formel, ungeprüft')}</p></div>
    <div><section class="glas blatt" id="mindest" hidden></section><section class="glas blatt" id="ergebnis">${ergebnisKasten(r)}</section>
      ${suchKasten(r, felder, ziele)}
      <section class="glas blatt"><details class="rechenweg" ${S.wegAuf === false ? '' : 'open'}><summary><b>Rechenweg</b></summary><div id="rechenweg">${rechenweg(r)}</div></details></section></div></div>`;
  }

  // Nach einer Eingabe nur das Nötige erneuern, damit der Fokus bleibt
  const sichern = sicher(async (ganz) => {
    const r = aktuell(), { name, werte, auswahl, notiz } = r, a = await api(weg(r), 'PUT', { name, werte, auswahl, notiz, blatt: r.blatt ?? '' });
    S.teil.rechnungen[S.teil.rechnungen.findIndex((x) => x.id === r.id)] = a.rechnung; S.teil.urteil = a.urteil;
    if (ganz || r.id !== S.rechnung) return zeichne();
    $('#ergebnis').innerHTML = ergebnisKasten(a.rechnung); if ($('#rechenweg')) $('#rechenweg').innerHTML = rechenweg(a.rechnung); if ($('#blattaus')) { $('#blattaus').innerHTML = blattAusgabe(a.rechnung); const nr = $('.editor .nummern'); if (nr) nr.innerHTML = nummern(a.rechnung, $('#blatttext')?.value ?? a.rechnung.blatt); }
    for (const e of a.rechnung.eingaben) $(`#e-${e.id}`)?.closest('.feld').classList.toggle('fehlt', e.woher === 'fehlt');
    nachher(); document.dispatchEvent(new Event('urteil'));
  });

  // ---- Mindestmaß: rechnet die App von selbst
  let mindestLauf = 0, bildLauf = 0;
  async function mindestmass() {
    const r = aktuell(); if (!r || !vorlage(r.vorlage).haupt) return;
    const lauf = ++mindestLauf, a = await api(weg(r, '/mindest')).catch((e) => ({ hinweis: e.message })), k = $('#mindest'); if (!k || lauf !== mindestLauf) return; // nur die neueste Antwort zählt
    const m = a.mindest, v = vorlage(r.vorlage), e = m && v.eingaben.find((x) => x.id === m.id), jetzt = m && (m.art === 'auswahl' ? r.auswahl[m.id] === m.option : Math.abs((r.eingaben.find((x) => x.id === m.id)?.wert ?? 0) - (m.genormt ?? m.wert)) < 1e-6);
    k.hidden = !m && !a.hinweis;
    const nimm = m && (m.genormt ?? Math.ceil(m.wert * 100) / 100);
    k.innerHTML = m ? `<div class="reihe aus" style="flex-wrap:nowrap"><div class="gross"><span class="t2 klein">Mindestens nötig: ${h(m.name)}</span><b>${m.art === 'auswahl' ? h(m.option) : `${zahl(m.genormt ?? nimm, 2)} ${h(e.einheit)}`}</b><span class="klein t2">${m.art === 'auswahl' ? 'kleinste Größe, die reicht' : m.genormt ? `rechnerisch ${stellen3(m.wert)} ${h(e.einheit)}, aufgerundet auf ein übliches Maß` : 'rechnerisch'}</span></div>${jetzt ? '<span class="klein t2">ist eingetragen</span>' : `<button data-tat="mindestnehmen" data-wert="${m.art === 'auswahl' ? h(m.option) : nimm}" data-feld="${m.id}" data-art="${m.art}">Übernehmen</button>`}</div>${a.hinweis ? `<p class="hinweis" style="margin:10px 0 0">${h(a.hinweis)}</p>` : ''}` : `<span class="t2 klein">Mindestmaß</span><p style="margin:4px 0 0">${h(a.hinweis)}</p>`;
  }

  // ---- Diagramm: eine Linie über der gesuchten Größe
  async function nachher() {
    mindestmass();
    const r = aktuell(), k = $('#diagramm'); if (!r || !k) return;
    const s = S.such; if (!s || s.id !== r.id) return; const v = vorlage(r.vorlage), ein = v.eingaben.find((e) => e.id === s.groesse); if (!ein) return; const schritt = r.schritte.find((x) => x.id === s.ziel), aus = s.ziel === 'auslastung', lauf = ++bildLauf;
    const d = await api(weg(r, `/verlauf?ueber=${encodeURIComponent(s.groesse)}&ziel=${encodeURIComponent(s.ziel)}`)).catch(() => ({ x: [] }));
    if (lauf !== bildLauf || !$('#diagramm')) return;
    const pkt = d.x.map((x, i) => [x, d.y[i]]).filter((p) => p[1] != null && Number.isFinite(p[1]));
    if (pkt.length < 3) { k.innerHTML = ''; return; }
    const B = 460, H = 196, l = 52, o = 14, u = 40, x0 = pkt[0][0], x1 = pkt.at(-1)[0], jetztY = pkt.reduce((a, p) => Math.abs(p[0] - d.jetzt) < Math.abs(a[0] - d.jetzt) ? p : a)[1];
    let y1 = Math.min(Math.max(...pkt.map((p) => p[1])), Math.max(jetztY * 3, aus ? 2 : 0)) * 1.05, y0 = Math.min(0, ...pkt.map((p) => p[1])); if (y1 <= y0) y1 = y0 + 1;
    const X = (x) => l + (x - x0) / (x1 - x0) * (B - l - 12), Y = (y) => H - u - (y - y0) / (y1 - y0) * (H - u - o), wert = (y) => aus ? prozent(y) : `${stellen3(y)} ${schritt.einheit}`;
    const teiler = (a, b) => { const g = (b - a) / 4, e = 10 ** Math.floor(Math.log10(g)), w = [1, 2, 5, 10].find((f) => f * e >= g) * e; return Array.from({ length: 7 }, (_, i) => (Math.ceil(a / w - 1e-9) + i) * w).filter((t) => t <= b); };
    k.innerHTML = `<h3>${h(aus ? 'Auslastung' : schritt.name)} über ${h(ein.name)}</h3><div class="bild"><svg viewBox="0 0 ${B} ${H}" role="img" aria-label="${h(aus ? 'Auslastung' : schritt.name)} über ${h(ein.name)}"><clipPath id="feld"><rect x="${l}" y="${o}" width="${B - l - 12}" height="${H - u - o}"/></clipPath>
      ${teiler(y0, y1).map((y) => `<line class="gitter" x1="${l}" x2="${B - 12}" y1="${Y(y)}" y2="${Y(y)}"/><text x="${l - 7}" y="${Y(y) + 4}" text-anchor="end">${aus ? `${zahl(y * 100, 0)} %` : stellen3(y)}</text>`).join('')}${teiler(x0, x1).map((x) => `<text x="${X(x)}" y="${H - 23}" text-anchor="middle">${stellen3(x)}</text>`).join('')}<text x="${(l + B - 12) / 2}" y="${H - 2}" text-anchor="middle">${h(ein.name)}${ein.einheit ? ` in ${h(ein.einheit)}` : ''}</text>
      ${aus ? `<line class="grenze" x1="${l}" x2="${B - 12}" y1="${Y(1)}" y2="${Y(1)}"/><text x="${B - 14}" y="${Y(1) - 5}" text-anchor="end">Grenze</text>` : ''}
      <path clip-path="url(#feld)" class="linie" d="${pkt.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('')}"/><circle class="jetzt" cx="${X(d.jetzt)}" cy="${Y(jetztY)}" r="5"/><g class="faden" visibility="hidden"><line y1="${o}" y2="${H - u}"/><circle r="4"/></g></svg><div class="tippfeld" hidden></div></div>`;
    const svg = $('svg', k), faden = $('.faden', k), tf = $('.tippfeld', k);
    svg.onpointermove = (e) => {
      const q = svg.getBoundingClientRect(), x = x0 + ((e.clientX - q.left) / q.width * B - l) / (B - l - 12) * (x1 - x0), n = pkt.reduce((a, p) => Math.abs(p[0] - x) < Math.abs(a[0] - x) ? p : a), yy = Math.max(o, Y(n[1]));
      faden.setAttribute('visibility', 'visible'); $('line', faden).setAttribute('x1', X(n[0])); $('line', faden).setAttribute('x2', X(n[0])); $('circle', faden).setAttribute('cx', X(n[0])); $('circle', faden).setAttribute('cy', yy);
      tf.hidden = false; tf.innerHTML = `<b>${wert(n[1])}</b><br>bei ${stellen3(n[0])} ${h(ein.einheit)}`; tf.style.left = `${Math.min(X(n[0]) / B * 100, 70)}%`; tf.style.top = `${yy / H * 100}%`;
    };
    svg.onpointerleave = () => { faden.setAttribute('visibility', 'hidden'); tf.hidden = true; };
  }

  // ---- Gesamturteil
  function urteilSeite() {
    const u = S.teil.urteil, [k, z, name] = STAND[u.stand], offen = u.punkte.flatMap((p) => p.offen.map((o) => [p, o])), n = u.punkte.filter((p) => p.stand !== 'info').length;
    const satz = { passt: n === 1 ? 'Die eine angelegte Berechnung ist erfüllt und aktuell.' : `Alle ${n} angelegten Berechnungen sind erfüllt und aktuell.`, nicht: 'Mindestens ein Nachweis ist nicht erfüllt.', offen: 'Nichts ist überschritten, aber es fehlt noch etwas für ein klares Ja.', leer: 'Rechne die Statik am Modell oder lege eine Berechnung an.' }[u.stand];
    const gehe = (p) => String(p.ziel).startsWith('teil:') ? `data-tat="oeffnen" data-wert="${p.ziel.slice(5)}"` : `data-tat="${['statik', 'dynamik'].includes(p.ziel) ? 'bereich' : 'rechnung'}" data-wert="${p.ziel}"`;
    return `<section class="glas blatt urteil"><span class="siegel ${k}">${z}</span><div><span class="t2">${h(S.teil.name)}, ${h(S.teil.fall.werkstoff)}</span><h1>${u.stand === 'passt' ? (u.luecken.length ? 'Passt, soweit gerechnet' : 'Die Konstruktion passt') : u.stand === 'nicht' ? 'Die Konstruktion passt so nicht' : name}</h1><p>${satz}${u.massgebend ? ` Am stärksten ausgelastet: <b>${h(u.massgebend.name)}</b> mit ${prozent(u.massgebend.auslastung)}.` : ''}${u.luecken.length ? ' <b>Es ist aber noch nicht alles gerechnet, siehe unten.</b>' : ''}</p></div><button class="haupt nodruck" data-tat="bericht">Bericht erstellen</button></section>
    ${u.punkte.length ? `<section class="glas blatt"><h2>Alle Berechnungen</h2><div class="breit"><table><thead><tr><th>Stand</th><th>Berechnung</th><th>Maßgebend</th><th class="r">Auslastung</th><th></th></tr></thead><tbody>${[...u.punkte].sort((a, b) => (b.auslastung ?? -1) - (a.auslastung ?? -1)).map((p) => `<tr ${gehe(p)}><td><span class="reihe" style="flex-wrap:nowrap">${abzeichen(p.stand)}${STAND[p.stand][2]}</span></td><td><button class="link">${h(p.name)}</button></td><td class="t2">${h(p.worauf)}</td><td class="r zahl">${prozent(p.auslastung)}</td><td style="width:26%">${balken(p.auslastung, p.stand)}</td></tr>`).join('')}</tbody></table></div><p class="klein t2" style="margin:10px 0 0">100 % heißt: Grenze mit deiner Soll-Sicherheit genau erreicht.</p></section>` : ''}
    ${offen.length || u.luecken.length ? `<section class="glas blatt"><h2>Das fehlt noch</h2>${offen.map(([p, o]) => `<button class="stelle" ${gehe(p)}><span class="nr w">!</span><span><b>${h(p.name)}</b>${h(o)}</span></button>`).join('')}${u.luecken.map((l) => `<button class="stelle" data-tat="sammlung"><span class="nr w">!</span><span><b>Noch nicht gerechnet</b>${h(l)}</span></button>`).join('')}</section>` : ''}
    <section class="glas blatt"><h2>Daran denken</h2><ul>${u.tipps.map((t) => `<li>${h(t)}</li>`).join('')}<li>Das Urteil gilt nur für die Lasten und Berechnungen, die du angelegt hast.</li></ul></section>`;
  }

  // ---- Eigene Formel
  function eigeneDialog(v, id) {
    const d = $('#dialog'), zeile = { eingaben: { id: '', name: '', einheit: 'mm', wert: null }, schritte: { id: '', name: '', einheit: 'MPa', formel: '' }, nachweise: { name: '', ist: '', grenze: '', min: false } };
    const f = (l, i, k, x, p = '', b = '') => `<input data-l="${l}" data-i="${i}" data-k="${k}" value="${h(x ?? '')}" placeholder="${p}" aria-label="${p}" ${b}>`, weg = (l, i) => `<button type="button" class="weg" data-raus="${l}" data-i="${i}" aria-label="Zeile entfernen">✕</button>`;
    d.classList.add('gross-dialog');
    d.innerHTML = `<form><h1>${id === 'neu' ? 'Eigene Formel' : 'Formel bearbeiten'}</h1><p class="klein t2" id="formelfehler">Kurzzeichen wie F, sigma oder d_1. Rechnen mit + − * / ^ und wurzel(), min(a; b), max(a; b), wenn(a > b; x; y), sin(), tan(). Einheiten rechnet das Programm selbst um.</p>
      <div class="zwei"><label>Name<input data-k="name" value="${h(v.name)}" required maxlength="80"></label><label>Quelle<input data-k="quelle" value="${h(v.quelle ?? '')}" placeholder="Norm, Buch, Seite" maxlength="200"></label></div><label style="margin-bottom:10px">Beschreibung<input data-k="text" value="${h(v.text ?? '')}" maxlength="2000"></label>
      <div class="zwei"><label>Skizze<select data-k="skizze"><option value="">Keine</option>${Object.entries(SKIZZEN).map(([k, s]) => `<option value="${k}" ${k === v.skizze ? 'selected' : ''}>${s[0]}</option>`).join('')}</select></label><label>oder eigenes Bild${v.bild ? ' (vorhanden)' : ''}<input type="file" accept="image/*" id="formelbild"></label></div>
      <h2>Eingaben</h2>${v.eingaben.map((e, i) => `<div class="fz e">${f('eingaben', i, 'id', e.id, 'Zeichen')}${f('eingaben', i, 'name', e.name, 'Bezeichnung')}${f('eingaben', i, 'einheit', e.einheit, 'Einheit', 'list="einheiten"')}<select data-l="eingaben" data-i="${i}" data-k="aus" aria-label="Woher">${[['', 'fester Startwert'], ['Re', 'Streckgrenze'], ['Rm', 'Zugfestigkeit'], ['E', 'E-Modul'], ['nu', 'Querkontraktion'], ['soll', 'Soll-Sicherheit']].map(([k, n]) => `<option value="${k}" ${k === (e.aus ?? '') ? 'selected' : ''}>${n}</option>`).join('')}</select>${e.aus ? '<span class="klein t2">aus Konstruktion</span>' : f('eingaben', i, 'wert', e.wert == null ? '' : zahl(e.wert, 9), 'Startwert', 'inputmode="decimal"')}${weg('eingaben', i)}</div>`).join('')}<button type="button" class="mini" data-dazu="eingaben">+ Eingabe</button>
      <h2>Formeln, der Reihe nach</h2>${v.schritte.map((s, i) => `<div class="fz s">${f('schritte', i, 'id', s.id, 'Zeichen')}<span>=</span>${f('schritte', i, 'formel', s.formel, 'Formel, z. B. F/A')}${f('schritte', i, 'einheit', s.einheit, 'Einheit', 'list="einheiten"')}${f('schritte', i, 'name', s.name, 'Bezeichnung')}${weg('schritte', i)}</div>`).join('')}<button type="button" class="mini" data-dazu="schritte">+ Formel</button>
      <h2>Nachweise</h2>${v.nachweise.map((n, i) => `<div class="fz n">${f('nachweise', i, 'name', n.name, 'Name')}${f('nachweise', i, 'ist', n.ist, 'Zeichen')}<select data-l="nachweise" data-i="${i}" data-k="min" aria-label="Vergleich"><option value="">höchstens</option><option value="1" ${n.min ? 'selected' : ''}>mindestens</option></select>${f('nachweise', i, 'grenze', n.grenze, 'Grenze')}${weg('nachweise', i)}</div>`).join('')}<button type="button" class="mini" data-dazu="nachweise">+ Nachweis</button>
      <div class="reihe" style="margin-top:18px"><button class="haupt">Speichern</button><button type="button" data-zu>Schließen</button></div><datalist id="einheiten">${S.einheiten.map((e) => `<option value="${h(e)}">`).join('')}</datalist></form>`;
    const neu = () => { const y = d.scrollTop; eigeneDialog(v, id); d.scrollTop = y; };
    d.onchange = (e) => {
      const { l, i, k } = e.target.dataset, w = e.target.value.trim();
      if (e.target.id === 'formelbild') return bildLaden(e.target.files[0]).then((b) => { v.bild = b; }, () => { $('#formelfehler').textContent = 'Das Bild lässt sich nicht lesen.'; });
      if (!k) return;
      if (!l) { v[k] = w; return; }
      v[l][i][k] = k === 'wert' ? (w === '' ? null : lies(w)) : k === 'min' ? !!w : k === 'aus' ? w || null : w;
      if (k === 'aus') { const e2 = v[l][i]; if (w) { e2.wert = null; e2.einheit = { Re: 'MPa', Rm: 'MPa', E: 'MPa' }[w] ?? ''; } neu(); }
    };
    d.onclick = (e) => { const { dazu, raus, i, zu } = e.target.dataset; if (dazu) { v[dazu].push({ ...zeile[dazu] }); neu(); } else if (raus) { v[raus].splice(+i, 1); neu(); } else if (zu !== undefined) d.close(); };
    d.onclose = () => { d.onchange = d.onclick = d.onclose = null; d.classList.remove('gross-dialog'); };
    $('form', d).onsubmit = async (e) => {
      e.preventDefault();
      try {
        if (v.eingaben.some((x) => Number.isNaN(x.wert))) throw Error('Ein Startwert ist keine Zahl.');
        const a = await api(`eigene/${id}`, 'PUT', { name: v.name, text: v.text ?? '', quelle: v.quelle ?? '', skizze: v.skizze ?? '', bild: v.bild ?? '', eingaben: v.eingaben.map(({ id: n, name, einheit, wert, aus }) => ({ id: n, name: name || n, einheit, wert, aus: aus || null })), schritte: v.schritte.map((s) => ({ ...s, name: s.name || s.id })), nachweise: v.nachweise.map((n) => ({ ...n, name: n.name || 'Nachweis' })) });
        d.close(); await neuLaden(); if (id === 'neu') await TATEN.anlegen(a.id); else { await auffrischen(); zeichne(); }
      } catch (x) { const m = $('#formelfehler'); m.textContent = x.message; m.className = 'hinweis k'; d.scrollTop = 0; }
    };
    if (!d.open) d.showModal();
  }
  async function bildLaden(datei) {
    const b = await createImageBitmap(datei), f = Math.min(1, 900 / Math.max(b.width, b.height)), c = document.createElement('canvas');
    c.width = b.width * f; c.height = b.height * f; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(b, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', 0.8);
  }
  // Mitgelieferte Vorlage mit der jetzigen Auswahl in eine eigene, frei änderbare Formel umwandeln
  function abwandeln(r) {
    const v = vorlage(r.vorlage), an = (x) => Object.entries(x.nur ?? {}).every(([k, w]) => w.includes(r.auswahl[k])), werte = Object.fromEntries(r.eingaben.map((e) => [e.id, e.wert]));
    const fest = (v.auswahl ?? []).flatMap((a) => Object.entries(a.optionen[r.auswahl[a.id]]).map(([k, w]) => ({ id: k, name: `${a.name}: ${k}`, einheit: Array.isArray(w) ? w[1] : '', wert: Array.isArray(w) ? w[0] : w })));
    return { name: `${r.name} (eigene)`, text: v.text, quelle: v.quelle, skizze: v.skizze, bild: '', eingaben: [...fest, ...v.eingaben.filter(an).map((e) => ({ id: e.id, name: e.name, einheit: e.einheit, aus: e.aus ?? null, wert: e.aus ? null : werte[e.id] }))],
      schritte: v.schritte.filter(an).map((s) => ({ id: s.id, name: s.name, einheit: s.einheit, formel: s.je ? s.je[1][r.auswahl[s.je[0]]] : s.formel })), nachweise: (v.nachweise ?? []).filter(an).map((n) => ({ name: n.name, ist: n.ist, grenze: n.grenze, min: !!n.min })) };
  }

  // ---- Bedienung
  const auffrischen = async () => { const t = await api(`teile/${S.teil.id}`); S.teil.rechnungen = t.rechnungen; S.teil.urteil = t.urteil; };
  const TATEN = {
    sammlung: () => { S.rechnung = null; S.bereich = 'rechner'; zeichne(); },
    rechnung: (w) => { $('#meldung').textContent = ''; S.rechnung = +w; S.bereich = 'rechner'; zeichne(); $('#werk').scrollTop = 0; },
    anlegen: sicher(async (w) => {
      if (!S.teil) { const { id } = await api('konstruktionen', 'POST', { name: tr('Neue Konstruktion') }); await neuLaden(); await oeffnen(id, 'rechner'); }
      const v = vorlage(w), n = S.teil.rechnungen.filter((r) => r.vorlage === w).length, { id } = await api(`teile/${S.teil.id}/rechnungen`, 'POST', { vorlage: w, daten: { name: tr(v.name).slice(0, 74) + (n ? ` ${n + 1}` : ''), ...(w === 'blatt' ? { blatt: BEISPIEL } : {}) } });
      await auffrischen(); TATEN.rechnung(id);
    }),
    kopie: sicher(async () => { const r = aktuell(), { id } = await api(`teile/${S.teil.id}/rechnungen`, 'POST', { vorlage: r.vorlage, daten: { name: tr(`${r.name.slice(0, 70)} (Kopie)`), werte: r.werte, auswahl: r.auswahl, notiz: r.notiz, blatt: r.blatt ?? '' } }); await auffrischen(); TATEN.rechnung(id); }),
    rechnungweg: sicher(async () => { const r = aktuell(); if (!await frage(`„${r.name}“ löschen?`, 'Die Berechnung mit allen Eingaben geht verloren.')) return; await api(weg(r), 'DELETE'); S.rechnung = null; await auffrischen(); zeichne(); }),
    zurueck: (w) => { delete aktuell().werte[w]; sichern(true); },
    eigene: (w) => { const v = vorlage(w); eigeneDialog(v ? structuredClone(v) : { name: '', eingaben: [{ id: '', name: '', einheit: 'N', wert: null }], schritte: [{ id: '', name: '', einheit: 'MPa', formel: '' }], nachweise: [] }, w); },
    eigeneweg: sicher(async (w) => { if (!await frage(`Formel „${vorlage(w).name}“ löschen?`, 'Die Formel verschwindet aus deiner Sammlung.')) return; await api(`eigene/${w}`, 'DELETE'); await neuLaden(); zeichne(); }),
    abwandeln: () => eigeneDialog(abwandeln(aktuell()), 'neu'),
    blattspeichern: () => {
      const r = aktuell(), a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([r.blatt ?? ''], { type: 'text/plain;charset=utf-8' }));
      a.download = `${r.name.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'Rechenblatt'}.txt`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    },
    blattladen: () => $('#blattdatei').click(),
    startblatt: sicher(async (w) => {
      const [name, blatt] = STARTBLAETTER[SPRACHE][+w];
      if (!S.teil) { const { id } = await api('konstruktionen', 'POST', { name: tr('Neue Konstruktion') }); await neuLaden(); await oeffnen(id, 'rechner'); }
      const { id } = await api(`teile/${S.teil.id}/rechnungen`, 'POST', { vorlage: 'blatt', daten: { name, blatt } }); await auffrischen(); TATEN.rechnung(id);
    }),
    alsblatt: sicher(async () => { const { id } = await api(weg(aktuell(), `/alsblatt?sprache=${SPRACHE}`), 'POST'); await auffrischen(); TATEN.rechnung(id); }),
    drucken: () => { document.querySelectorAll('#werk details').forEach((d) => { d.open = true; }); print(); },
    suchen: sicher(async () => {
      const r = aktuell(), s = S.such, soll = s.ziel === 'auslastung' ? 1 : lies(s.soll); if (!Number.isFinite(soll)) return melde('Trag ein, welchen Wert das Ergebnis haben soll.');
      const a = await api(weg(r, '/loesen'), 'POST', { groesse: s.groesse, ziel: s.ziel, soll }), e = vorlage(r.vorlage).eingaben.find((x) => x.id === s.groesse), nimm = a.genormt ?? Number(a.wert.toPrecision(4));
      $('#fund').innerHTML = `<div class="fund"><span>${h(e.name)} ${a.richtung} <b>${stellen3(a.wert)} ${h(e.einheit)}</b>${a.genormt ? `, üblich ist <b>${zahl(a.genormt, 2)} ${h(e.einheit)}</b> (Auslastung ${prozent(a.auslastung)})` : ''}${a.weitere.length ? `<br><span class="klein t2">Weitere Lösung: ${a.weitere.map(stellen3).join(', ')} ${h(e.einheit)}</span>` : ''}</span><button class="mini" style="white-space:nowrap" data-tat="uebernehmen" data-wert="${nimm}">${zahl(nimm, 4)} übernehmen</button></div>`;
    }),
    alslast: sicher(async () => { // Kraft samt Drehzahl, Zähnezahl oder Stoßdauer übernehmen
      const r = aktuell(), l = vorlage(r.vorlage).last, w = (id) => r.schritte.find((s) => s.id === id)?.wert ?? r.eingaben.find((x) => x.id === id)?.wert, a = S.teil.anzeige, f = S.teil.fall; if (!w(l.kraft)) return melde('Die Berechnung hat noch kein Ergebnis.');
      f.lasten.push({ art: 'kraft', flaechen: [], richtung: 'senkrecht', achse: [0, 0, 1], kraft_N: Math.round(w(l.kraft)), wo: 'flaeche', ort: a.kasten[0].map((x, i) => Math.round((x + a.kasten[1][i]) * 5) / 10), fleck: 10, druck_bar: 0, moment_Nm: 0, verlauf: l.stoss ? 'wechselnd' : l.verlauf ?? 'ruhend', beschl_g: 1 });
      if (l.drehzahl) f.dynamik.drehzahl = Math.round(w(l.drehzahl)); if (l.zaehne) f.dynamik.zaehne = Math.round(w(l.zaehne)); if (l.stoss) { f.dynamik.art = 'stoss'; f.dynamik.stoss_ms = Number(w(l.stoss).toPrecision(3)); }
      await api(`teile/${S.teil.id}/fall`, 'PUT', f); S.aktiv = { liste: 'lasten', i: f.lasten.length - 1 }; S.ansicht = 'modell'; S.bereich = 'statik'; await auffrischen(); zeichne(); melde(`${zahl(Math.round(w(l.kraft)))} N sind angelegt. Klick jetzt an, wo die Kraft wirkt.${l.drehzahl || l.stoss ? ' Drehzahl oder Stoßdauer stehen schon unter Dynamik.' : ''}`, true);
    }),
    mindestnehmen: (w, d) => { const r = aktuell(); if (d.art === 'auswahl') r.auswahl = { ...r.auswahl, [d.feld]: w }; else r.werte[d.feld] = +w; sichern(true); },
    uebernehmen: (w) => { const r = aktuell(); if (r.vorlage === 'blatt') insBlatt(r, S.such.groesse, +w); else r.werte[S.such.groesse] = +w; sichern(true); },
    modell: sicher(async () => { const r = aktuell(); melde('Das Kontrollmodell wird gebaut …', true); const { id } = await api(weg(r, '/modell'), 'POST'); await neuLaden(); await oeffnen(id, 'statik'); melde('Lager und Lasten sind schon gesetzt. Klick auf „Berechnen“ und vergleiche danach unter „Passt es?“.', true); }),
  };
  const w = $('#werk');
  let blattUhr;
  w.addEventListener('input', (e) => {
    if (e.target.id === 'blatttext') {
      const r = aktuell(); r.blatt = e.target.value.slice(0, 20000); e.target.rows = Math.max(14, r.blatt.split('\n').length + 2);
      const nr = $('.editor .nummern'); if (nr && nr.textContent.split('\n').length !== e.target.rows) nr.innerHTML = nummern({}, r.blatt);
      clearTimeout(blattUhr); blattUhr = setTimeout(() => { if (aktuell()?.id === r.id) { aktuell().blatt = r.blatt; sichern(false); } }, 450); return;
    }
    if (e.target.id !== 'suche') return; S.suche = e.target.value; const p = e.target.selectionStart; zeichne(); const s = $('#suche'); s.focus(); s.setSelectionRange(p, p);
  });
  w.addEventListener('change', sicher(async (e) => {
    if (e.target.id !== 'blattdatei') return;
    const f = e.target.files[0]; e.target.value = ''; if (!f) return;
    const text = f.size > 40000 ? null : await f.text();
    if (text == null || text.length > 20000 || /\u0000/.test(text)) return melde('Die Datei ist zu groß oder kein Text.');
    if (!S.teil) { const { id } = await api('konstruktionen', 'POST', { name: tr('Neue Konstruktion') }); await neuLaden(); await oeffnen(id, 'rechner'); }
    const { id } = await api(`teile/${S.teil.id}/rechnungen`, 'POST', { vorlage: 'blatt', daten: { name: f.name.replace(/\.txt$/i, '').slice(0, 80) || 'Rechenblatt', blatt: text.replace(/\r\n?/g, '\n') } });
    await auffrischen(); TATEN.rechnung(id);
  }));
  w.addEventListener('change', (e) => {
    if (e.target.id === 'blatttext' || e.target.id === 'blattdatei') return;
    const { ein, auswahl, blatt: b, such } = e.target.dataset, r = aktuell(); if (!r) return; const v = e.target.value.trim();
    if (ein) {
      const x = v === '' ? null : lies(v); if (x !== null && !Number.isFinite(x)) { melde('Das ist keine Zahl.'); return zeichne(); }
      if (x === null) delete r.werte[ein]; else r.werte[ein] = x; sichern(x === null || !!vorlage(r.vorlage).eingaben.find((y) => y.id === ein).aus);
    } else if (auswahl) { r.auswahl = { ...r.auswahl, [auswahl]: v }; sichern(true); } else if (b) { if (b === 'name' && !v) return zeichne(); r[b] = v.slice(0, b === 'name' ? 80 : 2000); sichern(b === 'name'); } else if (such) { S.such[such] = v; if (such !== 'soll') zeichne(); }
  });
  w.addEventListener('click', (e) => { const z = e.target.closest?.('#blattaus [data-zeile]'); if (z && !e.target.closest('button,a,input')) zurZeile(+z.dataset.zeile); });
  w.addEventListener('toggle', (e) => { if (e.target.matches('.rechenweg')) S.wegAuf = e.target.open; }, true);
  return { liste, blatt, urteilSeite, nachher, TATEN, auffrischen, abzeichen };
}
