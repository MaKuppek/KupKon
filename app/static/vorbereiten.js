// Vom Scan oder von der Zeichnung zum Körper: skalieren, ausrichten, Kontur wählen oder nachzeichnen
const EINHEIT = { mm: 1, cm: 10, m: 1000, zoll: 25.4, fuss: 304.8 }, EINHEIT_NAME = { mm: 'Millimeter', cm: 'Zentimeter', m: 'Meter', zoll: 'Zoll', fuss: 'Fuß' };
const BLATT = { 'A4 quer': [297, 210], 'A4 hoch': [210, 297], 'A3 quer': [420, 297], 'A3 hoch': [297, 420], 'Eigenes Rechteck': null };
const mal = (a, b) => a.map((z) => [0, 1, 2].map((j) => z[0] * b[0][j] + z[1] * b[1][j] + z[2] * b[2][j]));
const auf = (m, v) => m.map((z) => z[0] * v[0] + z[1] * v[1] + z[2] * v[2]);
const laenge = (v) => Math.hypot(...v);
function drehung(von, nach) { // kleinste Drehung, die eine Richtung auf eine andere legt
  const c = von[0] * nach[0] + von[1] * nach[1] + von[2] * nach[2], k = [von[1] * nach[2] - von[2] * nach[1], von[2] * nach[0] - von[0] * nach[2], von[0] * nach[1] - von[1] * nach[0]];
  if (c < -0.99999) { const q = Math.abs(von[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0], p = q.map((x, i) => x - von[i] * (q[0] * von[0] + q[1] * von[1] + q[2] * von[2])), l = laenge(p), u = p.map((x) => x / l); return [0, 1, 2].map((i) => [0, 1, 2].map((j) => 2 * u[i] * u[j] - (i === j))); }
  const s = [[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]], q = mal(s, s); return [0, 1, 2].map((i) => [0, 1, 2].map((j) => (i === j) + s[i][j] + q[i][j] / (1 + c)));
}

export function vorbereiten({ S, $, h, api, zahl, lies, melde, sicher, zeichne, oeffnen, neuLaden, buehne, felder, binaer }) {
  let V = null; // Zustand der laufenden Vorbereitung
  const schritt = (n, titel, inhalt) => `<section class="schritt"><h2><i>${n}</i>${titel}</h2>${inhalt}</section>`;
  const istScan = () => V?.art === 'scan', istBild = () => V?.kopf.art !== 'dxf';

  async function starten() {
    const v = S.teil.vorstufe, alt = v.zuletzt; V = { id: S.teil.id, art: v.art, kopf: v.kopf, modus: null, punkte: [] };
    if (v.art === 'scan') {
      const f = felder(await binaer('scan'), v.kopf);
      Object.assign(V, { f, einheit: v.kopf.einheit, korrektur: 1, drehung: alt?.drehung ?? [[1, 0, 0], [0, 1, 0], [0, 0, 1]], glaetten: alt?.glaetten ?? 0, genau: alt?.genau ?? false });
      if (alt) V.korrektur = alt.faktor / EINHEIT[V.einheit]; scanZeigen();
    } else {
      Object.assign(V, { mm: v.kopf.mm_je_px ?? (v.kopf.art === 'leer' ? 1 : null), zuege: [], offen: null, einheit: v.kopf.einheit ?? 'mm', korrektur: 1, form: alt?.art ?? 'platte', dicke: alt?.dicke ?? 10, achse: alt?.achse ?? 'x', abstand: alt?.abstand ?? 0, blatt: 'A4 quer', rechteck: [100, 100] });
      if (v.kopf.art === 'dxf') { const s = v.kopf.schleifen, gross = s.reduce((a, x, i) => x.tiefe === 0 && x.flaeche > (s[a]?.flaeche ?? -1) ? i : a, -1); V.wahl = new Set(s.map((_, i) => i).filter((i) => { for (let j = i; j != null; j = s[j].in) if (j === gross) return true; return false; })); if (alt) V.korrektur = alt.faktor / EINHEIT[V.einheit]; } else if (alt) V.zuege = ausSchleifen(alt.schleifen);
      einpassen();
    }
  }

  // ---------------------------------------------------------------- Scan
  const faktor = () => EINHEIT[V.einheit] * V.korrektur;
  function scanZeigen() {
    const { ecken, index } = V.f, n = ecken.length, p = new Float32Array(n), d = V.drehung, k = faktor(), min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < n; i += 3) for (let j = 0; j < 3; j++) { const w = p[i + j] = k * (d[j][0] * ecken[i] + d[j][1] * ecken[i + 1] + d[j][2] * ecken[i + 2]); if (w < min[j]) min[j] = w; if (w > max[j]) max[j] = w; }
    const weg = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, min[2]]; for (let i = 0; i < n; i++) p[i] -= weg[i % 3];
    V.kasten = [min.map((x, j) => x - weg[j]), max.map((x, j) => x - weg[j])]; V.p = p; V.punkte = [];
    buehne.teilZeigen({ kasten: V.kasten }, { ecken: p, index, flaeche: new Uint32Array(index.length / 3), kanten: new Float32Array(0) });
  }
  // Mittlere Richtung rund um die angeklickte Stelle: ein einzelnes Dreieck wäre beim Scan Zufall
  function richtungBei(ort) {
    const { index } = V.f, p = V.p, r = buehne.mass * 0.05, n0 = buehne.naechster(ort).normale, s = [0, 0, 0];
    for (let t = 0; t < index.length; t += 3) {
      const [a, b, c] = [0, 1, 2].map((i) => index[t + i] * 3); if (Math.hypot(p[a] - ort[0], p[a + 1] - ort[1], p[a + 2] - ort[2]) > r) continue;
      const u = [0, 1, 2].map((i) => p[b + i] - p[a + i]), v = [0, 1, 2].map((i) => p[c + i] - p[a + i]), n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      if (n[0] * n0[0] + n[1] * n0[1] + n[2] * n0[2] > 0.7 * laenge(n)) for (let i = 0; i < 3; i++) s[i] += n[i];
    }
    const l = laenge(s); return l ? s.map((x) => x / l) : n0;
  }
  const messung = () => V.punkte.length === 2 ? laenge(V.punkte[0].map((x, i) => x - V.punkte[1][i])) : null;
  function klick(ort) {
    if (!istScan()) return;
    if (V.modus === 'messen') { V.punkte = V.punkte.length === 2 ? [ort] : [...V.punkte, ort]; zeigePunkte(); zeichne(); if (V.punkte.length === 2) $('#wirklich')?.focus(); return; }
    if (V.modus === 'unten' || V.modus === 'vorne') {
      let n = richtungBei(ort); if (V.modus === 'vorne') { n = [n[0], n[1], 0]; const l = laenge(n); if (l < 0.3) return melde('Diese Fläche liegt waagerecht. Klick eine senkrechte Seite an.'); n = n.map((x) => x / l); }
      V.drehung = mal(drehung(n, V.modus === 'unten' ? [0, 0, -1] : [0, -1, 0]), V.drehung); V.modus = null; scanZeigen(); zeichne(); return;
    }
  }
  const zeigePunkte = () => buehne.zeichenSetzen([...V.punkte.map((ort) => ({ art: 'punkt', ort, farbe: '#f47230' })), ...(V.punkte.length === 2 ? [{ art: 'hebel', ort: V.punkte[0], bis: V.punkte[1], farbe: '#f47230' }] : [])]);
  function scanLinks() {
    const m = V.kasten[1].map((x, i) => x - V.kasten[0][i]), k = V.kopf, gemessen = messung(), knopf = (modus, text) => `<button class="mini ${V.modus === modus ? 'an' : ''}" data-vor="modus" data-wert="${modus}">${text}</button>`;
    return `<section class="schritt"><h1>Scan vorbereiten</h1><p class="klein t2">${h(S.teil.name)}, ${zahl(k.dreiecke, 0)} Dreiecke${k.raender ? `, ${k.raender} ${k.raender === 1 ? 'Loch' : 'Löcher'}` : ''}${k.stuecke > 1 ? `, ${k.stuecke} getrennte Stücke` : ''}. Löcher schließt das Programm, lose Stücke entfernt es.</p></section>
      ${schritt(1, 'Größe', `<label>Einheit der Datei<select data-vorwahl="einheit">${Object.entries(EINHEIT_NAME).map(([e, n]) => `<option value="${e}" ${e === V.einheit ? 'selected' : ''}>${n}</option>`).join('')}</select></label><p style="margin:10px 0"><b class="zahl">${m.map((x) => zahl(x)).join(' × ')} mm</b></p>
        <p class="klein t2">Stimmt das nicht genau, miss eine Strecke, die du kennst. Handy-Scans liegen oft um einige Prozent daneben.</p><div class="reihe">${knopf('messen', 'Strecke messen')}</div>
        ${V.modus === 'messen' ? `<p class="klein" style="margin-top:8px">${gemessen == null ? `<b>Klick ${V.punkte.length ? 'den zweiten' : 'den ersten'} Punkt im Modell an.</b>` : `Gemessen: <b>${zahl(gemessen, 2)} mm</b>`}</p>${gemessen == null ? '' : '<div class="reihe" style="flex-wrap:nowrap"><input id="wirklich" inputmode="decimal" placeholder="wirkliche Länge in mm" aria-label="Wirkliche Länge in mm"><button class="haupt" data-vor="skalieren">Anpassen</button></div>'}` : ''}`)}
      ${schritt(2, 'Ausrichten', `<p class="klein t2">Freiwillig, macht Kräfte in X, Y und Z aber leichter.</p><div class="reihe">${knopf('unten', 'Fläche unten')}${knopf('vorne', 'Fläche vorn')}${['X', 'Y', 'Z'].map((a) => `<button class="mini" data-vor="drehen" data-wert="${a}" title="Um 90 Grad um ${a} drehen">${a} 90°</button>`).join('')}</div>${['unten', 'vorne'].includes(V.modus) ? `<p class="klein" style="margin-top:8px"><b>Klick die Fläche an, die ${V.modus === 'unten' ? 'unten liegen' : 'nach vorn zeigen'} soll.</b></p>` : ''}`)}
      ${schritt(3, 'Oberfläche', `<label>Glätten<select data-vorwahl="glaetten">${['Nicht', 'Leicht', 'Mittel', 'Stark'].map((n, i) => `<option value="${i}" ${i === V.glaetten ? 'selected' : ''}>${n}</option>`).join('')}</select></label><label class="haken" style="margin-top:10px"><input type="checkbox" data-vorwahl="genau" ${V.genau ? 'checked' : ''}>Netz kommt aus dem CAD und ist maßgenau</label>`)}
      ${schritt(4, 'Übernehmen', `<p class="klein t2">${V.genau ? 'Kanten und Bohrungen bleiben scharf.' : 'Das Ergebnis wird als Grobeinschätzung gekennzeichnet.'}${S.teil.anzeige ? ' Lager und Lasten musst du danach neu setzen.' : ''}</p><div class="reihe"><button class="haupt" data-vor="scanfertig">Körper erzeugen</button>${S.teil.anzeige ? '<button data-vor="zurueck">Abbrechen</button>' : ''}</div>`)}`;
  }

  // ---------------------------------------------------------------- Zeichenbrett: alles in mm, Y nach oben
  const bogenWeg = (a, m, b) => { const d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1])); if (Math.abs(d) < 1e-9) return `L${b[0]} ${b[1]}`; const r = Math.hypot(a[0] - b[0], a[1] - b[1]) * Math.hypot(b[0] - m[0], b[1] - m[1]) * Math.hypot(m[0] - a[0], m[1] - a[1]) / Math.abs(d); const links = (m[0] - a[0]) * (b[1] - a[1]) - (m[1] - a[1]) * (b[0] - a[0]) > 0, sehne = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], lang = Math.hypot(m[0] - sehne[0], m[1] - sehne[1]) > Math.hypot(a[0] - b[0], a[1] - b[1]) / 2; return `A${r} ${r} 0 ${+lang} ${+links} ${b[0]} ${b[1]}`; };
  const zugWeg = (z, zu = true) => z.kreis ? `M${z.x - z.r} ${z.y}a${z.r} ${z.r} 0 1 0 ${2 * z.r} 0a${z.r} ${z.r} 0 1 0 ${-2 * z.r} 0z` : z.p.map((q, i) => i === 0 ? `M${q[0]} ${q[1]}` : q[2] ? bogenWeg(z.p[i - 1], q[2], q) : `L${q[0]} ${q[1]}`).join('') + (zu ? 'z' : '');
  function ausSchleifen(s) { return s.map((x) => x.typ === 'kreis' ? { kreis: true, x: x.x, y: x.y, r: x.r } : { p: [[...x.start], ...x.teile.map((t) => t.t === 'b' ? [...t.p, t.m] : [...t.p])].slice(0, -1) }); }
  const zuSchleifen = () => V.zuege.map((z) => z.kreis ? { typ: 'kreis', x: z.x, y: z.y, r: z.r } : { typ: 'zug', start: z.p[0].slice(0, 2), teile: [...z.p.slice(1).map((q) => q[2] ? { t: 'b', m: q[2], p: q.slice(0, 2) } : { t: 'l', p: q.slice(0, 2) }), { t: 'l', p: z.p[0].slice(0, 2) }] });
  const dxfMass = () => { const q = [...V.wahl].flatMap((i) => V.kopf.schleifen[i].umriss); if (!q.length) return null; const x = q.map((p) => p[0]), y = q.map((p) => p[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
  function einpassen() {
    let k; if (V.kopf.art === 'dxf') { const q = V.kopf.schleifen.flatMap((s) => s.umriss), a = [Infinity, Infinity], b = [-Infinity, -Infinity]; for (const p of q) for (const i of [0, 1]) { a[i] = Math.min(a[i], p[i]); b[i] = Math.max(b[i], p[i]); } k = [a[0], a[1], b[0] - a[0], b[1] - a[1]]; }
    else if (V.kopf.breite) { const m = V.mm ?? 1; k = [0, 0, V.kopf.breite * m, V.kopf.hoehe * m]; } else k = [0, 0, 200, 130];
    const r = Math.max(k[2], k[3]) * 0.06; V.sicht = [k[0] - r, -(k[1] + k[3]) - r, k[2] + 2 * r, k[3] + 2 * r];
  }
  function brett() {
    const [x, y, b, ho] = V.sicht, e = Math.max(b, ho) / 900, dxf = V.kopf.art === 'dxf', m = V.mm ?? 1; // e: ungefähr ein Bildpunkt
    const roh = Math.max(b, ho) / 14, g = 10 ** Math.floor(Math.log10(roh)), raster = [1, 2, 5, 10].find((f) => f * g >= roh) * g, von = Math.ceil(x / raster), bis = Math.floor((x + b) / raster), vonY = Math.ceil(-(y + ho) / raster), bisY = Math.floor(-y / raster);
    const gitter = V.kopf.breite ? '' : Array.from({ length: Math.max(0, bis - von + 1) }, (_, i) => `<line class="${von + i ? 'gitter' : 'null'}" x1="${(von + i) * raster}" x2="${(von + i) * raster}" y1="${-y - ho}" y2="${-y}"/>`).join('') + Array.from({ length: Math.max(0, bisY - vonY + 1) }, (_, i) => `<line class="${vonY + i ? 'gitter' : 'null'}" y1="${(vonY + i) * raster}" y2="${(vonY + i) * raster}" x1="${x}" x2="${x + b}"/>`).join('');
    const griff = (q, i, j, k = '') => `<circle class="punkt-griff ${k}" data-z="${i}" data-p="${j}" cx="${q[0]}" cy="${q[1]}" r="${5.5 * e}"/>`;
    const inhalt = dxf ? `<path class="material" d="${[...V.wahl].map((i) => 'M' + V.kopf.schleifen[i].umriss.map((p) => p.join(' ')).join('L') + 'z').join('')}"/>${V.kopf.schleifen.map((s, i) => `<path class="schleife ${V.wahl.has(i) ? 'an' : ''}" data-schleife="${i}" d="M${s.umriss.map((p) => p.join(' ')).join('L')}z"/>`).join('')}`
      : `<path class="material" d="${V.zuege.map((z) => zugWeg(z)).join('')}"/>${V.zuege.map((z, i) => `<path class="schleife an" d="${zugWeg(z)}"/>${z.kreis ? griff([z.x, z.y], i, 'm') + griff([z.x + z.r, z.y], i, 'r') : z.p.map((q, j) => griff(q, i, j) + (q[2] ? griff(q[2], i, `b${j}`, 'bogen') : '')).join('')}`).join('')}${V.offen ? `<path class="schleife an" d="${V.offen.kreis ? '' : zugWeg(V.offen, false)}"/>${V.offen.p.map((q, j) => `<circle class="punkt-griff ${j ? '' : 'start'}" cx="${q[0]}" cy="${q[1]}" r="${(j ? 4 : 8) * e}"/>`).join('')}` : ''}<path id="vorschau" class="schleife vorschau"/>`;
    const marken = V.modus === 'ecken' || V.modus === 'messen' ? `<path class="messlinie" d="${V.punkte.length > 1 ? `M${V.punkte.map((p) => p.join(' ')).join('L')}` : ''}"/>${V.punkte.map((p, i) => `<circle class="messpunkt" cx="${p[0]}" cy="${p[1]}" r="${6 * e}"/><text transform="translate(${p[0] + 10 * e} ${p[1] + 10 * e}) scale(1 -1)" font-size="${16 * e}">${i + 1}</text>`).join('')}` : '';
    const achse = V.form === 'dreh' ? (() => { const k = kasten(); if (!k) return ''; const f = dxf ? faktor() : 1, ab = V.abstand / f, r = Math.max(k[2] - k[0], k[3] - k[1]) * 0.12; return V.achse === 'x' ? `<line class="drehachse" x1="${k[0] - r}" x2="${k[2] + r}" y1="${k[1] - ab}" y2="${k[1] - ab}"/>` : `<line class="drehachse" y1="${k[1] - r}" y2="${k[3] + r}" x1="${k[0] - ab}" x2="${k[0] - ab}"/>`; })() : '';
    return `<section class="glas brett"><svg id="brett" viewBox="${V.sicht.join(' ')}" class="${V.modus ? `modus-${V.modus}` : ''}"><g transform="scale(1 -1)">${V.kopf.breite ? `<image href="api/teile/${V.id}/bild.jpg?v=${V.bild ?? 0}" width="${V.kopf.breite * m}" height="${V.kopf.hoehe * m}" transform="translate(0 ${V.kopf.hoehe * m}) scale(1 -1)" preserveAspectRatio="none"/>` : gitter}${inhalt}${achse}${marken}</g></svg>
      <div class="brettfuss klein"><span id="brettort" class="zahl"></span><span class="t2">Mausrad: zoomen, rechte Taste: verschieben</span><button class="mini" data-vor="einpassen">Ganz zeigen</button></div></section>`;
  }
  const kasten = () => {
    if (V.kopf.art === 'dxf') return dxfMass(); const q = V.zuege.flatMap((z) => z.kreis ? [[z.x - z.r, z.y - z.r], [z.x + z.r, z.y + z.r]] : z.p.flatMap((p) => p[2] ? [p, p[2]] : [p]));
    return q.length ? [Math.min(...q.map((p) => p[0])), Math.min(...q.map((p) => p[1])), Math.max(...q.map((p) => p[0])), Math.max(...q.map((p) => p[1]))] : null;
  };
  const werkzeug = (modus, text) => `<button class="mini ${V.modus === modus ? 'an' : ''}" data-vor="modus" data-wert="${modus}">${text}</button>`;
  function zeichnungLinks() {
    const k = V.kopf, dxf = k.art === 'dxf', mass = kasten(), f = dxf ? faktor() : 1, fertig = !!mass && (dxf || V.mm), b = mass && (mass[2] - mass[0]) * f, ho = mass && (mass[3] - mass[1]) * f; let n = 1;
    const kopf = `<section class="schritt"><h1>${k.art === 'leer' ? 'Kontur zeichnen' : 'Zeichnung vorbereiten'}</h1><p class="klein t2">${h(S.teil.name)}</p></section>`;
    const koerper = schritt(dxf ? 2 : k.art === 'leer' ? 2 : 4, 'Körper', `<div class="reihe" style="margin-bottom:10px">${[['platte', 'Platte'], ['dreh', 'Drehteil']].map(([w, t]) => `<button class="mini ${V.form === w ? 'an' : ''}" data-vor="form" data-wert="${w}">${t}</button>`).join('')}</div>
      ${V.form === 'platte' ? `<label>Dicke in mm<input inputmode="decimal" data-vorzahl="dicke" value="${zahl(V.dicke, 3)}"></label>` : `<p class="klein t2">Zeichne nur die halbe Kontur, sie wird um die gestrichelte Achse gedreht.</p><label>Drehachse<select data-vorwahl="achse"><option value="x" ${V.achse === 'x' ? 'selected' : ''}>Waagerecht, unter der Kontur</option><option value="y" ${V.achse === 'y' ? 'selected' : ''}>Senkrecht, links der Kontur</option></select></label><label style="margin-top:8px">Abstand zur Achse in mm (halber Bohrungsdurchmesser)<input inputmode="decimal" data-vorzahl="abstand" value="${zahl(V.abstand, 3)}"></label>`}
      ${mass ? `<p class="klein t2" style="margin:10px 0 0">Kontur: ${zahl(b, 2)} × ${zahl(ho, 2)} mm</p>` : ''}${k.art === 'bild' ? '<p class="klein t2" style="margin:6px 0 0">Das Ergebnis wird als Grobeinschätzung gekennzeichnet.</p>' : ''}
      <div class="reihe" style="margin-top:12px"><button class="haupt" data-vor="konturfertig" ${fertig ? '' : 'disabled'}>Körper erzeugen</button>${S.teil.anzeige ? '<button data-vor="zurueck">Abbrechen</button>' : ''}</div>`);
    if (dxf) return `${kopf}${schritt(1, 'Kontur', `<p class="klein t2"><b>Klick die Umrisse an, die zum Teil gehören.</b> Innen liegende werden zu Löchern. ${k.schleifen.length} gefunden${k.offen ? `, ${k.offen} ${k.offen === 1 ? 'offener Linienzug' : 'offene Linienzüge'} übersprungen` : ''}.</p>
      <label>Einheit der Datei<select data-vorwahl="einheit">${Object.entries(EINHEIT_NAME).map(([e, t]) => `<option value="${e}" ${e === V.einheit ? 'selected' : ''}>${t}</option>`).join('')}</select></label>${mass ? `<label style="margin-top:8px">Breite der gewählten Kontur in mm<input inputmode="decimal" data-vorzahl="breite" value="${zahl(b, 3)}"></label>` : ''}`)}${koerper}`;
    const letzter = V.zuege.length - 1, z = V.zuege[V.auswahl ?? letzter], iz = V.auswahl ?? letzter;
    const zeichnen = schritt(k.art === 'leer' ? 1 : 3, 'Kontur', `<div class="reihe">${werkzeug('linie', 'Linien')}${werkzeug('bogen', 'Bogen')}${werkzeug('kreis', 'Kreis')}<button class="mini" data-vor="rueck" ${V.offen || V.zuege.length ? '' : 'disabled'}>Rückgängig</button></div>
      <p class="klein t2" style="margin-top:8px">${{ linie: 'Klick die Ecken der Reihe nach an. Klick auf den ersten Punkt schließt die Kontur. Fast waagerechte und senkrechte Linien rasten ein.', bogen: 'Klick erst einen Punkt auf dem Bogen, dann sein Ende.', kreis: 'Klick die Mitte, dann den Rand.' }[V.modus] ?? 'Wähle ein Werkzeug. Punkte kannst du danach ziehen oder unten genau eintippen. Innen liegende Konturen werden Löcher.'}</p>
      ${V.zuege.length > 1 ? `<label style="margin-bottom:8px">Kontur<select data-vorwahl="auswahl">${V.zuege.map((q, i) => `<option value="${i}" ${i === iz ? 'selected' : ''}>${i + 1}: ${q.kreis ? `Kreis Ø ${zahl(2 * q.r, 2)}` : `${q.p.length} Punkte`}</option>`).join('')}</select></label>` : ''}
      ${z ? `<div class="masse">${z.kreis ? `<span>X</span><span>Y</span><span>Ø</span>${['x', 'y', 'd'].map((a) => `<input inputmode="decimal" data-mass="${iz}.${a}" value="${zahl(a === 'd' ? 2 * z.r : z[a], 2)}" aria-label="${a}">`).join('')}` : `<span></span><span>X in mm</span><span>Y in mm</span>${z.p.map((q, j) => `<span class="t2">${j + 1}</span>${[0, 1].map((a) => `<input inputmode="decimal" data-mass="${iz}.${j}.${a}" value="${zahl(q[a], 2)}" aria-label="Punkt ${j + 1} ${'XY'[a]}">`).join('')}`).join('')}`}</div><button class="mini" data-vor="zugweg" data-wert="${iz}" style="margin-top:8px">Diese Kontur löschen</button>` : ''}`);
    if (k.art === 'leer') return `${kopf}${zeichnen}${koerper}`;
    const strecke = V.punkte.length === 2 ? laenge(V.punkte[0].map((x, i) => x - V.punkte[1][i])) : null;
    return `${kopf}${k.seiten > 1 ? `<label style="margin-bottom:12px">Seite<select data-vorwahl="seite">${Array.from({ length: k.seiten }, (_, i) => `<option value="${i}" ${i === (V.seite ?? 0) ? 'selected' : ''}>${i + 1}</option>`).join('')}</select></label>` : ''}
      ${schritt(1, 'Gerade ziehen', k.entzerrt ? '<p class="klein">Das Bild ist entzerrt, der Maßstab stimmt.</p><button class="mini" data-vor="original">Original wiederherstellen</button>' : `<p class="klein t2">Nur bei schräg fotografierten Zeichnungen. Klick die vier Ecken eines Rechtecks an, dessen Maße du kennst, zum Beispiel das Blatt.</p><div class="reihe">${werkzeug('ecken', 'Ecken anklicken')}</div>
        ${V.modus === 'ecken' ? `<p class="klein" style="margin-top:8px"><b>${V.punkte.length < 4 ? ['Oben links', 'Oben rechts', 'Unten rechts', 'Unten links'][V.punkte.length] + ' anklicken.' : 'Jetzt die Größe wählen.'}</b></p><label>Größe<select data-vorwahl="blatt">${Object.keys(BLATT).map((x) => `<option ${x === V.blatt ? 'selected' : ''}>${x}</option>`).join('')}</select></label>${BLATT[V.blatt] ? '' : `<div class="zwei" style="margin-top:8px"><label>Breite in mm<input inputmode="decimal" data-vorzahl="rb" value="${zahl(V.rechteck[0], 2)}"></label><label>Höhe in mm<input inputmode="decimal" data-vorzahl="rh" value="${zahl(V.rechteck[1], 2)}"></label></div>`}<button class="haupt" style="margin-top:10px" data-vor="entzerren" ${V.punkte.length === 4 ? '' : 'disabled'}>Gerade ziehen</button>` : ''}`)}
      ${schritt(2, 'Maßstab', `<p class="klein t2">${V.mm ? k.seiten && !V.gemessen ? 'Angenommen ist Maßstab 1:1. Prüfe ihn an einem Maß.' : 'Maßstab ist gesetzt.' : '<b>Der Maßstab fehlt noch.</b>'} Miss eine Strecke, deren Länge in der Zeichnung steht.</p><div class="reihe">${werkzeug('messen', 'Strecke messen')}</div>
        ${V.modus === 'messen' ? `<p class="klein" style="margin-top:8px">${strecke == null ? `<b>Klick ${V.punkte.length ? 'das Ende' : 'den Anfang'} der Strecke an.</b>` : V.mm ? `Gemessen: <b>${zahl(strecke, 2)} mm</b>` : 'Strecke gewählt.'}</p>${strecke == null ? '' : '<div class="reihe" style="flex-wrap:nowrap"><input id="wirklich" inputmode="decimal" placeholder="wirkliche Länge in mm" aria-label="Wirkliche Länge in mm"><button class="haupt" data-vor="massstab">Setzen</button></div>'}` : ''}`)}${zeichnen}${koerper}`;
  }

  // ---- Zeichnen mit der Maus
  function ort(e) { const s = $('#brett'), p = new DOMPoint(e.clientX, e.clientY).matrixTransform(s.getScreenCTM().inverse()); return [p.x, -p.y]; }
  const nah = () => Math.max(V.sicht[2], V.sicht[3]) / 900 * 12;
  function einrasten(q) { // waagerecht, senkrecht und auf die Höhe früherer Punkte
    const p = V.offen?.p; if (!p?.length || V.modus !== 'linie') return q; const l = p.at(-1), w = Math.tan(4 * Math.PI / 180), d = [q[0] - l[0], q[1] - l[1]]; q = [...q];
    if (Math.abs(d[1]) < Math.abs(d[0]) * w) q[1] = l[1]; else if (Math.abs(d[0]) < Math.abs(d[1]) * w) q[0] = l[0];
    for (const a of [0, 1]) if (q[a] !== l[a] && Math.abs(q[a] - p[0][a]) < nah() * 0.7) q[a] = p[0][a]; return q;
  }
  function setzen(q) {
    const o = V.offen, rund = (x) => Math.round(x * 100) / 100; q = einrasten(q).map(rund);
    if (V.modus === 'kreis') { if (!o?.kreis) V.offen = { kreis: true, p: [q] }; else { const r = rund(Math.hypot(q[0] - o.p[0][0], q[1] - o.p[0][1])); if (r > 0) V.zuege.push({ kreis: true, x: o.p[0][0], y: o.p[0][1], r }); V.offen = null; V.auswahl = null; } return zeichne(); }
    if (!o || o.kreis) { V.offen = { p: [q] }; return zeichne(); }
    const zu = o.p.length > 1 && Math.hypot(q[0] - o.p[0][0], q[1] - o.p[0][1]) < nah();
    if (V.modus === 'bogen' && !V.mitte) { V.mitte = q; return zeichne(); }
    if (zu) { if (V.mitte) o.p.push([...o.p[0], V.mitte]); V.mitte = null; if (o.p.length < 3) return zeichne(); V.zuege.push(schliessen(o)); V.offen = null; V.auswahl = null; return zeichne(); }
    o.p.push(V.mitte ? [...q, V.mitte] : q); V.mitte = null; zeichne();
  }
  // Schließt der Zug mit einem Bogen, so beginnen, dass das letzte Stück eine Gerade ist
  function schliessen(o) { const p = o.p, l = p.at(-1); if (!l[2]) return { p }; const i = p.findIndex((q, j) => j > 0 && !q[2]); p.pop(); const r = p.map((q) => [...q]); r[0] = [...r[0].slice(0, 2), l[2]]; if (i < 0) { const m = [(r.at(-1)[0] + 1e-4), r.at(-1)[1]]; return { p: [m, ...r] }; } const s = [...r.slice(i), ...r.slice(0, i)]; s[0] = s[0].slice(0, 2); return { p: s }; }
  function vorschau(q) {
    const v = $('#vorschau'), o = V.offen; if (!v) return; q = einrasten(q);
    v.setAttribute('d', !o ? '' : o.kreis ? zugWeg({ kreis: true, x: o.p[0][0], y: o.p[0][1], r: Math.max(1e-6, Math.hypot(q[0] - o.p[0][0], q[1] - o.p[0][1])) }) : `M${o.p.at(-1).slice(0, 2).join(' ')}${V.mitte ? bogenWeg(o.p.at(-1), V.mitte, q) : `L${q.join(' ')}`}`);
    $('#brettort').textContent = V.mm || !istBild() ? `X ${zahl(q[0])}  Y ${zahl(q[1])}${o?.kreis ? `  Ø ${zahl(2 * Math.hypot(q[0] - o.p[0][0], q[1] - o.p[0][1]))}` : o ? `  Länge ${zahl(Math.hypot(q[0] - o.p.at(-1)[0], q[1] - o.p.at(-1)[1]))}` : ''}${istBild() ? ' mm' : ''}` : '';
  }
  const werk = $('#werk');
  werk.addEventListener('pointerdown', (e) => {
    const s = e.target.closest('#brett'); if (!s || !V) return; const start = ort(e), px = [e.clientX, e.clientY], griff = e.target.closest('[data-z]'); e.preventDefault();
    const schieben = e.button === 1 || e.button === 2, sicht = [...V.sicht], k = s.getScreenCTM().a; let bewegt = false;
    const zieh = (ev) => {
      if (Math.hypot(ev.clientX - px[0], ev.clientY - px[1]) > 4) bewegt = true; if (!bewegt) return;
      if (schieben || (!griff && !V.modus)) { V.sicht = [sicht[0] - (ev.clientX - px[0]) / k, sicht[1] - (ev.clientY - px[1]) / k, sicht[2], sicht[3]]; s.setAttribute('viewBox', V.sicht.join(' ')); return; }
      if (griff && !V.offen) { const q = ort(ev).map((x) => Math.round(x * 100) / 100), z = V.zuege[+griff.dataset.z], j = griff.dataset.p; if (j === 'm') [z.x, z.y] = q; else if (j === 'r') z.r = Math.max(0.01, Math.hypot(q[0] - z.x, q[1] - z.y)); else if (j[0] === 'b') z.p[+j.slice(1)][2] = q; else { z.p[+j][0] = q[0]; z.p[+j][1] = q[1]; } V.auswahl = +griff.dataset.z; werk.innerHTML = brett(); }
    };
    const ende = () => {
      removeEventListener('pointermove', zieh); removeEventListener('pointerup', ende);
      if (bewegt || schieben) return bewegt ? zeichne() : undefined; const loop = e.target.closest('[data-schleife]');
      if (loop) { const i = +loop.dataset.schleife; V.wahl.has(i) ? V.wahl.delete(i) : V.wahl.add(i); return zeichne(); }
      if (V.modus === 'ecken' || V.modus === 'messen') { const max = V.modus === 'ecken' ? 4 : 2; V.punkte = V.punkte.length >= max ? [start] : [...V.punkte, start]; zeichne(); if (V.modus === 'messen' && V.punkte.length === 2) $('#wirklich')?.focus(); return; }
      if (['linie', 'bogen', 'kreis'].includes(V.modus)) { if (!V.mm) return melde('Setze zuerst den Maßstab in Schritt 2.'); setzen(start); }
    };
    addEventListener('pointermove', zieh); addEventListener('pointerup', ende);
  });
  werk.addEventListener('pointermove', (e) => { if (e.target.closest('#brett') && V) vorschau(ort(e)); });
  werk.addEventListener('contextmenu', (e) => { if (e.target.closest('#brett')) e.preventDefault(); });
  werk.addEventListener('wheel', (e) => { const s = e.target.closest('#brett'); if (!s || !V) return; e.preventDefault(); const [x, y] = ort(e), f = Math.exp(e.deltaY * 0.0012), [a, b, c, d] = V.sicht; V.sicht = [x - (x - a) * f, -y - (-y - b) * f, c * f, d * f]; clearTimeout(V.uhr); s.setAttribute('viewBox', V.sicht.join(' ')); V.uhr = setTimeout(zeichne, 160); }, { passive: false });
  addEventListener('keydown', (e) => { if (S.bereich !== 'vorbereiten' || !V || e.target.matches('input,select,textarea')) return; if (e.key === 'Escape') { V.offen = null; V.mitte = null; V.modus = null; V.punkte = []; zeichne(); } else if (e.key === 'Backspace') { e.preventDefault(); TATEN.rueck(); } });

  // ---------------------------------------------------------------- Bedienung
  const warte = async (text, f) => { const l = $('#lauf'); l.hidden = false; l.innerHTML = `<div class="reihe"><div class="warten"></div><b>${text}</b></div>`; try { return await f(); } finally { l.hidden = true; } };
  const masstabSetzen = (neu) => { const f = neu / (V.mm ?? 1); V.zuege = V.zuege.map((z) => z.kreis ? { ...z, x: z.x * f, y: z.y * f, r: z.r * f } : { p: z.p.map((q) => [q[0] * f, q[1] * f, ...(q[2] ? [q[2].map((x) => x * f)] : [])]) }); V.offen = null; V.mm = neu; V.punkte = []; einpassen(); };
  const bildNeu = (v) => { const alt = V.zuege.length; V.kopf = v.kopf; V.mm = v.kopf.mm_je_px ?? null; V.zuege = []; V.offen = null; V.modus = null; V.punkte = []; V.gemessen = false; V.bild = (V.bild ?? 0) + 1; einpassen(); if (alt) melde('Die nachgezeichnete Kontur passte nicht mehr zum Bild und wurde geleert.', true); zeichne(); };
  const TATEN = {
    modus: (w) => { V.modus = V.modus === w ? null : w; V.punkte = []; V.mitte = null; if (V.offen && (w === 'kreis' || V.offen.kreis)) V.offen = null; if (istScan()) zeigePunkte(); zeichne(); },
    skalieren: () => { const w = lies($('#wirklich').value), g = messung(); if (!(w > 0)) return melde('Trag die wirkliche Länge in mm ein.'); V.korrektur *= w / g; V.modus = null; scanZeigen(); zeichne(); melde(`Größe um ${zahl((w / g - 1) * 100, 1)} % angepasst.`, true); },
    drehen: (w) => { V.drehung = mal({ X: [[1, 0, 0], [0, 0, -1], [0, 1, 0]], Y: [[0, 0, 1], [0, 1, 0], [-1, 0, 0]], Z: [[0, -1, 0], [1, 0, 0], [0, 0, 1]] }[w], V.drehung); scanZeigen(); zeichne(); },
    scanfertig: sicher(async () => { const id = V.id; await warte('Der Scan wird zum Körper …', () => api(`teile/${id}/scan`, 'POST', { faktor: faktor(), drehung: V.drehung, glaetten: V.glaetten, genau: V.genau })); V = null; await neuLaden(); await oeffnen(id, 'statik'); }),
    konturfertig: sicher(async () => {
      const id = V.id, dxf = V.kopf.art === 'dxf', felder2 = ({ typ, x, y, r, start, teile }) => typ === 'kreis' ? { typ, x, y, r } : { typ, start, teile }, s = dxf ? [...V.wahl].map((i) => felder2(V.kopf.schleifen[i])) : zuSchleifen();
      if (V.offen?.p.length > 1) melde('Eine Kontur ist noch offen und wird nicht mitgenommen.', true);
      await warte('Der Körper wird aufgebaut …', () => api(`teile/${id}/kontur`, 'POST', { schleifen: s, faktor: dxf ? faktor() : 1, art: V.form, dicke: V.dicke, achse: V.achse, abstand: V.abstand })); V = null; await neuLaden(); await oeffnen(id, 'statik');
    }),
    zurueck: () => { const id = V.id; V = null; oeffnen(id, 'statik'); },
    form: (w) => { V.form = w; zeichne(); }, einpassen: () => { einpassen(); zeichne(); },
    rueck: () => { if (V.mitte) V.mitte = null; else if (V.offen) { V.offen.p.pop(); if (!V.offen.p.length) V.offen = null; } else { V.zuege.pop(); V.auswahl = null; } zeichne(); },
    zugweg: (w) => { V.zuege.splice(+w, 1); V.auswahl = null; zeichne(); },
    entzerren: sicher(async () => { const [b, ho] = BLATT[V.blatt] ?? V.rechteck, m = V.mm ?? 1; bildNeu(await warte('Das Bild wird gerade gezogen …', () => api(`teile/${V.id}/entzerren`, 'POST', { punkte: V.punkte.map(([x, y]) => [x / m, V.kopf.hoehe - y / m]), breite: b, hoehe: ho }))); }),
    original: sicher(async () => bildNeu(await warte('Das Original wird geladen …', () => api(`teile/${V.id}/seite`, 'POST', { seite: V.seite ?? 0 })))),
    massstab: () => { const w = lies($('#wirklich').value), g = laenge(V.punkte[0].map((x, i) => x - V.punkte[1][i])); if (!(w > 0) || !(g > 0)) return melde('Trag die wirkliche Länge in mm ein.'); masstabSetzen((V.mm ?? 1) * w / g); V.gemessen = true; V.modus = null; zeichne(); },
  };
  $('#links').addEventListener('click', (e) => { const b = e.target.closest('[data-vor]'); if (b && !b.disabled && V) TATEN[b.dataset.vor](b.dataset.wert); });
  werk.addEventListener('click', (e) => { const b = e.target.closest('[data-vor]'); if (b && V) TATEN[b.dataset.vor](b.dataset.wert); });
  $('#links').addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.id === 'wirklich') TATEN[istScan() ? 'skalieren' : 'massstab'](); });
  $('#links').addEventListener('change', (e) => {
    const { vorwahl, vorzahl, mass } = e.target.dataset; if (!V || !(vorwahl || vorzahl || mass)) return; e.stopImmediatePropagation();
    if (vorwahl) {
      const w = e.target.value; if (vorwahl === 'genau') V.genau = e.target.checked; else if (['glaetten', 'auswahl'].includes(vorwahl)) V[vorwahl] = +w; else if (vorwahl === 'seite') { V.seite = +w; return TATEN.original(); } else V[vorwahl] = w;
      if (vorwahl === 'einheit') { V.korrektur = 1; if (istScan()) scanZeigen(); } return zeichne();
    }
    const z = lies(e.target.value); if (!Number.isFinite(z) || (vorzahl && vorzahl !== 'abstand' && z <= 0) || z < 0 && vorzahl) { melde('Diese Zahl geht hier nicht.'); return zeichne(); }
    if (vorzahl === 'breite') { const k = dxfMass(); V.korrektur *= z / ((k[2] - k[0]) * faktor()); } else if (vorzahl === 'rb') V.rechteck[0] = z; else if (vorzahl === 'rh') V.rechteck[1] = z; else if (vorzahl) V[vorzahl] = z;
    else { const [i, a, b] = mass.split('.'), q = V.zuege[+i]; if (q.kreis) { if (a === 'd') { if (z <= 0) { melde('Der Durchmesser muss größer als 0 sein.'); return zeichne(); } q.r = z / 2; } else q[a] = z; } else q.p[+a][+b] = z; }
    setTimeout(zeichne);
  }, true);

  return { starten, klick, links: () => istScan() ? scanLinks() : V ? zeichnungLinks() : '', flaeche: () => V && !istScan() ? brett() : '', aktiv: () => V, istScan, beenden: () => { V = null; } };
}
