// Prinzipskizzen zu den Berechnungen. Koordinaten in einem Feld von 240 x 130.
const p = (x1, y1, x2, y2, t = '', dx = 6, dy = 4) => `<line class="f" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" marker-end="url(#pf)"/>${t && `<text class="ft" x="${x1 + dx}" y="${y1 + dy}">${t}</text>`}`;
const m = (x1, y1, x2, y2, t) => { const s = Math.abs(x2 - x1) < 1; return `<line class="m" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" marker-start="url(#mp)" marker-end="url(#mp)"/><text class="mt" x="${(x1 + x2) / 2 + (s ? 6 : 0)}" y="${(y1 + y2) / 2 + (s ? 4 : -4)}" text-anchor="${s ? 'start' : 'middle'}">${t}</text>`; };
const r = (x, y, b, h, k = 'k', rx = 2) => `<rect class="${k}" x="${x}" y="${y}" width="${b}" height="${h}" rx="${rx}"/>`;
const c = (x, y, rad, k = 'k') => `<circle class="${k}" cx="${x}" cy="${y}" r="${rad}"/>`;
const d = (w, k = 'k') => `<path class="${k}" d="${w}"/>`;
const wand = (x, y1, y2, s = -1) => `<line class="h" x1="${x}" y1="${y1}" x2="${x}" y2="${y2}"/>` + Array.from({ length: Math.floor((y2 - y1) / 8) }, (_, i) => `<line class="m" x1="${x}" y1="${y1 + i * 8 + (s < 0 ? 0 : 8)}" x2="${x + 7 * s}" y2="${y1 + i * 8 + (s < 0 ? 8 : 0)}"/>`).join('');
const stuetze = (x, y) => d(`M${x} ${y}l-8 13h16z`);
const reihe = (x1, x2, y, t) => `<line class="f" x1="${x1}" y1="${y - 24}" x2="${x2}" y2="${y - 24}"/>` + [0, 1, 2, 3, 4, 5].map((i) => p(x1 + (x2 - x1) * i / 5, y - 24, x1 + (x2 - x1) * i / 5, y - 3)).join('') + `<text class="ft" x="${(x1 + x2) / 2 - 4}" y="${y - 30}">${t}</text>`;
const dreh = (x, y, rad, t) => `<path class="f" d="M${x - rad} ${y}a${rad} ${rad} 0 1 1 ${rad} ${rad}" marker-end="url(#pf)"/><text class="ft" x="${x + rad + 4}" y="${y - rad + 6}">${t}</text>`;
const achse = (x1, y1, x2, y2) => `<line class="a" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`;
const t = (x, y, s) => `<text class="mt" x="${x}" y="${y}">${s}</text>`;

