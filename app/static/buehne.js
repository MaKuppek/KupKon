// 3D-Bühne: Modell, Flächenwahl, Lastpfeile, Ergebnisfarben, Kamera. Gezeichnet wird nur bei Bedarf.
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';
import { GEBIET } from './i18n.js';

export const SKALEN = {
  bunt: { farben: ['#2456d6', '#1fa8c9', '#22b35a', '#f5d332', '#e2312d'], drueber: '#7d0f52' },
  blind: { farben: ['#00224e', '#434e6c', '#7d7c78', '#bcae6c', '#fee838'], drueber: '#d0342c' },
};
const ruhig = matchMedia('(prefers-reduced-motion:reduce)').matches;
export const ACHSEN = { X: ['#e2312d', [1, 0, 0]], Y: ['#1f9d4d', [0, 1, 0]], Z: ['#2f6bff', [0, 0, 1]] };
const V = (a) => new THREE.Vector3(...a);

export class Buehne {
  constructor(canvas, marken, ereignisse) {
    this.canvas = canvas; this.marken = marken; this.ereignisse = ereignisse;
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, stencil: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2));
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.localClippingEnabled = true; r.shadowMap.enabled = true; r.shadowMap.type = THREE.VSMShadowMap;
    this.szene = new THREE.Scene();
    this.szene.environment = new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(), 0.04).texture;
    this.kamera = new THREE.PerspectiveCamera(32, 1, 1, 1e5); this.kamera.up.set(0, 0, 1);
    this.sonne = new THREE.DirectionalLight('#fff', 1.6); this.sonne.castShadow = true;
    Object.assign(this.sonne.shadow, { radius: 9, blurSamples: 18, bias: -0.0005 }); this.sonne.shadow.mapSize.set(1024, 1024);
    this.boden = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.26, color: '#1a1440' }));
    this.boden.receiveShadow = true;
    this.zeichen = new THREE.Group();
    this.ursprung = new THREE.Group();
    this.szene.add(this.sonne, this.sonne.target, this.boden, this.zeichen, this.ursprung);
    this.strahl = new THREE.Raycaster(); this.zeiger(); // vor der Kamerasteuerung anmelden, damit der Pinsel Vorrang hat
    this.steuer = new OrbitControls(this.kamera, canvas);
    this.steuer.enableDamping = !ruhig; this.steuer.dampingFactor = 0.09;
    this.steuer.addEventListener('change', () => this.male());
    this.metall = new THREE.MeshPhysicalMaterial({ vertexColors: true, metalness: 0.82, roughness: 0.27, clearcoat: 0.8, clearcoatRoughness: 0.12 });
    this.matt = new THREE.ShaderMaterial({
      uniforms: { skala: { value: null }, drueber: { value: new THREE.Color() }, ende: { value: 1 } }, side: THREE.DoubleSide, clipping: true,
      vertexShader: `#include <clipping_planes_pars_vertex>
        attribute float wert; attribute float zone; varying float w, z; varying vec3 n;
        void main(){ w = wert; z = zone; n = normalMatrix * normal; vec4 mvPosition = modelViewMatrix * vec4(position, 1.); gl_Position = projectionMatrix * mvPosition;
        #include <clipping_planes_vertex>
        }`,
      fragmentShader: `#include <clipping_planes_pars_fragment>
        uniform sampler2D skala; uniform vec3 drueber; uniform float ende; varying float w, z; varying vec3 n;
        void main(){
          #include <clipping_planes_fragment>
          float a = w / ende; vec3 f = a > 1.0005 ? drueber : texture2D(skala, vec2(clamp(a, 0., 1.), .5)).rgb;
          if (z > .5 && mod(gl_FragCoord.x + gl_FragCoord.y, 12.) < 5.) f = mix(f, vec3(.85), .8);
          vec3 m = normalize(n); float l = .72 + .3 * abs(dot(m, normalize(vec3(.35, .5, .8)))); gl_FragColor = vec4(f * l, 1.); }` });
    this.ebene = new THREE.Plane(); this.schnitt = { an: false, achse: 'x', anteil: 0.6, oben: true };
    this.mattSchnitt = this.matt.clone(); this.mattSchnitt.uniforms = this.matt.uniforms; this.mattSchnitt.clipping = false; // Schnittfläche selbst nicht abschneiden
    // Schraffur wie in der technischen Zeichnung, wo kein Spannungswert vorliegt
    this.schraffur = new THREE.ShaderMaterial({ side: THREE.DoubleSide, stencilWrite: true, stencilFunc: THREE.NotEqualStencilFunc, stencilRef: 0, stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp, stencilZPass: THREE.ReplaceStencilOp,
      vertexShader: 'void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: 'void main(){ float s = mod(gl_FragCoord.x - gl_FragCoord.y, 14.); gl_FragColor = vec4(s < 1.8 ? vec3(.24, .27, .42) : vec3(.80, .83, .92), 1.); }' });
    this.deckel = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), this.schraffur); this.deckel.renderOrder = 2; this.deckel.visible = false; this.deckel.onAfterRender = (r2) => r2.clearStencil();
    this.schablonen = []; this.szene.add(this.deckel);
    new ResizeObserver(() => this.groesse()).observe(canvas.parentElement);
    this.groesse();
    this.skala('bunt', 1);
  }

  groesse() {
    const [b, h] = this.fotoMass ?? [this.canvas.parentElement.clientWidth, this.canvas.parentElement.clientHeight];
    if (!b || !h) return;
    this.renderer.setSize(b, h, false); this.kamera.aspect = b / h;
    const { l = 0, r = 0, u = 0, o = 0 } = this.rand ?? {}; // Platz, den die Paneele verdecken
    this.kamera.setViewOffset(b, h, (r - l) / 2, (u - o) / 2, b, h); this.male();
    if (this.spaeter) { this.spaeter = false; this.einpassen(true); }
  }

  male() {
    if (this.geplant) return;
    this.geplant = requestAnimationFrame((t) => {
      this.geplant = 0;
      if (this.fahrt) this.fahren(t);
      if (this.schwingen) this.verformen(this.staerke * (this.beidseitig ? Math.sin((t - this.schwingen) / 300) : 0.5 - 0.5 * Math.cos((t - this.schwingen) / 500)));
      this.steuer.update(); if (this.schnittNeu) this.schnittRechnen();
      this.renderer.render(this.szene, this.kamera);
      this.markenSetzen(); this.kreuzZeichnen(); this.linealZeichnen();
      if (this.heim) this.heimMelden?.(!this.fahrt && this.kamera.position.distanceTo(this.heim[1]) + this.steuer.target.distanceTo(this.heim[0]) < this.mass * 0.004);
      if (this.fahrt || this.schwingen) this.male();
    });
  }

  // ---- Modell
  leeren() {
    for (const n of ['teil', 'kanten', 'ergebnis', 'schnittNetz']) if (this[n]) { this.szene.remove(this[n]); this[n].geometry.dispose(); this[n] = null; }
    this.zeichenSetzen([]); this.markenBauen([]); this.ursprung.clear(); this.schwingen = 0; this.male();
  }

  teilBauen(f) {
    for (const n of ['teil', 'kanten']) if (this[n]) { this.szene.remove(this[n]); this[n].geometry.dispose(); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(f.ecken, 3)); g.setIndex(new THREE.BufferAttribute(f.index, 1));
    g.computeVertexNormals(); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(f.ecken.length), 3));
    this.flaeche = f.flaeche; this.mitten = null;
    this.eckeFlaeche = new Uint32Array(f.ecken.length / 3);
    f.index.forEach((e, i) => { this.eckeFlaeche[e] = f.flaeche[(i / 3) | 0]; });
    this.teil = new THREE.Mesh(g, this.metall); this.teil.castShadow = this.teil.receiveShadow = true;
    const k = new THREE.BufferGeometry(); k.setAttribute('position', new THREE.BufferAttribute(f.kanten, 3));
    this.kanten = new THREE.LineSegments(k, new THREE.LineBasicMaterial({ color: '#1b2140', transparent: true, opacity: 0.5 }));
    this.szene.add(this.teil, this.kanten);
  }

  // Nach einem Pinselstrich: gleiche Form, andere Flächennummern; Kamera und Ergebnis bleiben
  flaechenTauschen(f) { const sichtbar = this.teil.visible; this.teilBauen(f); this.teil.visible = this.kanten.visible = sichtbar; this.faerben(this.farbe ?? (() => null)); this.schnittSetzen({}); }

  // Dreiecke rund um einen Punkt, die in dieselbe Richtung zeigen
  pinselDreiecke(t) {
    const p = this.teil.geometry.attributes.position.array, i = this.teil.geometry.index.array, n = i.length / 3;
    if (!this.mitten) { this.mitten = new Float32Array(n * 6); for (let j = 0; j < n; j++) { const [a, b, c] = [0, 1, 2].map((k) => i[j * 3 + k] * 3), u = [0, 1, 2].map((k) => p[b + k] - p[a + k]), v = [0, 1, 2].map((k) => p[c + k] - p[a + k]), q = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...q) || 1; for (let k = 0; k < 3; k++) { this.mitten[j * 6 + k] = (p[a + k] + p[b + k] + p[c + k]) / 3; this.mitten[j * 6 + 3 + k] = q[k] / l; } } }
    const m = this.mitten, o = t.point, r2 = this.pinsel.radius ** 2, s = t.faceIndex * 6, aus = [];
    for (let j = 0; j < n; j++) { const k = j * 6, x = m[k] - o.x, y = m[k + 1] - o.y, z = m[k + 2] - o.z; if (x * x + y * y + z * z < r2 && m[k + 3] * m[s + 3] + m[k + 4] * m[s + 4] + m[k + 5] * m[s + 5] > 0.35) aus.push(j); }
    return aus;
  }

  malen(e) {
    const t = this.treffer(e, this.teil); if (!t) return; const c = this.teil.geometry.attributes.color, i = this.teil.geometry.index.array, f = new THREE.Color(this.pinsel.farbe);
    for (const j of this.pinselDreiecke(t)) { if (this.gemalt.has(j)) continue; this.gemalt.add(j); for (let k = 0; k < 3; k++) c.setXYZ(i[j * 3 + k], f.r, f.g, f.b); } c.needsUpdate = true; this.male();
  }

  teilZeigen(kopf, f) {
    this.leeren();
    this.kasten = new THREE.Box3(V(kopf.kasten[0]), V(kopf.kasten[1]));
    this.mitte = this.kasten.getCenter(new THREE.Vector3()); this.mass = this.kasten.getSize(new THREE.Vector3()).length();
    this.teilBauen(f);
    const m = this.mass, s = this.sonne.shadow.camera;
    this.sonne.position.copy(this.mitte).add(V([0.5 * m, -0.7 * m, 1.5 * m])); this.sonne.target.position.copy(this.mitte);
    Object.assign(s, { left: -m, right: m, top: m, bottom: -m, near: m * 0.1, far: m * 4 }); s.updateProjectionMatrix();
    this.boden.scale.setScalar(m * 6); this.boden.position.set(this.mitte.x, this.mitte.y, this.kasten.min.z - 0.015 * m);
    this.kamera.near = m / 200; this.kamera.far = m * 30; this.steuer.maxDistance = m * 12; this.steuer.minDistance = m / 30;
    this.ursprungZeigen(); this.faerben(() => null); this.einpassen(true); this.schnittSetzen({});
  }

  // Achsen im Nullpunkt der CAD-Datei
  ursprungZeigen() {
    this.ursprung.traverse((o) => o.geometry?.dispose()); this.ursprung.clear(); const l = this.mass * 0.16, d = l * 0.012;
    for (const [n, [f, r]] of Object.entries(ACHSEN)) {
      const m = new THREE.MeshBasicMaterial({ color: f, depthTest: false, transparent: true, opacity: 0.85 }), s = new THREE.Mesh(new THREE.CylinderGeometry(d, d, l, 10), m), k = new THREE.Mesh(new THREE.ConeGeometry(d * 3.4, l * 0.13, 16), m), g = new THREE.Group();
      s.position.y = l / 2; k.position.y = l; g.add(s, k); g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), V(r)); g.renderOrder = s.renderOrder = k.renderOrder = 5; g.name = n; this.ursprung.add(g);
    }
  }

  // Achsenkreuz am Bildrand: dreht sich mit, ein Klick schaut aus dieser Richtung
  kreuzZeichnen() {
    const k = this.kreuz; if (!k || k.hasAttribute('hidden')) return;
    const b = this.kamera.matrixWorldInverse, teile = Object.entries(ACHSEN).flatMap(([n, [f, r]]) => [1, -1].map((s) => { const v = V(r).multiplyScalar(s).transformDirection(b); return { n, f, s, x: v.x * 34, y: -v.y * 34, z: v.z }; })).sort((a, c) => a.z - c.z);
    this.kreuzEnden = teile;
    k.innerHTML = teile.map((t) => `<g data-achse="${t.s > 0 ? '+' : '-'}${t.n}" opacity="${(0.72 + 0.28 * t.z).toFixed(2)}"><title>Blick aus Richtung ${t.s > 0 ? '+' : '−'}${t.n}</title>${t.s > 0 ? `<line x2="${t.x.toFixed(1)}" y2="${t.y.toFixed(1)}" stroke="${t.f}" stroke-width="3.5" stroke-linecap="round"/><circle cx="${t.x.toFixed(1)}" cy="${t.y.toFixed(1)}" r="10" fill="${t.f}"/><text x="${t.x.toFixed(1)}" y="${(t.y + 4.2).toFixed(1)}">${t.n}</text>` : `<circle cx="${t.x.toFixed(1)}" cy="${t.y.toFixed(1)}" r="7" fill="${t.f}" fill-opacity=".28" stroke="${t.f}" stroke-width="1.5"/>`}</g>`).join('');
  }

  // Maßskala in mm entlang der drei Achsen, in den Koordinaten der CAD-Datei
  linealZeichnen() {
    const s = this.lineal; if (!s) return;
    if (!this.kasten || !this.skalaAn || !this.canvas.clientWidth) { if (s.firstChild) s.replaceChildren(); return; }
    const { clientWidth: b, clientHeight: h } = this.canvas, { min, max } = this.kasten, k = this.kamera.position, m = this.mitte, ab = this.mass * 0.045;
    const bild = (x, y, z) => { const v = new THREE.Vector3(x, y, z).project(this.kamera); return [(v.x + 1) / 2 * b, (1 - v.y) / 2 * h]; };
    const yv = k.y < m.y ? min.y - ab : max.y + ab, yh = k.y < m.y ? max.y + ab : min.y - ab, xv = k.x > m.x ? max.x + ab : min.x - ab, xh = k.x > m.x ? min.x - ab : max.x + ab;
    const z = k.z >= m.z ? min.z : max.z, links = bild(xh, yv, m.z)[0] < bild(xv, yh, m.z)[0] ? [xh, yv] : [xv, yh]; // Z an der Kante, die im Bild links außen liegt
    const achsen = { x: [(t) => [t, yv, z], (t) => [t, yv + Math.sign(yv - m.y) * ab * 0.6, z]], y: [(t) => [xv, t, z], (t) => [xv + Math.sign(xv - m.x) * ab * 0.6, t, z]],
      z: [(t) => [...links, t], (t) => [links[0] + Math.sign(links[0] - m.x) * ab * 0.42, links[1] + Math.sign(links[1] - m.y) * ab * 0.42, t]] };
    let aus = '';
    for (const [n, [linie, aussen]] of Object.entries(achsen)) {
      const a = min[n], e = max[n], p = bild(...linie(a)), q = bild(...linie(e)), lang = Math.hypot(q[0] - p[0], q[1] - p[1]); if (lang < 16) continue; // Blick entlang dieser Achse
      const roh = (e - a) / Math.max(1.2, lang / 52), g = 10 ** Math.floor(Math.log10(roh)), schritt = [1, 2, 5, 10].find((f) => f * g >= roh) * g, fein = schritt / 5, f = ACHSEN[n.toUpperCase()][0], komma = Math.max(0, -Math.floor(Math.log10(schritt) + 1e-9));
      aus += `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" stroke="${f}" stroke-width="2"/>`;
      for (let i = Math.ceil(a / fein - 1e-6); i * fein <= e + 1e-6 * fein; i++) {
        const t = i * fein, gross = i % 5 === 0, u = bild(...linie(t)), v = bild(...aussen(t)), l = gross ? 1 : 0.5, dx = v[0] - u[0], dy = v[1] - u[1], w = Math.hypot(dx, dy) || 1;
        aus += `<line x1="${u[0]}" y1="${u[1]}" x2="${u[0] + dx * l}" y2="${u[1] + dy * l}" stroke="${f}" stroke-width="${gross ? 1.6 : 1}"/>`;
        if (gross) aus += `<text x="${v[0] + dx / w * 13}" y="${v[1] + dy / w * 11 + 4}">${(Object.is(t, -0) || Math.abs(t) < 1e-9 ? 0 : t).toLocaleString(GEBIET, { maximumFractionDigits: komma })}</text>`;
      }
      const ende = bild(...linie(e)), rx = (q[0] - p[0]) / lang, ry = (q[1] - p[1]) / lang; aus += `<text class="achse" x="${ende[0] + rx * 26}" y="${ende[1] + ry * 18 + 4}" style="fill:${f}">${n.toUpperCase()} mm</text>`;
      if (this.schnitt.an && this.schnitt.achse === n) { const c = bild(...linie(this.schnittLage())), d = bild(...aussen(this.schnittLage())); aus += `<line x1="${2 * c[0] - d[0]}" y1="${2 * c[1] - d[1]}" x2="${d[0]}" y2="${d[1]}" stroke="var(--t)" stroke-width="4" stroke-linecap="round"/>`; }
      const o = this.zeigerOrt; if (o && o[n] >= a - 1e-6 && o[n] <= e + 1e-6) { const c = bild(...linie(o[n])); aus += `<circle cx="${c[0]}" cy="${c[1]}" r="5" fill="${f}" stroke="#fff" stroke-width="2"/>`; }
    }
    s.innerHTML = aus;
  }

  // Nächster Punkt der Oberfläche zu einer eingetippten Koordinate
  naechster(ort) {
    const p = this.teil.geometry.attributes.position, i = this.teil.geometry.index.array, z = V(ort), d = new THREE.Triangle(), c = new THREE.Vector3(), aus = { weit: Infinity };
    for (let j = 0; j < i.length; j += 3) {
      d.a.fromBufferAttribute(p, i[j]); d.b.fromBufferAttribute(p, i[j + 1]); d.c.fromBufferAttribute(p, i[j + 2]); d.closestPointToPoint(z, c);
      const w = c.distanceTo(z); if (w < aus.weit - 1e-9) { aus.weit = w; aus.ort = c.toArray(); aus.normale = d.getNormal(new THREE.Vector3()).toArray(); }
    }
    return aus;
  }

  // Standbild für Bericht und Historie: eigene Größe, heller Grund, nummerierte Stellen. Danach alles wie vorher.
  foto({ feld = null, faktor = 0, marken = [], blick = null, breite = 1400, hoehe = 940 }) {
    const alt = { rand: this.rand, skala: this.skalaAn, ort: this.kamera.position.clone(), ziel: this.steuer.target.clone(), dichte: this.renderer.getPixelRatio(), heim: this.heim, schwingen: this.schwingen, schnitt: this.schnitt.an, fahrt: this.fahrt };
    this.fotoMass = [breite, hoehe]; this.rand = {}; this.skalaAn = false; this.schwingen = 0; this.fahrt = null; this.renderer.setPixelRatio(1);
    if (alt.schnitt) this.schnittSetzen({ an: false }); if (feld) this.ergebnisZeigen(feld); this.modus(!!feld); if (feld) this.verformen(faktor);
    this.groesse(); this.einpassen(true, blick && V(blick).normalize()); this.steuer.update(); this.ursprung.visible = false; this.szene.updateMatrixWorld(); this.kamera.updateMatrixWorld();
    this.renderer.render(this.szene, this.kamera);
    const c = document.createElement('canvas'); c.width = breite; c.height = hoehe; const g = c.getContext('2d'), v = g.createLinearGradient(0, 0, 0, hoehe); v.addColorStop(0, '#f4f2fd'); v.addColorStop(1, '#dfe8fb'); g.fillStyle = v; g.fillRect(0, 0, breite, hoehe); g.drawImage(this.canvas, 0, 0, breite, hoehe);
    const netz = feld ? this.ergebnis : this.teil; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 22px system-ui,sans-serif';
    for (const m of marken) {
      const o = V(m.ort).addScaledVector(V(m.weg ?? [0, 0, 0]), faktor), r = o.clone().sub(this.kamera.position), weit = r.length(), p = o.clone().project(this.kamera), x = (p.x + 1) / 2 * breite, y = (1 - p.y) / 2 * hoehe;
      this.strahl.set(this.kamera.position, r.normalize()); this.strahl.far = weit - this.mass * 0.01; if (this.strahl.intersectObject(netz).length) continue; // verdeckt
      g.beginPath(); g.arc(x, y, 19, 0, 7); g.fillStyle = m.farbe; g.fill(); g.lineWidth = 3; g.strokeStyle = '#fff'; g.stroke(); g.fillStyle = '#fff'; g.fillText(m.text, x, y + 1);
    }
    this.strahl.far = Infinity; const aus = c.toDataURL('image/jpeg', 0.88);
    this.fotoMass = null; this.rand = alt.rand; this.skalaAn = alt.skala; this.renderer.setPixelRatio(alt.dichte); this.ursprung.visible = true; this.groesse(); this.kamera.position.copy(alt.ort); this.steuer.target.copy(alt.ziel); this.heim = alt.heim; this.schwingen = alt.schwingen; this.fahrt = alt.fahrt; if (alt.schnitt) this.schnittSetzen({ an: true }); this.steuer.update();
    return aus;
  }

  blickAus(achse) {
    if (!this.mitte) return;
    const r = V(ACHSEN[achse[1]][1]).multiplyScalar(achse[0] === '-' ? -1 : 1); if (achse[1] === 'Z') r.y = -1e-3; // bei Draufsicht zeigt X nach rechts, Y nach oben
    this.einpassen(false, r.normalize());
  }

  // Flächen einfärben: farbe(nr) liefert eine Farbe oder null für blankes Metall
  faerben(farbe) {
    if (!this.teil) return;
    this.farbe = farbe;
    const c = this.teil.geometry.attributes.color, merk = new Map(), blank = new THREE.Color('#c3c8d8');
    const hole = (nr) => {
      if (!merk.has(nr)) {
        const w = farbe(nr); const f = w ? new THREE.Color(w) : blank.clone();
        merk.set(nr, nr === this.ueber ? f.lerp(new THREE.Color('#ffffff'), 0.45) : f);
      }
      return merk.get(nr);
    };
    for (let i = 0; i < c.count; i++) { const f = hole(this.eckeFlaeche[i]); c.setXYZ(i, f.r, f.g, f.b); }
    c.needsUpdate = true; this.male();
  }

  // ---- Ergebnis
  ergebnisZeigen(f) {
    if (this.ergebnis) { this.szene.remove(this.ergebnis); this.ergebnis.geometry.dispose(); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(f.ecken.slice(), 3)); g.setIndex(new THREE.BufferAttribute(f.index, 1));
    g.setAttribute('wert', new THREE.BufferAttribute(f.auslastung, 1)); g.setAttribute('zone', new THREE.BufferAttribute(f.zone, 1));
    g.computeVertexNormals();
    this.feld = f; this.ergebnis = new THREE.Mesh(g, this.matt); this.ergebnis.castShadow = true;
    this.szene.add(this.ergebnis); this.schnittSetzen({});
  }

  modus(ergebnis) {
    if (this.teil) this.teil.visible = !ergebnis;
    if (this.kanten) this.kanten.visible = !ergebnis;
    if (this.ergebnis) this.ergebnis.visible = ergebnis;
    if (!ergebnis) this.schwingen = 0;
    this.schnittSetzen({});
    this.male();
  }

  verformen(faktor) {
    const f = this.feld; if (!this.ergebnis || !f) return;
    const p = this.ergebnis.geometry.attributes.position;
    for (let i = 0; i < p.array.length; i++) p.array[i] = f.ecken[i] + faktor * f.weg[i];
    p.needsUpdate = true; this.faktor = faktor; this.ergebnis.geometry.boundingSphere = null; this.schnittNeu = true; this.male();
  }

  // ---- Schnittansicht
  schnittLage() { const { achse, anteil } = this.schnitt, a = this.kasten.min[achse], e = this.kasten.max[achse]; return a + (e - a) * anteil; }

  schnittSetzen(neu) {
    Object.assign(this.schnitt, neu); if (!this.kasten) return;
    const { an, achse, oben } = this.schnitt, i = 'xyz'.indexOf(achse), n = [0, 0, 0]; n[i] = oben ? -1 : 1; // weggeschnitten wird oben (größere Werte) oder unten
    this.ebene.set(V(n), this.schnittLage() * (oben ? 1 : -1));
    const e = an ? [this.ebene] : null, netz = this.ergebnis?.visible ? this.ergebnis : this.teil;
    for (const m of [this.metall, this.matt, this.kanten?.material].filter(Boolean)) { if (!!m.clippingPlanes !== an) m.needsUpdate = true; m.clippingPlanes = e; m.clipShadows = an; }
    if (this.schablone !== (an ? netz : null)) { // Vorder- und Rückseiten zählen: übrig bleibt die Fläche, an der das Teil offen ist
      this.schablonen.forEach((s) => this.szene.remove(s)); this.schablonen = []; this.schablone = an ? netz : null;
      if (an && netz) for (const [seite, op] of [[THREE.BackSide, THREE.IncrementWrapStencilOp], [THREE.FrontSide, THREE.DecrementWrapStencilOp]]) {
        const s = new THREE.Mesh(netz.geometry, new THREE.MeshBasicMaterial({ side: seite, depthWrite: false, depthTest: false, colorWrite: false, clippingPlanes: e, stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc, stencilFail: op, stencilZFail: op, stencilZPass: op }));
        s.renderOrder = 1; s.frustumCulled = false; this.schablonen.push(s); this.szene.add(s);
      }
    }
    if (netz) netz.renderOrder = an ? 3 : 0;
    this.deckel.scale.setScalar(this.mass * 3); this.deckel.position.copy(this.mitte); this.deckel.position.setComponent(i, this.schnittLage());
    this.deckel.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), V(n));
    this.schnittNeu = true; this.male();
  }

  // Farbige Schnittfläche: jedes Tetraeder mit der Ebene schneiden und die Werte dazwischen mitteln
  schnittRechnen() {
    this.schnittNeu = false;
    if (this.schnittNetz) { this.szene.remove(this.schnittNetz); this.schnittNetz.geometry.dispose(); this.schnittNetz = null; }
    const f = this.feld, innen = this.schnitt.an && this.ergebnis?.visible && f?.tet; this.deckel.visible = this.schnitt.an && !innen;
    if (!innen) return;
    const ax = 'xyz'.indexOf(this.schnitt.achse), c = this.schnittLage() + this.mass * 1e-7, k = this.faktor ?? 0, { knoten, kweg, tet } = f, m = knoten.length / 3, d = new Float32Array(m);
    for (let i = 0; i < m; i++) d[i] = knoten[i * 3 + ax] + k * kweg[i * 3 + ax] - c;
    const von = [], nach = [], an = [], KANTEN = [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]];
    for (let t = 0; t < tet.length; t += 4) {
      const p = [tet[t], tet[t + 1], tet[t + 2], tet[t + 3]], z = (d[p[0]] > 0) + (d[p[1]] > 0) + (d[p[2]] > 0) + (d[p[3]] > 0); if (z === 0 || z === 4) continue;
      let s = KANTEN.filter(([a, b]) => d[p[a]] > 0 !== d[p[b]] > 0);
      if (s.length === 4) { const r = [s[0]]; let rest = s.slice(1); while (rest.length) { const l = r.at(-1), j = rest.findIndex((x) => x.some((y) => l.includes(y))); r.push(...rest.splice(j < 0 ? 0 : j, 1)); } s = r; } // Viereck der Reihe nach umlaufen
      for (const ecke of s.length === 3 ? [0, 1, 2] : [0, 1, 2, 0, 2, 3]) { const [a, b] = s[ecke]; von.push(p[a]); nach.push(p[b]); an.push(d[p[a]] / (d[p[a]] - d[p[b]])); }
    }
    const n = von.length, misch = (feld, breit = 1) => { const x = new Float32Array(n * breit); for (let i = 0; i < n; i++) for (let j = 0; j < breit; j++) x[i * breit + j] = feld[von[i] * breit + j] * (1 - an[i]) + feld[nach[i] * breit + j] * an[i]; return x; };
    const weg = misch(kweg, 3), ort = misch(knoten, 3); for (let i = 0; i < ort.length; i++) ort[i] += k * weg[i];
    const g = new THREE.BufferGeometry(), normale = new Float32Array(n * 3); for (let i = 0; i < n; i++) normale[i * 3 + ax] = this.schnitt.oben ? 1 : -1;
    this.schnittFeld = { weg, auslastung: misch(f.kauslastung), spannung: misch(f.kspannung), zone: misch(f.kzone) };
    for (const [name, feld, b] of [['position', ort, 3], ['normal', normale, 3], ['wert', this.schnittFeld.auslastung, 1], ['zone', this.schnittFeld.zone, 1]]) g.setAttribute(name, new THREE.BufferAttribute(feld, b));
    this.schnittNetz = new THREE.Mesh(g, this.mattSchnitt); this.schnittNetz.renderOrder = 3; this.schnittNetz.frustumCulled = false; this.szene.add(this.schnittNetz);
  }

  skala(name, ende) {
    const s = SKALEN[name], n = 256, d = new Uint8Array(n * 4), stufen = s.farben.map((x) => parseInt(x.slice(1), 16));
    for (let i = 0; i < n; i++) {
      const x = i / (n - 1) * (stufen.length - 1), j = Math.min(x | 0, stufen.length - 2), t = x - j;
      for (let k = 0; k < 3; k++) d[i * 4 + k] = ((stufen[j] >> (16 - 8 * k)) & 255) * (1 - t) + ((stufen[j + 1] >> (16 - 8 * k)) & 255) * t;
      d[i * 4 + 3] = 255;
    }
    const t = new THREE.DataTexture(d, n, 1); t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true;
    const u = this.matt.uniforms, z = parseInt(s.drueber.slice(1), 16);
    u.skala.value?.dispose(); u.skala.value = t; u.ende.value = ende;
    u.drueber.value.setRGB(((z >> 16) & 255) / 255, ((z >> 8) & 255) / 255, (z & 255) / 255, THREE.LinearSRGBColorSpace);
    this.male();
  }

  // ---- Pfeile für Lasten: {art:'pfeil'|'dreh', ort, richtung, farbe}
  zeichenSetzen(liste) {
    this.zeichen.traverse((o) => o.geometry?.dispose()); this.zeichen.clear();
    const l = this.mass * 0.16, d = l * 0.045;
    for (const z of liste) {
      if (z.art === 'punkt') { const k = new THREE.Mesh(new THREE.SphereGeometry(l * 0.07, 20, 14), new THREE.MeshBasicMaterial({ color: z.farbe, depthTest: false })); k.renderOrder = 9; k.position.copy(V(z.ort)); this.zeichen.add(k); continue; }
      if (z.art === 'hebel') { // gestrichelte Linie von der Kraftstelle zur Fläche
        const o = new THREE.Line(new THREE.BufferGeometry().setFromPoints([V(z.ort), V(z.bis)]), new THREE.LineDashedMaterial({ color: z.farbe, dashSize: l * 0.08, gapSize: l * 0.05 })); o.computeLineDistances(); this.zeichen.add(o); continue;
      }
      const g = new THREE.Group(), m = new THREE.MeshStandardMaterial({ color: z.farbe, roughness: 0.35, metalness: 0.1 });
      if (z.fleck) { // Druckstelle als Ring auf der Oberfläche
        const r = new THREE.Mesh(new THREE.TorusGeometry(z.fleck / 2, Math.max(z.fleck * 0.03, l * 0.012), 8, 48), m); r.position.copy(V(z.ort)); r.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), V(z.normale)); this.zeichen.add(r);
      }
      if (z.art === 'pfeil') { // Spitze berührt die Fläche
        const s = new THREE.Mesh(new THREE.CylinderGeometry(d, d, l * 0.72, 20), m), k = new THREE.Mesh(new THREE.ConeGeometry(d * 2.8, l * 0.28, 28), m);
        s.position.y = -l * 0.64; k.position.y = -l * 0.14; g.add(s, k);
      } else {
        const b = new THREE.Mesh(new THREE.TorusGeometry(l * 0.42, d, 14, 48, Math.PI * 1.5), m), k = new THREE.Mesh(new THREE.ConeGeometry(d * 2.8, l * 0.26, 28), m);
        k.position.set(l * 0.1, -l * 0.42, 0); k.rotation.z = -Math.PI / 2;
        const i = new THREE.Group(); i.add(b, k); i.rotation.x = -Math.PI / 2; g.add(i);
      }
      g.position.copy(V(z.ort)); g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), V(z.richtung).normalize());
      this.zeichen.add(g);
    }
    this.male();
  }

  // ---- Nummerierte Marken über dem Bild
  markenBauen(liste) {
    this.marken.replaceChildren(); this.markenListe = liste.map((m) => {
      const b = document.createElement('button'); b.className = `marke nr ${m.klasse}`; b.textContent = m.text; b.title = m.titel;
      b.onclick = m.klick; this.marken.append(b); return { b, ort: V(m.ort), weg: V(m.weg ?? [0, 0, 0]) };
    });
    this.male();
  }

  markenSetzen() {
    if (!this.markenListe?.length) return;
    const { clientWidth: b, clientHeight: h } = this.canvas;
    for (const m of this.markenListe) {
      m.jetzt = m.ort.clone().addScaledVector(m.weg, this.faktor ?? 0);
      const p = m.jetzt.clone().project(this.kamera);
      m.b.style.transform = `translate(${(p.x + 1) / 2 * b}px,${(1 - p.y) / 2 * h}px)`;
    }
    clearTimeout(this.verdeckt); this.verdeckt = setTimeout(() => {
      const o = this.ergebnis?.visible ? this.ergebnis : this.teil; if (!o) return;
      for (const m of this.markenListe) {
        if (!m.jetzt) continue; // noch nicht gezeichnet
        const r = m.jetzt.clone().sub(this.kamera.position), weit = r.length();
        this.strahl.set(this.kamera.position, r.normalize()); this.strahl.far = weit - this.mass * 0.01;
        const weg = this.schnitt.an && this.ebene.distanceToPoint(m.jetzt) < -1e-3 * this.mass;
        m.b.classList.toggle('weg-geschnitten', weg); m.b.classList.toggle('hinten', !weg && [...this.strahl.intersectObject(o), ...(this.schnittNetz ? this.strahl.intersectObject(this.schnittNetz) : [])].some((t) => !this.schnitt.an || this.ebene.distanceToPoint(t.point) > -1e-6 * this.mass));
      }
      this.strahl.far = Infinity;
    }, 120);
  }

  // ---- Kamera
  fahreNach(ziel, ort, sofort) {
    this.steuer.enableDamping = false; this.steuer.update(); this.steuer.enableDamping = !ruhig; // Nachschwingen vom Drehen stoppen
    if (sofort || ruhig) { this.kamera.position.copy(ort); this.steuer.target.copy(ziel); this.male(); return; }
    this.fahrt = { t: 0, z0: this.steuer.target.clone(), o0: this.kamera.position.clone(), z1: ziel, o1: ort }; this.male();
  }

  fahren(t) {
    const f = this.fahrt; f.t ||= t; const x = Math.min((t - f.t) / 700, 1), e = x * x * (3 - 2 * x);
    this.steuer.target.lerpVectors(f.z0, f.z1, e); this.kamera.position.lerpVectors(f.o0, f.o1, e);
    if (x === 1) this.fahrt = null;
  }

  einpassen(sofort, blick) {
    const r = blick ?? V([0.62, -0.95, 0.72]).normalize();
    if (!this.mitte) return;
    if (!this.fotoMass && !this.canvas.clientWidth) { this.spaeter = true; return; } // Bühne gerade ausgeblendet
    const rechts = new THREE.Vector3(0, 0, 1).cross(r).normalize(), hoch = r.clone().cross(rechts);
    const rand = this.skalaAn ? 0.74 : 0.84;
    const [b, h] = this.fotoMass ?? [this.canvas.clientWidth, this.canvas.clientHeight], { l = 0, r: re = 0, u = 0, o = 0 } = this.rand ?? {};
    const ty = Math.tan(THREE.MathUtils.degToRad(this.kamera.fov / 2)), fy = ty * (h - u - o) / h * rand, fx = ty * (b - l - re) / h * rand;
    let weit = 0; // so nah heran, dass alle acht Ecken in die freie Fläche passen
    for (let i = 0; i < 8; i++) {
      const e = V([i & 1 ? this.kasten.max.x : this.kasten.min.x, i & 2 ? this.kasten.max.y : this.kasten.min.y, i & 4 ? this.kasten.max.z : this.kasten.min.z]).sub(this.mitte);
      weit = Math.max(weit, e.dot(r) + Math.max(Math.abs(e.dot(rechts)) / fx, Math.abs(e.dot(hoch)) / fy));
    }
    const ort = this.mitte.clone().addScaledVector(r, weit); if (!blick) this.heim = [this.mitte.clone(), ort.clone()];
    this.fahreNach(this.mitte.clone(), ort, sofort);
  }

  zeigeStelle(ort) {
    const z = V(ort), raus = z.clone().sub(this.mitte).normalize(), blick = this.kamera.position.clone().sub(this.steuer.target).normalize();
    let n = new THREE.Vector3(), nah = Infinity; const e = this.feld?.ecken, na = this.ergebnis?.geometry.attributes.normal;
    if (e) for (let i = 0; i < e.length; i += 3) {
      const d = (e[i] - z.x) ** 2 + (e[i + 1] - z.y) ** 2 + (e[i + 2] - z.z) ** 2;
      if (d < nah) { nah = d; n.fromBufferAttribute(na, i / 3); }
    }
    const r = n.multiplyScalar(1.4).add(raus.multiplyScalar(0.3)).add(blick.multiplyScalar(0.8)).normalize();
    this.fahreNach(z, z.clone().addScaledVector(r, this.mass * 0.85));
  }

  // ---- Maus und Finger
  treffer(e, objekt) {
    const r = this.canvas.getBoundingClientRect();
    this.strahl.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), this.kamera);
    if (!objekt) return undefined;
    if (!this.schnitt.an) return this.strahl.intersectObject(objekt)[0];
    const offen = this.strahl.intersectObject(objekt).filter((t) => this.ebene.distanceToPoint(t.point) > -1e-6 * this.mass), innen = objekt === this.ergebnis && this.schnittNetz ? this.strahl.intersectObject(this.schnittNetz) : [];
    return [...offen, ...innen].sort((a, b) => a.distance - b.distance)[0];
  }

  zeiger() {
    let start, bild;
    const c = this.canvas;
    c.addEventListener('pointerdown', (e) => { // Pinsel vor der Kamerasteuerung abfangen
      if (!this.pinsel?.an || e.button || this.ergebnis?.visible || !this.treffer(e, this.teil)) return;
      e.stopImmediatePropagation(); start = null; this.gemalt = new Set(); this.malen(e); const zieh = (ev) => this.malen(ev), ende = () => { removeEventListener('pointermove', zieh); removeEventListener('pointerup', ende); removeEventListener('pointercancel', ende); this.ereignisse.gemalt([...this.gemalt]); };
      addEventListener('pointermove', zieh); addEventListener('pointerup', ende); addEventListener('pointercancel', ende);
    }, { capture: true });
    c.addEventListener('pointerdown', (e) => { start = [e.clientX, e.clientY]; this.fahrt = null; });
    c.addEventListener('pointermove', (e) => {
      if (e.buttons || bild) return;
      bild = requestAnimationFrame(() => {
        bild = 0;
        if (this.ergebnis?.visible) {
          const t = this.treffer(e, this.ergebnis); this.zeigerOrt = null;
          this.ereignisse.wert(t ? this.wertAn(t) : null, e);
        } else {
          const t = this.treffer(e, this.teil), nr = t ? this.flaeche[t.faceIndex] : null;
          if (nr !== this.ueber) { this.ueber = nr; this.faerben(this.farbe ?? (() => null)); }
          this.zeigerOrt = t?.point ?? null; if (this.skalaAn) this.male();
          this.ereignisse.ueber(nr, e, t?.point);
        }
      });
    });
    c.addEventListener('pointerleave', () => { if (bild) cancelAnimationFrame(bild); bild = 0; this.zeigerOrt = null; this.male(); this.ereignisse.ueber(null); if (this.ueber != null) { this.ueber = null; this.faerben(this.farbe); } });
    c.addEventListener('click', (e) => {
      if (!start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 5 || this.ergebnis?.visible) return;
      const t = this.treffer(e, this.teil); if (t) this.ereignisse.klick(this.flaeche[t.faceIndex], t.point.toArray());
    });
    c.addEventListener('dblclick', (e) => {
      if (this.ergebnis?.visible) return;
      const t = this.treffer(e, this.teil); if (t) this.ereignisse.doppelt(this.flaeche[t.faceIndex]);
    });
  }

  wertAn(t) {
    const innen = t.object === this.schnittNetz, f = innen ? this.schnittFeld : this.feld, p = t.object.geometry.attributes.position, { a, b, c } = t.face, k = new THREE.Vector3();
    THREE.Triangle.getBarycoord(t.point, ...[a, b, c].map((i) => new THREE.Vector3().fromBufferAttribute(p, i)), k);
    const misch = (feld) => feld[a] * k.x + feld[b] * k.y + feld[c] * k.z;
    const weg = [0, 1, 2].map((j) => f.weg[a * 3 + j] * k.x + f.weg[b * 3 + j] * k.y + f.weg[c * 3 + j] * k.z);
    return { auslastung: misch(f.auslastung), spannung: misch(f.spannung), weg: Math.hypot(...weg), zone: misch(f.zone) > 0.5 };
  }
}
