// Dynamik: Schwingformen, Erregung, Stoß und Dauerfestigkeit
import { SKALEN } from './buehne.js';

const VERLAUF = { ruhend: 'ruht', schwellend: 'schwellt (0 bis voll)', wechselnd: 'wechselt (hin und her)' };
const ruhig = matchMedia('(prefers-reduced-motion:reduce)').matches;

export function dynamik({ S, $, h, zahl, stellen3, lies, melde, sicher, zeichne, geaendert, api, verfolgen, buehne, kopfTeil, nr, klasse, sicherheitText, LASTEN, fertig, felder, binaer, sichernStoppen }) {
  let F = null, gebaut = {}; // geladene Zahlenfelder und daraus gebaute Ansichten
  S.dyn = { ansicht: 'formen', form: 0, bewegt: !ruhig };
  const d = () => S.teil?.dynamik, e = () => S.teil.fall.dynamik, hz = (x) => `${stellen3(x)} Hz`;
  const gleich = (a, b) => { const s = (x) => Array.isArray(x) ? x.map(s) : x && typeof x === 'object' ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, s(x[k])])) : x; return JSON.stringify(s({ ...a, verformung_max: 0 })) === JSON.stringify(s({ ...b, verformung_max: 0 })); };
  const veraltet = () => d() && !gleich(d().fall.eingabe, S.teil.fall);
  const zeigt = () => S.bereich === 'dynamik' && !!d() && !!F && S.dyn.ansicht !== 'modell';
  async function laden() { F = null; gebaut = {}; if (!d()) return; F = felder(await binaer('dynamik'), d()); if (!d().antwort && S.dyn.ansicht !== 'modell') S.dyn.ansicht = 'formen'; if (S.dyn.ansicht === 'modell') S.dyn.ansicht = 'formen'; S.dyn.form = Math.min(S.dyn.form, d().hz.length - 1); if (S.dyn.ansicht === 'dauer' && !d().antwort?.dauer) S.dyn.ansicht = 'spitze'; }
  function feld() {
    const a = S.dyn.ansicht, k = a === 'formen' ? `form${S.dyn.form}` : a; if (gebaut[k]) return gebaut[k]; const n = F.ecken.length / 3, leer = new Float32Array(n);
    if (a === 'formen') { const w = F[k], b = new Float32Array(n); for (let i = 0; i < n; i++) b[i] = Math.hypot(w[i * 3], w[i * 3 + 1], w[i * 3 + 2]); return gebaut[k] = { ecken: F.ecken, index: F.index, weg: w, auslastung: b, spannung: leer, zone: leer }; }
    return gebaut[k] = { ecken: F.ecken, index: F.index, weg: F.weg, auslastung: F[`${a}_auslastung`], spannung: F[`${a}_spannung`], zone: F[`${a}_zone`] };
  }
  const kopfVon = () => S.dyn.ansicht === 'formen' ? null : d().antwort[S.dyn.ansicht];

  // ---- Einstellungen links
  const zahlFeld = (k, name, titel = '') => `<label title="${titel}">${name}<input inputmode="decimal" data-dyn="${k}" value="${e()[k] ? zahl(e()[k], 4) : ''}" placeholder="${k === 'wechselfest' ? 'aus Zugfestigkeit' : '0'}"></label>`;
  function links() {
    if (!S.teil?.anzeige) return '<h1>Dynamik</h1><p>Lade zuerst ein Teil. Für eine Schnittkraft oder einen Stoß ohne Modell nimm den Rechner, Gruppe „Zerspanung und Stoß“.</p><button class="haupt" data-tat="bereich" data-wert="teil">Zum Teil</button>';
    const f = S.teil.fall, [k, kopf] = kopfTeil(nr), x = e(), lager = f.lager.length && f.lager.every(fertig), lasten = f.lasten.every(fertig), schwingt = f.lasten.some((l) => l.verlauf !== 'ruhend'), stoss = x.art === 'stoss', freq = { drehzahl: x.drehzahl / 60, zahn: x.drehzahl / 60 * x.zaehne, frei: x.frequenz }[x.betrieb];
    const wert = (l) => ({ kraft: `${zahl(l.kraft_N)} N`, druck: `${zahl(l.druck_bar, 2)} bar`, moment: `${zahl(l.moment_Nm)} Nm`, traegheit: `${zahl(l.beschl_g, 2)} g` })[l.art] ?? '';
    return `${kopf}<section class="schritt"><h2>${nr(3, lager)}Wie wirken die Lasten?</h2>${lager ? '' : '<p class="hinweis">Es fehlt ein Lager. Setze es in der Statik.</p>'}
      ${f.lasten.map((l, i) => `<label style="margin-bottom:8px"><span><b>${LASTEN[l.art][0]}</b> ${wert(l)}</span><select data-verlauf="${i}">${Object.entries(VERLAUF).map(([w, n]) => `<option value="${w}" ${w === l.verlauf ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`).join('') || '<p class="klein t2">Keine Last gesetzt. Eigenfrequenzen gehen auch ohne.</p>'}
      ${f.lasten.length > 1 ? '<p class="klein t2">Alle schwankenden Lasten gelten als gleichzeitig am größten. Das liegt auf der sicheren Seite.</p>' : ''}<button class="mini" data-tat="bereich" data-wert="statik">Lager und Lasten ändern</button></section>
    <section class="schritt"><h2>${nr(4, true)}Erregung</h2><div class="reihe" style="margin-bottom:10px">${[['periodisch', 'Schwingung'], ['stoss', 'Einzelner Stoß']].map(([w, n]) => `<button class="mini ${x.art === w ? 'an' : ''}" data-dynwahl="art" data-wert="${w}">${n}</button>`).join('')}</div>
      <div class="zwei">${zahlFeld('drehzahl', 'Drehzahl in 1/min')}${zahlFeld('zaehne', 'Schneiden oder Zähne')}</div>
      ${stoss ? `${zahlFeld('stoss_ms', 'Stoßdauer in ms')}<p class="klein t2" style="margin-top:8px">Die schwankenden Lasten wirken einmal als kurzer Stoß. Dauer und Kraft schätzt der Rechner unter „Zerspanung und Stoß“.</p>`
        : `<label>Ausgewertet wird bei<select data-dyn="betrieb">${[['langsam', 'langsamem Lastwechsel'], ['drehzahl', 'der Drehzahl'], ['zahn', 'dem Zahneingriff'], ['frei', 'eigener Frequenz']].map(([w, n]) => `<option value="${w}" ${w === x.betrieb ? 'selected' : ''}>${n}</option>`).join('')}</select></label>${x.betrieb === 'frei' ? zahlFeld('frequenz', 'Frequenz in Hz') : ''}${x.betrieb !== 'langsam' && freq ? `<p class="klein t2" style="margin-top:6px">Das sind ${hz(freq)}.</p>` : ''}`}
      <div class="zwei" style="margin-top:10px">${zahlFeld('daempfung', 'Dämpfung in %', 'Geschraubte Stahlteile etwa 1 bis 3 %, massives Einzelteil deutlich unter 1 %')}${zahlFeld('abstand', 'Abstand zur Resonanz in %')}</div></section>
    <section class="schritt"><h2>${nr(5, schwingt && S.teil.gruppe)}Dauerfestigkeit</h2>${stoss ? '<p class="klein t2">Bei einem einzelnen Stoß zählt nur die höchste Spannung.</p>' : `<p class="klein t2">${S.teil.gruppe ? `Werkstoffgruppe: ${h(S.teil.gruppe)}.` : '<b>Für diesen Werkstoff gibt es keine belegten Beiwerte.</b> Die Wechsellast wird nicht bewertet.'}${schwingt ? '' : ' Stell oben ein, welche Last schwellt oder wechselt.'}</p>
      <div class="zwei">${zahlFeld('rz', 'Rauheit Rz in µm', 'Geschliffen etwa 4, gefräst 25, Walzhaut 200')}${zahlFeld('soll', 'Soll-Sicherheit')}</div>${zahlFeld('wechselfest', 'Wechselfestigkeit in MPa (freiwillig)')}`}</section>
    <section class="schritt"><h2>${nr(6, d() && !veraltet())}Ergebnis</h2><div class="reihe" style="margin-bottom:8px">${[['schnell', 'Schnell'], ['normal', 'Normal'], ['fein', 'Fein']].map(([w, n]) => `<button class="mini ${f.feinheit === w ? 'an' : ''}" data-tat="feinheit" data-wert="${w}">${n}</button>`).join('')}</div>
      ${zahlFeld('moden', 'Anzahl Schwingformen')}<p class="klein t2" style="margin-top:8px">Dauert länger als die Statik. Danach kosten andere Drehzahlen nur Sekunden. Die Feinheit gilt auch für die Statik.</p>
      <button class="haupt" style="width:100%" data-tat="dynrechnen" ${k && lager && lasten && !S.laeuft ? '' : 'disabled'}>${d() ? 'Neu berechnen' : 'Berechnen'}</button></section>`;
  }

  // ---- Ergebnis rechts
  const ansichtKnopf = (w, n) => `<button class="mini ${S.dyn.ansicht === w ? 'an' : ''}" data-tat="dynansicht" data-wert="${w}">${n}</button>`;
  const stellenListe = (k, soll) => `${k.stellen.map((s, i) => `<button class="stelle" data-tat="dynstelle" data-wert="${i}"><span class="nr ${klasse(s.auslastung, soll)}">${i + 1}</span><span><b>${h(s.ursache)}</b>${stellen3(s.spannung)} MPa, Sicherheit ${sicherheitText(s.sicherheit)}${s.orte.length > 1 ? `, ähnlich an ${s.orte.length} Stellen` : ''}<br><span class="t2 klein">${h(s.vorschlag)}</span></span></button>`).join('')}${k.spitzen.some((s) => s.ecke) ? '<p class="hinweis"><b>Gilt nicht für die scharfe Innenecke.</b> Gerade bei Wechsellast reißt es dort zuerst. Zeichne den wirklichen Radius ein.</p>' : ''}${k.abweichung_spannung > 0.1 ? '<p class="hinweis">Die Spannung hängt noch vom Netz ab. Rechne feiner.</p>' : ''}`;
  function rechts() {
    const x = d(), a = x.antwort, f = x.fall, ein = f.dynamik, an = S.dyn.ansicht;
    const kopf = `${veraltet() ? '<p class="hinweis">Du hast seitdem etwas geändert. Rechne neu, damit das Ergebnis wieder passt.</p>' : ''}<div class="reihe" style="margin-bottom:12px">${ansichtKnopf('formen', 'Schwingformen')}${a ? ansichtKnopf('spitze', a.art === 'stoss' ? 'Stoß' : 'Spannung') : ''}${a?.dauer ? ansichtKnopf('dauer', 'Dauerfestigkeit') : ''}${ansichtKnopf('modell', 'Modell')}</div>`;
    const resonanz = x.resonanz.length ? `<h2 style="margin-top:14px">Abstand zur Resonanz</h2>${x.resonanz.map((r) => { const c = r.auslastung > 1 ? 'k' : r.unklar ? 'w' : 'g'; return `<div class="zeile" style="align-items:flex-start;padding:6px 4px"><span class="nr ${c}">${c === 'g' ? '✓' : c === 'k' ? '✕' : '!'}</span><span class="klein"><b>${h(r.name)}, ${hz(r.hz)}</b><br>${r.auslastung > 1 ? `Nur ${zahl(r.abstand * 100, 0)} % neben Form ${r.form}. Drehzahl ändern oder das Teil steifer machen.` : r.unklar ? 'Liegt über den gerechneten Formen. Rechne mehr Schwingformen.' : r.abstand > 1 ? `Weit entfernt von Form ${r.form} (${hz(r.eigen)}).` : `${zahl(r.abstand * 100, 0)} % Abstand zu Form ${r.form}.`}</span></div>`; }).join('')}` : '<p class="klein t2" style="margin-top:10px">Trag links eine Drehzahl ein, dann prüft das Programm den Abstand zur Resonanz.</p>';
    if (an === 'formen' || an === 'modell' || !a) return `${kopf}<h2>Eigenfrequenzen</h2><p class="klein t2">Bei diesen Frequenzen schwingt das Teil von selbst stark auf. Klick eine an, um die Bewegung zu sehen.</p>${x.hz.map((w, i) => `<div class="zeile ${an === 'formen' && i === S.dyn.form ? 'an' : ''}"><button data-tat="dynform" data-wert="${i}">Form ${i + 1}</button><b class="zahl" style="padding-right:8px">${hz(w)}</b></div>`).join('')}${resonanz}<details style="margin-top:10px"><summary>Wie sicher ist das?</summary><p style="margin-top:8px">Grobes und feines Netz weichen höchstens ${zahl(x.abweichung_hz * 100, 1)} % ab. Jede Frequenz wird mit einer zweiten, unabhängigen Rechnung kontrolliert.</p><p>Die Lager gelten als völlig starr. In echt geben Schrauben, Tisch und Maschine nach, <b>die wirklichen Frequenzen liegen deshalb tiefer.</b></p></details>`;
    if (an === 'spitze') {
      const k = a.spitze, c = klasse(k.auslastung, f.soll);
      return `${kopf}<div class="gross"><span class="t2 klein">Sicherheit bei der höchsten Spannung</span><b>${sicherheitText(k.sicherheit)}</b><span class="punkt ${c}">${{ g: 'Soll-Sicherheit erreicht', w: 'Unter der Soll-Sicherheit', k: 'Grenze überschritten' }[c]} (Soll ${zahl(f.soll, 2)})</span></div>
      <dl><dt>${a.art === 'stoss' ? 'Stoßfaktor' : 'Überhöhung'}</dt><dd>× ${stellen3(a.faktor)}</dd><dt>Größter Ausschlag</dt><dd>${stellen3(a.weg)} mm</dd><dt>Höchste Spannung</dt><dd>${stellen3(k.spannung)} MPa</dd>${a.art === 'stoss' ? '' : `<dt>Frequenz</dt><dd>${a.hz ? hz(a.hz) : 'langsam'}</dd>`}</dl>
      <p class="klein t2">${a.art === 'stoss' ? 'Der Stoßfaktor vergleicht mit derselben Last, langsam aufgebracht.' : 'Die Überhöhung vergleicht mit langsamem Lastwechsel.'}</p>${a.art !== 'stoss' && a.faktor > 2 ? '<p class="hinweis k"><b>Das Teil schwingt auf.</b> Ändere zuerst Drehzahl, Zähnezahl oder Steifigkeit. Die Angaben zur nötigen Dicke unten gelten hier nicht, denn mit der Dicke verschiebt sich auch die Eigenfrequenz.</p>' : ''}<div id="dynbild"></div><h2 style="margin-top:12px">Schwachstellen</h2>${stellenListe(k, f.soll)}`;
    }
    const k = a.dauer, c = klasse(k.auslastung, ein.soll), lw = k.lastwechsel;
    return `${kopf}<div class="gross"><span class="t2 klein">Sicherheit gegen Ermüdungsbruch</span><b>${sicherheitText(k.sicherheit)}</b><span class="punkt ${c}">${{ g: 'Dauerfest', w: 'Dauerfest, aber unter der Soll-Sicherheit', k: 'Nicht dauerfest' }[c]} (Soll ${zahl(ein.soll, 2)})</span></div>
      ${lw ? `<p class="hinweis k"><b>Hält ohne Reserve nur etwa ${lw >= 1000 ? `${zahl(Number(lw.toPrecision(1)), 0)} Lastwechsel` : 'weniger als 1.000 Lastwechsel'}.</b> Grobe Abschätzung mit üblicher Wöhlerlinie.</p>` : ''}
      <dl><dt>Gleichwertiger Ausschlag</dt><dd>± ${stellen3(k.spannung)} MPa</dd><dt>Dauerfest bis</dt><dd>± ${stellen3(k.grenze)} MPa</dd><dt>Abzug für Rauheit</dt><dd>× ${zahl(k.rauheit, 2)}</dd></dl>
      <h2 style="margin-top:12px">Schwachstellen</h2>${stellenListe(k, ein.soll)}<details><summary>Was steckt darin?</summary><p style="margin-top:8px">${h(k.gruppe)}: Die Wechselfestigkeit folgt ${ein.wechselfest ? 'aus deiner Eingabe' : 'aus der Zugfestigkeit, angelehnt an die FKM-Richtlinie'}. Eine ruhende Zugspannung zählt anteilig mit. Beiwerte aus Sekundärquellen, nicht aus der Richtlinie selbst.</p><p><b>Nicht enthalten:</b> Schweißnähte, Schrauben und Passungsrost. Dort liegt die Dauerfestigkeit viel tiefer. Aluminium und rostfreier Stahl ermüden auch nach einer Million Lastwechseln noch weiter.</p></details>`;
  }

  // ---- Diagramm: Überhöhung über der Frequenz oder Ausschlag über der Zeit
  function diagramm() {
    const k = $('#dynbild'), a = d()?.antwort; if (!k || !a) return; const stoss = a.art === 'stoss', X = stoss ? a.zeit : a.kurve_hz, Y = (stoss ? a.verlauf : a.kurve).map((y) => y / a.langsam), Z = stoss ? a.last.map((y) => y / a.langsam) : null;
    const B = 300, H = 170, l = 34, o = 12, u = 32, r = 8, x1 = X.at(-1), y1 = Math.max(...Y, ...(Z ?? [0])) * 1.08, px = (x) => l + x / x1 * (B - l - r), py = (y) => H - u - y / y1 * (H - u - o), weg = (q) => q.map((y, i) => `${i ? 'L' : 'M'}${px(X[i]).toFixed(1)} ${py(y).toFixed(1)}`).join('');
    const teiler = (m, n) => { const g = m / n, p = 10 ** Math.floor(Math.log10(g)), w = [1, 2, 5, 10].find((f) => f * p >= g) * p; return Array.from({ length: Math.floor(m / w) + 1 }, (_, i) => i * w); }, name = stoss ? 'Zeit in ms' : 'Frequenz in Hz';
    const marken = stoss ? [] : d().resonanz.filter((q) => q.hz < x1 && !q.name.endsWith('doppelte Frequenz')).map((q) => [q.hz, q.name.split(' ')[0]]);
    k.innerHTML = `<h3>${stoss ? 'Ausschlag im Verlauf' : 'Überhöhung je Frequenz'}</h3>${stoss ? '<div class="legende klein"><span><i style="border-color:var(--c1)"></i>Teil</span><span><i style="border-color:var(--rest);border-top-style:dashed"></i>langsam aufgebracht</span></div>' : ''}<div class="bild"><svg viewBox="0 0 ${B} ${H}" role="img" aria-label="${stoss ? 'Ausschlag über der Zeit' : 'Überhöhung über der Frequenz'}">${teiler(y1, 4).map((y) => `<line class="gitter" x1="${l}" x2="${B - r}" y1="${py(y)}" y2="${py(y)}"/><text x="${l - 5}" y="${py(y) + 4}" text-anchor="end">${stellen3(y)}</text>`).join('')}${teiler(x1, 4).map((x) => `<text x="${px(x)}" y="${H - 17}" text-anchor="middle">${stellen3(x)}</text>`).join('')}<text x="${(l + B) / 2}" y="${H - 3}" text-anchor="middle">${name}</text>
      ${marken.map(([x, t], i) => `<line class="grenze" x1="${px(x)}" x2="${px(x)}" y1="${o}" y2="${H - u}"/><text x="${px(x) + 4}" y="${o + 9 + i * 13}">${h(t)}</text>`).join('')}${Z ? `<path class="linie langsam" d="${weg(Z)}"/>` : ''}<path class="linie" d="${weg(Y)}"/>${stoss ? '' : `<circle class="jetzt" cx="${px(Math.min(a.hz, x1))}" cy="${py(a.faktor)}" r="5"/>`}<g class="faden" visibility="hidden"><line y1="${o}" y2="${H - u}"/><circle r="4"/></g></svg><div class="tippfeld" hidden></div></div>`;
    const svg = $('svg', k), faden = $('.faden', k), tf = $('.tippfeld', k);
    svg.onpointermove = (ev) => { const q = svg.getBoundingClientRect(), x = ((ev.clientX - q.left) / q.width * B - l) / (B - l - r) * x1; let i = 0; for (let j = 1; j < X.length; j++) if (Math.abs(X[j] - x) < Math.abs(X[i] - x)) i = j; faden.setAttribute('visibility', 'visible'); for (const [s, w] of [['x1', px(X[i])], ['x2', px(X[i])]]) $('line', faden).setAttribute(s, w); $('circle', faden).setAttribute('cx', px(X[i])); $('circle', faden).setAttribute('cy', py(Y[i])); tf.hidden = false; tf.innerHTML = `<b>× ${stellen3(Y[i])}</b><br>${stellen3(X[i])} ${stoss ? 'ms' : 'Hz'}`; tf.style.left = `${Math.min(px(X[i]) / B * 100, 62)}%`; tf.style.top = `${Math.max(py(Y[i]) / H * 100, 34)}%`; };
    svg.onpointerleave = () => { faden.setAttribute('visibility', 'hidden'); tf.hidden = true; };
  }

  // ---- Farbskala und Bewegung unten
  function skala() {
    const formen = S.dyn.ansicht === 'formen', k = kopfVon(), ende = formen || !S.bisMax ? 1 : Math.max(k.auslastung, 1e-9), s = SKALEN[S.skala], groesste = formen ? 1 : Math.max(d().antwort.weg, 1e-12), auto = 0.06 * buehne.mass / groesste;
    buehne.skala(S.skala, ende); buehne.staerke = auto * S.staerke; buehne.beidseitig = formen || d().antwort.art !== 'stoss'; buehne.schwingen = S.dyn.bewegt ? buehne.schwingen || performance.now() : 0; if (!buehne.schwingen) buehne.verformen(buehne.staerke); else buehne.male();
    $('#skala').innerHTML = `<div class="reihe aus"><b>${formen ? `Form ${S.dyn.form + 1}, ${hz(d().hz[S.dyn.form])}` : S.dyn.ansicht === 'dauer' ? 'Auslastung, Dauerfestigkeit' : 'Auslastung'}</b><span class="reihe">${formen ? '' : `<button class="mini ${S.bisMax ? 'an' : ''}" data-tat="bismax">Kontrast</button>`}<button class="mini ${S.skala === 'blind' ? 'an' : ''}" data-tat="blind">Farbsicht</button></span></div><div class="balken" style="background:linear-gradient(90deg,${s.farben.map((c, i) => `${c} ${i * (formen ? 25 : 23)}%`).join(',')}${formen ? '' : `,${s.drueber} 92%`})"></div>
    <div class="marken">${formen ? '<span>in Ruhe</span><span>größte Bewegung</span>' : `<span>0 %</span><span>${zahl(ende * 50, 0)} %</span><span style="margin-right:2%">${zahl(ende * 100, 0)} %${S.bisMax ? '' : ' = Soll'} | darüber</span>`}</div>
    <div class="reihe" style="flex-wrap:nowrap;margin-top:6px"><span style="white-space:nowrap">Ausschlag</span><input type="range" id="staerke" min="0" max="2" step="0.02" value="${S.staerke}" aria-label="Größe der gezeigten Bewegung"><button class="mini ${S.dyn.bewegt ? 'an' : ''}" data-tat="bewegen">Bewegen</button></div>`;
  }

  const setzen = (k, w) => { e()[k] = w; geaendert(false); setTimeout(zeichne); };
  $('#links').addEventListener('change', (ev) => {
    const { dyn, verlauf } = ev.target.dataset; if (dyn === undefined && verlauf === undefined) return; ev.stopImmediatePropagation();
    if (verlauf !== undefined) { S.teil.fall.lasten[+verlauf].verlauf = ev.target.value; geaendert(false); return setTimeout(zeichne); }
    if (dyn === 'betrieb') return setzen(dyn, ev.target.value); const t = ev.target.value.trim(), leer = t === '', z = leer ? { wechselfest: null, drehzahl: 0, zaehne: 0, frequenz: 0 }[dyn] : lies(t);
    const grenzen = { moden: [1, 20], daempfung: [0.05, 50], abstand: [1, 100], rz: [0.1, 1000], soll: [1, 20], stoss_ms: [0.001, 10000], zaehne: [0, 1000] }[dyn] ?? [0, 1e6];
    if (z === undefined || (z !== null && (!Number.isFinite(z) || z < grenzen[0] || z > grenzen[1]))) { melde(`Möglich sind Werte von ${zahl(grenzen[0], 3)} bis ${zahl(grenzen[1], 0)}.`); return zeichne(); }
    setzen(dyn, z !== null && ['moden', 'zaehne'].includes(dyn) ? Math.round(z) : z);
  }, true);
  $('#links').addEventListener('click', (ev) => { const b = ev.target.closest('[data-dynwahl]'); if (b) setzen(b.dataset.dynwahl, b.dataset.wert); });
  const TATEN = {
    dynrechnen: sicher(async () => { sichernStoppen(); await api(`teile/${S.teil.id}/dynamik`, 'POST', S.teil.fall); await verfolgen(); }),
    dynansicht: (w) => { S.dyn.ansicht = w; S.dyn.bewegt = w === 'formen' && !ruhig; zeichne(); }, dynform: (w) => { S.dyn.form = +w; S.dyn.ansicht = 'formen'; S.dyn.bewegt = !ruhig; zeichne(); },
    dynstelle: (w) => buehne.zeigeStelle(kopfVon().stellen[+w].orte[0]),
  };
  const tipp = (w) => S.dyn.ansicht === 'formen' ? `${zahl(w.auslastung * 100, 0)} % der größten Bewegung` : `<b>${zahl(w.auslastung * 100, 0)} % ausgelastet</b><br>${S.dyn.ansicht === 'dauer' ? 'Gleichwertiger Ausschlag' : 'Höchste Spannung'} ${stellen3(w.spannung)} MPa${w.zone ? '<br>Rechnerische Spitze, Wert unsicher' : ''}`;
  return { veraltet, links, rechts, skala, diagramm, laden, feld, zeigt, tipp, kopfVon, TATEN, leeren: () => { F = null; gebaut = {}; S.dyn = { ansicht: 'formen', form: 0, bewegt: !ruhig }; } };
}