export const SKIZZEN = {
  zug: ['Zugstab', () => wand(40, 40, 90) + r(40, 53, 120, 24) + p(162, 65, 205, 65, 'F', 28, -8) + m(40, 104, 160, 104, 'L')],
  traeger: ['Träger', (w) => {
    const f = w?.lastfall ?? 'Kragarm, Last am Ende', fest = f.startsWith('Beid'), krag = f.startsWith('Krag'), l = f.includes('verteilt') ? reihe(38, 200, 58, 'F') : f.includes('Ende') ? p(198, 18, 198, 56, 'F', -14, 8) : p(120, 18, 120, 56, 'F');
    return (krag || fest ? wand(36, 42, 88) : stuetze(44, 74)) + (fest ? wand(204, 42, 88, 1) : krag ? '' : stuetze(196, 74)) + r(36, 60, 168, 13) + l + m(36, 108, 204, 108, 'L');
  }],
  halteblech: ['Halteblech', () => wand(40, 34, 96) + r(40, 60, 130, 10) + p(160, 18, 160, 57, 'F') + m(40, 96, 160, 96, 'l') + m(100, 61, 100, 69, 't')],
  stuetzen: ['Zwei Stützen', () => r(36, 60, 168, 13) + stuetze(44, 74) + stuetze(196, 74) + p(95, 18, 95, 56, 'F') + m(44, 104, 95, 104, 'a') + m(44, 122, 196, 122, 'L')],
  knicken: ['Knickstab', () => `<g transform="translate(0 4)">${d('M116 28C138 52 138 76 116 104h8C146 76 146 52 124 28z')}${p(120, 0, 120, 24, 'F', 8, 14)}<line class="h" x1="98" y1="105" x2="142" y2="105"/>${m(84, 28, 84, 104, 'L')}</g>`],
  lochstab: ['Flachstab mit Bohrung', () => r(50, 40, 140, 50) + c(120, 65, 12, 'l') + p(48, 65, 14, 65, 'F', -24, -8) + p(192, 65, 226, 65, 'F', 14, -8) + m(176, 41, 176, 89, 'b') + m(108, 102, 132, 102, 'd')],
  torsion: ['Welle unter Drehmoment', () => wand(40, 36, 94) + r(40, 50, 130, 30) + achse(30, 65, 215, 65) + dreh(190, 65, 18, 'T') + m(40, 110, 170, 110, 'L') + m(70, 51, 70, 79, 'd')],
  welle: ['Welle mit Biegung', () => r(30, 54, 170, 22) + stuetze(44, 77) + stuetze(186, 77) + p(110, 14, 110, 51, 'M_b'.replace('_b', '')) + dreh(214, 65, 14, '') + `<text class="ft" x="214" y="40">T</text>` + m(80, 55, 80, 75, 'd')],
  passfeder: ['Passfeder', () => c(120, 68, 52) + c(120, 68, 32, 'l') + r(112, 28, 16, 17, 'z', 1) + m(88, 68, 152, 68, 'd') + dreh(204, 40, 13, 'T')],
  pressverband: ['Pressverband', () => r(80, 18, 80, 94) + r(40, 44, 160, 42, 'z') + achse(26, 65, 214, 65) + m(80, 122, 160, 122, 'l') + m(60, 45, 60, 85, 'd') + m(176, 19, 176, 111, 'D')],
  lager: ['Wälzlager', () => c(120, 66, 50) + c(120, 66, 37, 'l') + c(120, 66, 22) + c(120, 66, 12, 'l') + [0, 1, 2, 3, 4, 5, 6, 7].map((i) => c(120 + 29.5 * Math.cos(i * Math.PI / 4), 66 + 29.5 * Math.sin(i * Math.PI / 4), 6.5, 'z')).join('') + p(204, 66, 174, 66, 'P', -4, -8)],
  spindel: ['Gewindespindel', () => r(108, 10, 24, 110, 'z') + Array.from({ length: 13 }, (_, i) => `<line class="h" x1="108" y1="${14 + i * 8}" x2="132" y2="${19 + i * 8}"/>`).join('') + r(76, 52, 32, 34) + r(132, 52, 32, 34) + p(92, 20, 92, 49, 'F', -14) + p(148, 20, 148, 49) + m(176, 53, 176, 85, 'm')],
  schraube: ['Schraubenverbindung', () => r(62, 44, 46, 26) + r(132, 44, 46, 26) + r(62, 70, 46, 26) + r(132, 70, 46, 26) + r(111, 28, 18, 84, 'z') + r(98, 26, 44, 17, 'z') + r(98, 97, 44, 15, 'z') + p(120, 24, 120, 4, 'F_A'.replace('_A', ''), 6, -10) + p(204, 57, 182, 57, '') + p(36, 83, 58, 83, '')],
  abscheren: ['Schraube auf Abscheren', () => r(30, 44, 110, 20) + r(100, 65, 110, 20) + r(112, 34, 16, 62, 'z') + r(104, 26, 32, 17, 'z') + p(28, 54, 6, 54, 'F', -14, -8) + p(212, 75, 234, 75, 'F', 4, -8) + m(130, 104, 210, 104, 'e₁')],
  lochkreis: ['Schraubenkreis', () => c(120, 66, 56) + `<circle class="a" cx="120" cy="66" r="40"/>` + [0, 1, 2, 3, 4, 5, 6, 7].map((i) => c(120 + 40 * Math.cos((i + .5) * Math.PI / 4), 66 + 40 * Math.sin((i + .5) * Math.PI / 4), 6, 'l')).join('') + dreh(120, 66, 15, '') + `<text class="ft" x="140" y="62">T</text>`],
  einschraub: ['Gewindeloch', () => r(60, 48, 120, 72) + r(110, 20, 20, 76, 'z') + r(98, 14, 44, 18, 'z') + m(142, 49, 142, 95, 'm')],
  naht: ['Kehlnaht', () => r(40, 78, 160, 18) + r(110, 22, 20, 56) + d('M110 60L110 78L92 78Z', 'z') + d('M130 60L130 78L148 78Z', 'z') + p(120, 20, 120, 2, 'F', 8, -6) + t(152, 70, 'a')],
  bolzen: ['Bolzenverbindung', () => r(70, 30, 18, 70) + r(152, 30, 18, 70) + r(96, 44, 48, 70) + r(60, 60, 120, 18, 'z') + p(120, 114, 120, 129, '') + t(112, 40, 't_S'.replace('_S', '')) + t(184, 73, 'd') + `<text class="ft" x="128" y="128">F</text>`],
  kreisplatte: ['Runde Platte', () => wand(46, 46, 94) + wand(194, 46, 94, 1) + r(46, 62, 148, 14) + reihe(50, 188, 60, 'p') + m(120, 102, 194, 102, 'r') + achse(120, 50, 120, 108) + m(84, 63, 84, 75, 't')],
  platte_kraft: ['Platte mit Einzelkraft', () => wand(46, 46, 94) + wand(194, 46, 94, 1) + r(46, 62, 148, 14) + r(108, 56, 24, 6, 'z', 1) + p(120, 14, 120, 53, 'F') + m(120, 104, 194, 104, 'r') + achse(120, 78, 120, 110) + m(78, 63, 78, 75, 't')],
  rechteckplatte: ['Rechteckige Platte', () => d('M56 92L96 40H206L166 92Z') + d('M56 92V100H166L206 48V40', 'k') + p(110, 14, 110, 58, 'p') + p(150, 14, 150, 58) + m(56, 116, 166, 116, 'a') + t(196, 82, 'b')],
  flansch: ['Blindflansch', () => r(36, 46, 168, 24) + r(72, 70, 96, 5, 'z') + r(54, 34, 10, 48, 'z') + r(176, 34, 10, 48, 'z') + [84, 102, 120, 138, 156].map((x) => p(x, 104, x, 79)).join('') + `<text class="ft" x="164" y="102">p</text>` + m(59, 122, 181, 122, 'd_t'.replace('_t', 'ₜ')) + m(212, 47, 212, 69, 't')],
  rohr: ['Rohr unter Innendruck', () => c(120, 66, 52) + c(120, 66, 38, 'l') + [0, 1, 2, 3, 4, 5].map((i) => p(120 + 12 * Math.cos(i * Math.PI / 3), 66 + 12 * Math.sin(i * Math.PI / 3), 120 + 33 * Math.cos(i * Math.PI / 3), 66 + 33 * Math.sin(i * Math.PI / 3))).join('') + `<text class="ft" x="116" y="70">p</text>` + t(178, 62, 's')],
  spannen: ['Spannen über Reibung', () => r(80, 46, 80, 40, 'z') + r(50, 88, 140, 16) + r(104, 24, 32, 20) + p(120, 2, 120, 20, 'F', 8, 8) + p(34, 66, 76, 66, 'F_S'.replace('_S', ''), 0, -8)],
  pratze: ['Spannpratze', () => r(44, 42, 150, 18) + r(44, 62, 16, 40, 'z') + r(160, 62, 60, 40, 'z') + r(96, 24, 10, 78, 'z') + p(101, 4, 101, 22, 'F', 8, 8) + m(52, 114, 101, 114, 'l₁') + m(52, 128, 178, 128, 'l')],
  feder: ['Druckfeder', () => `<path class="s" d="M84 100H156${Array.from({ length: 6 }, (_, i) => `L${i % 2 ? 156 : 84} ${90 - i * 11}`).join('')}L84 28H156"/>` + p(120, 2, 120, 24, 'F', 8, 8) + m(84, 118, 156, 118, 'D')],
  anschlag: ['Schrägzug', () => `<line class="h" x1="120" y1="18" x2="66" y2="80"/><line class="h" x1="120" y1="18" x2="174" y2="80"/>` + achse(120, 12, 120, 82) + r(54, 80, 132, 30) + c(120, 16, 5, 'l') + t(124, 48, 'β') + t(112, 100, 'm')],
  drehen: ['Drehen', () => r(20, 40, 130, 44) + r(150, 50, 40, 24) + achse(10, 62, 205, 62) + d('M140 112l14-26 12 4 8 34z', 'z') + p(150, 120, 150, 88, 'F', -16, 2) + dreh(204, 40, 13, 'n')],
  fraesen: ['Fräsen', () => r(30, 72, 180, 42) + d('M30 72h70v14H30z', 'l') + c(106, 58, 28, 'z') + [0, 1, 2, 3].map((i) => c(106 + 28 * Math.cos(i * Math.PI / 2 + .5), 58 + 28 * Math.sin(i * Math.PI / 2 + .5), 4)).join('') + p(140, 80, 182, 80, 'F', 44, -6) + dreh(106, 58, 12, '') + t(146, 34, 'n')],
  bohren: ['Bohren', () => r(50, 70, 140, 46) + d('M110 70v24l10 8 10-8v-24z', 'l') + d('M111 14h18v80l-9 7-9-7z', 'z') + p(160, 22, 160, 62, 'F') + dreh(88, 30, 11, '') + t(66, 24, 'n') + m(110, 126, 130, 126, 'D')],
  fallstoss: ['Fallende Masse', () => stuetze(50, 98) + stuetze(190, 98) + r(40, 84, 160, 13) + r(100, 14, 40, 26, 'z') + t(114, 32, 'm') + p(120, 44, 120, 80, '') + m(156, 40, 156, 82, 'h')],
  aufprall: ['Aufprall', () => r(40, 44, 56, 40, 'z') + t(62, 68, 'm') + p(100, 64, 138, 64, 'v', 12, -8) + `<path class="s" style="stroke-width:2.5" d="M150 64h8l5-12 8 24 8-24 8 24 5-12h6"/>` + wand(200, 30, 100, 1) + `<line class="h" x1="20" y1="85" x2="206" y2="85"/>`],
  element: ['Spannungselement', () => r(90, 36, 60, 60) + p(152, 66, 188, 66, 'σ', 26, -8) + p(88, 66, 52, 66) + p(120, 34, 120, 8, 'σ', 8, -14) + p(120, 98, 120, 124) + p(96, 30, 142, 30, 'τ', -12, 2)],
  pressung: ['Flächenpressung', () => r(84, 30, 72, 36, 'z') + r(50, 66, 140, 36) + p(120, 4, 120, 27, 'F', 8, 8) + m(84, 116, 156, 116, 'l')],
  hertz: ['Kugel auf Ebene', () => c(120, 54, 34, 'z') + r(50, 88, 140, 22) + p(120, 2, 120, 18, 'F', 8, 8) + m(120, 54, 153, 54, 'r')],
};
export function skizze(id, auswahl, bild) {
  if (bild) return `<img class="skizze" src="${bild}" alt="Skizze">`;
  const s = SKIZZEN[id]; if (!s) return '';
  return `<svg class="skizze" viewBox="0 0 240 132" role="img" aria-label="${s[0]}"><defs><marker id="pf" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--c2)"/></marker><marker id="mp" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 1.5L10 5L0 8.5" fill="none" stroke="var(--t2)" stroke-width="1.5"/></marker></defs>${s[1](auswahl)}</svg>`;
}
