"""PDF-Bericht: Annahmen, Bilder, Ergebnisse und Hinweise einer Konstruktion."""
import io
import os
from contextvars import ContextVar
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle

from ablage import last_text, ort_text, richtung_text, z
from formel import zeile as fzeile
from i18n import ZAHL, englisch, uebersetzer

for name, datei in (("Text", "DejaVuSans"), ("Fett", "DejaVuSans-Bold")):
    pdfmetrics.registerFont(TTFont(name, f"{os.environ.get('SCHRIFTEN', '/usr/share/fonts/truetype/dejavu')}/{datei}.ttf"))
pdfmetrics.registerFontFamily("Text", normal="Text", bold="Fett", italic="Text", boldItalic="Fett")

TINTE, GRAU, LINIE, HELL = HexColor("#14171c"), HexColor("#4b5260"), HexColor("#d8dbe6"), HexColor("#f3f2fb")
LILA, BLAU = HexColor("#6a4ce2"), HexColor("#257de0")
STAND = {"passt": (HexColor("#0a8a1c"), "Passt"), "nicht": (HexColor("#c62f30"), "Passt nicht"), "offen": (HexColor("#b07800"), "Noch offen"), "info": (GRAU, "Ohne Nachweis"), "leer": (GRAU, "Nichts gerechnet")}
SKALA = ["#2456d6", "#1fa8c9", "#22b35a", "#f5d332", "#e2312d"]
B = A4[0] - 36 * mm  # nutzbare Breite


def stil(name, **k):
    return ParagraphStyle(name, **({"fontName": "Text", "fontSize": 9, "leading": 13, "textColor": TINTE} | k))


P, KLEIN, H1, H2, TITEL = stil("p"), stil("k", fontSize=7.6, leading=10.6, textColor=GRAU), stil("h1", fontName="Fett", fontSize=14, leading=18, spaceBefore=12, spaceAfter=6, textColor=LILA, keepWithNext=1), \
    stil("h2", fontName="Fett", fontSize=10.5, leading=14, spaceBefore=9, spaceAfter=4, keepWithNext=1), stil("t", fontName="Fett", fontSize=21, leading=26)


SPRACHE = ContextVar("sprache", default="de")
UEBERSETZER = ContextVar("uebersetzer", default=lambda x: x)


class Roh(str):
    """Text des Anwenders: wird nie übersetzt."""


def T(text):
    return text if isinstance(text, Roh) else UEBERSETZER.get()(text)


def zahlen(html):
    """Nur Zahlen ins Englische, für Zeilen mit Auszeichnung."""
    return ZAHL.sub(lambda m: englisch(m.group()), html) if SPRACHE.get() == "en" else html


def ab(text, s=P):
    """Absatz aus fremdem Text; Auszeichnungen darin gelten nicht."""
    return Paragraph(escape(T(str(text)) if not isinstance(text, Roh) else text), s)


def prozent(x):
    return "–" if x is None else "> 999 %" if x > 9.995 else f"{z(x * 100, 3 if x < 1 else 4)} %"


def tafel(zeilen, breiten, kopf=True, rechts=()):
    t = Table([[x if not isinstance(x, str) else ab(x, KLEIN if kopf and i == 0 else P) for x in r] for i, r in enumerate(zeilen)], colWidths=[b * B for b in breiten], repeatRows=1 if kopf else 0)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINIE), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5)]
                          + ([("BACKGROUND", (0, 0), (-1, 0), HELL)] if kopf else [])))
    return t


def werte(paare):
    """Zwei Spalten mit je Bezeichnung und Wert."""
    paare = [p for p in paare if p[1] not in (None, "")]
    felder = [[ab(a, KLEIN), b if not isinstance(b, str) else ab(b)] for a, b in paare]
    if len(felder) % 2:
        felder.append(["", ""])
    return tafel([felder[i] + felder[i + 1] for i in range(0, len(felder), 2)], (.22, .28, .22, .28), kopf=False)


def kasten(text, farbe="#b07800"):
    t = Table([[Paragraph(text, P)]], colWidths=[B])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HELL), ("LINEBEFORE", (0, 0), (0, -1), 3, HexColor(farbe)), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return KeepTogether([t, Spacer(1, 5)])


def bild(daten, breite=B):
    i = Image(io.BytesIO(daten))
    i.drawWidth, i.drawHeight = breite, breite * i.imageHeight / i.imageWidth
    return i


def bilder(liste):
    """Bilder mit Unterschrift, zwei nebeneinander oder eines über die ganze Breite."""
    liste = [x for x in liste if x[0]]
    if not liste:
        return []
    if len(liste) == 1:
        return [KeepTogether([bild(liste[0][0], B * .8), ab(liste[0][1], KLEIN), Spacer(1, 4)])]
    aus = []
    for i in range(0, len(liste), 2):
        paar = liste[i:i + 2]
        t = Table([[[bild(d, B * .49), ab(u, KLEIN)] for d, u in paar] + [""] * (2 - len(paar))], colWidths=[B / 2] * 2)
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        aus += [t, Spacer(1, 4)]
    return aus


def farbskala():
    d, n = Drawing(B, 24), 100
    for i in range(n):
        x = i / (n - 1) * 4
        a, b = HexColor(SKALA[min(int(x), 3)]), HexColor(SKALA[min(int(x), 3) + 1])
        t = x - min(int(x), 3)
        c = HexColor("#%02x%02x%02x" % tuple(round(255 * (getattr(a, k) * (1 - t) + getattr(b, k) * t)) for k in ("red", "green", "blue")))
        d.add(Rect(i * B * .9 / n, 12, B * .9 / n + .5, 9, fillColor=c, strokeColor=None))
    d.add(Rect(B * .9, 12, B * .1, 9, fillColor=HexColor("#7d0f52"), strokeColor=None))
    for x, s, o in ((0, "0 %", "start"), (B * .45, "50 %", "middle"), (B * .9, "100 % = Soll-Sicherheit", "end"), (B, "darüber", "end")):
        d.add(String(x, 2, T(s), fontName="Text", fontSize=7, fillColor=GRAU, textAnchor=o))
    return d


def kurve(x, y, xname, marken=(), zweite=None):
    """Einfaches Liniendiagramm, eine Achse je Richtung."""
    H, l, u = 120, 34, 26
    d, oben, rechts = Drawing(B, H), max([*y, *(zweite or [])]) * 1.08 or 1, max(x) or 1
    px, py = (lambda v: l + v / rechts * (B - l - 8)), (lambda v: u + v / oben * (H - u - 8))

    def teile(m):
        import math
        g = m / 4
        p = 10 ** math.floor(math.log10(g))
        s = next(f for f in (1, 2, 5, 10) if f * p >= g) * p
        return [i * s for i in range(int(m / s) + 1)]
    for v in teile(oben):
        d.add(Line(l, py(v), B - 8, py(v), strokeColor=LINIE, strokeWidth=.5))
        d.add(String(l - 4, py(v) - 2.5, T(z(v)), fontName="Text", fontSize=7, fillColor=GRAU, textAnchor="end"))
    for v in teile(rechts):
        d.add(String(px(v), u - 10, T(z(v)), fontName="Text", fontSize=7, fillColor=GRAU, textAnchor="middle"))
    d.add(String((l + B) / 2, 3, T(xname), fontName="Text", fontSize=7, fillColor=GRAU, textAnchor="middle"))
    for i, (v, t) in enumerate(m for m in marken if m[0] < rechts):
        d.add(Line(px(v), u, px(v), H - 6, strokeColor=TINTE, strokeWidth=.7, strokeDashArray=[3, 3]))
        d.add(String(px(v) + 3, H - 14 - 9 * (i % 3), T(t), fontName="Text", fontSize=7, fillColor=TINTE))
    if zweite:
        d.add(PolyLine([k for a, b in zip(x, zweite) for k in (px(a), py(b))], strokeColor=GRAU, strokeWidth=1, strokeDashArray=[4, 3]))
    d.add(PolyLine([k for a, b in zip(x, y) for k in (px(a), py(b))], strokeColor=BLAU, strokeWidth=1.5, strokeLineJoin=1))
    return d


class Seiten(canvas.Canvas):
    """Fußzeile mit Gesamtseitenzahl, die steht erst am Ende fest."""
    fuss = ""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.alle = []

    def showPage(self):
        self.alle.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        for i, s in enumerate(self.alle, 1):
            self.__dict__.update(s)
            self.setFillColor(GRAU)
            self.setFont("Text", 7)
            self.drawString(18 * mm, 10 * mm, self.fuss)
            self.drawRightString(A4[0] - 18 * mm, 10 * mm, T(f"Seite {i} von {len(self.alle)}"))
            super().showPage()
        super().save()


def schwachstellen(k, soll):
    r = [["Nr.", "Ursache", "Spannung", "Sicherheit", "Vorschlag"]]
    r += [[str(i), s["ursache"] + (f", {len(s['orte'])} Stellen" if len(s["orte"]) > 1 else ""), f"{z(s['spannung'])} MPa", z(s["sicherheit"]), s["vorschlag"]] for i, s in enumerate(k["stellen"], 1)]
    aus = [ab("Schwachstellen", H2), tafel(r, (.06, .26, .14, .13, .41))] if len(r) > 1 else []
    if any(s.get("ecke") for s in k["spitzen"]):
        aus.append(kasten(f"<b>{escape(T('Scharfe Innenecke nicht bewertet.'))}</b> " + escape(T("Dort ist die Spannung in echt höher als hier angegeben. Den wirklichen Radius einzeichnen und neu rechnen.")), "#c62f30"))
    return aus


def rechenblatt(r):
    """Rechenblatt in seiner Reihenfolge: Text, Eingaben, Formeln mit eingesetzten Werten, Nachweise."""
    FZ = stil("bz", leading=15, spaceAfter=2)
    sch, ein, aus = {x["id"]: x for x in r["schritte"]}, {x["id"]: x for x in r["eingaben"]}, [ab(Roh(r["name"]), H2)]
    grau = lambda x: f' <font color="#4b5260" size="7.6">{escape(x)}</font>'
    for zl in r.get("reihen", []):
        if zl["art"] == "text":
            aus.append(Paragraph(f"<b>{escape(zl['text'])}</b>", stil("bt", spaceBefore=6, spaceAfter=2, keepWithNext=1)))
        elif zl["art"] == "eingabe":
            e = ein.get(zl["id"], {})
            wert = zahlen(f"{z(e['wert'], 6)}\u202f{escape(zl.get('einheit', ''))}") if e.get("wert") is not None else escape(T("fehlt"))
            if zl.get("varianten"):
                wert = zahlen("; ".join(z(x, 6) for x in zl["varianten"]) + f"\u202f{escape(zl.get('einheit', ''))}")
            herkunft = T("aus Konstruktion" if zl["id"] == "S" else "aus Werkstoff") if zl.get("aus") else zl.get("name") if zl.get("name") != zl["id"] else ""
            aus.append(Paragraph(f"{fzeile(zl['id'])} = {wert}" + (grau(herkunft) if herkunft else ""), FZ))
        elif zl["art"] == "schritt" and (x := sch.get(zl["id"])):
            aus.append(Paragraph(zahlen(x["zeile"]) + (grau(x["name"]) if x["name"] and x["name"] != x["id"] else "") if x.get("zeile") else f"{fzeile(x['id'])} = ?", FZ))
        elif zl["art"] == "nachweis" and zl["nr"] < len(r["nachweise"]):
            n = r["nachweise"][zl["nr"]]
            farbe, wort = STAND["offen" if n["auslastung"] is None else "passt" if n["auslastung"] <= 1.0005 else "nicht"]
            werte = " ".join(f"{z(n[k][0], 4)} {n[k][1]}" if n.get(k) else "?" for k in ("istwert",)) + (" ≥ " if n["min"] else " ≤ ") + (f"{z(n['grenzwert'][0], 4)} {n['grenzwert'][1]}" if n.get("grenzwert") else "?")
            aus.append(Paragraph(f'<font color="{farbe.hexval().replace("0x", "#")}"><b>{escape(T(wort))}</b></font>  {escape(n["name"])}: {zahlen(escape(werte))}, {escape(T("Auslastung"))} {zahlen(escape(prozent(n["auslastung"])))}', FZ))
        elif zl["art"] == "diagramm" and zl.get("xs"):
            pkt = [(x, y) for x, y in zip(zl["xs"], zl["ys"]) if y is not None]
            titel = escape(zl["name"]) if zl.get("name") else f"{fzeile(zl['y'])} {escape(T('über'))} {fzeile(zl['x'])}"
            if len(pkt) > 1:
                aus.append(KeepTogether([Paragraph(f"<b>{titel}</b>" + (f' <font color="#4b5260" size="7.6">{escape(zl["einheit_y"])}</font>' if zl["einheit_y"] else ""), stil("dt", spaceBefore=4)),
                                         kurve([p[0] for p in pkt], [p[1] for p in pkt], f"{zl['x']} in {zl['einheit_x']}")]))
        elif zl["art"] == "fehler":
            nr = zl["zeile"]
            aus.append(kasten(f"<b>{escape(T(f'Zeile {nr}:'))}</b> {escape(T(zl['text']))}", "#c62f30"))
    if v := r.get("varianten"):
        kopf = [""] + [f"{z(x, 4)} {v['einheit']}".strip() for x in v["werte"]]
        zeilen = [[Roh(s["name"]) if s["name"] != s["id"] else Paragraph(fzeile(s["id"]), P)] + [f"{z(x, 4)} {s['einheit']}".strip() if x is not None else "–" for x in s["werte"]] for s in v["zeilen"]]
        zeilen += [[Roh(n["name"])] + [prozent(a) for a in n["auslastung"]] for n in v["nachweise"]]
        breite = 1 / len(kopf)
        aus += [Paragraph(f"<b>{escape(T('Varianten von'))} </b>{fzeile(v['id'])}", stil("vt", spaceBefore=6, spaceAfter=3, keepWithNext=1)), tafel([kopf] + zeilen, [breite] * len(kopf))]
    if r["fehlt"]:
        aus.append(kasten(escape(T("Es fehlt:") + " " + ", ".join(T(x) for x in r["fehlt"].values()))))
    if r["notiz"]:
        aus.append(Paragraph(f"<b>{escape(T('Notiz:'))}</b> " + escape(r["notiz"]), P))
    return aus + [Spacer(1, 6)]


def merkmal_text(m):
    """Name des Merkmals übersetzt; Namen von Teilen, Rechnungen und eigene Merkmale bleiben."""
    roh = m.get("merkmal_roh", m["merkmal"])
    return Roh((f"{m['teilname']}: " if m.get("fremd") else "") + (roh if m.get("eigen") or m.get("eigener_text") else T(roh)) + (f" ({m['rechnung']})" if m.get("rechnung") else ""))


AP_FARBE = {"H": "#c62f30", "M": "#c45a12", "L": "#0a8a1c"}


def dfmea_teil(fm):
    """DFMEA als Tabelle: kompakt, eine Zeile je Fehlerart und Ursache, danach die besonderen Merkmale."""
    zelle = lambda x: ab(Roh(x) if isinstance(x, Roh) else x or "–", KLEIN)
    k = fm.get("kopf") or {}
    aus = [CondPageBreak(60 * mm), ab("DFMEA", H1)]
    kopf = [(n, Roh(k[s])) for s, n in (("funktion", "Funktion"), ("team", "Team"), ("verantwortlich", "Verantwortlich")) if k.get(s)]
    z_ = fm["zahlen"]
    kopf.append(("Aufgabenpriorität", f"{z_['H']} hoch, {z_['M']} mittel, {z_['L']} niedrig"))
    if z_["offen_b"]:
        kopf.append(("Noch nicht bewertet", f"Bedeutung in {z_['offen_b']} Zeilen nur vorgeschlagen"))
    aus += [werte(kopf), Spacer(1, 5)]
    b_, a_, e_ = ("S", "O", "D") if SPRACHE.get() == "en" else ("B", "A", "E")
    r = [["AP", "Element, Fehlerart", "Fehlerfolge", Roh(b_), "Fehlerursache", "Vermeidung", Roh(a_), "Entdeckung", Roh(e_), "Maßnahme"]]
    for x in fm["zeilen"]:
        vorl = "" if x["B_eigen"] else "*"
        ap = Paragraph(f'<font name="Fett" color="{AP_FARBE[x["ap"]]}">{x["ap"]}{vorl}</font>' if x["ap"] else "–", P)
        roh = x["element_roh"] if x.get("fremd") else x["element"]
        eigen = x.get("eigen") or (x.get("eigener_name") if x.get("fremd") else isinstance(x["ziel"], int))
        name = (f"{x['teilname']}: " if x.get("fremd") else "") + (roh if eigen else T(roh))
        elem = Paragraph(f"{escape(name)}<br/><b>{escape(T(x['fehlerart']) if not x.get('eigen') else x['fehlerart'])}</b>", KLEIN)
        txt = lambda k: Roh(x[k]) if x.get("eigen") or x[k] != x.get("texte", {}).get(k) else Roh("; ".join(T(y) for y in x["ursache_teile"])) if k == "ursache" and x.get("ursache_teile") else x[k]
        mass = txt("massnahme") + (f" ({', '.join(v for v in (x.get('wer'), x.get('bis')) if v)})" if x.get("wer") or x.get("bis") else "")
        r.append([ap, elem, zelle(txt("folge")), str(x["B"] or "–"), zelle(txt("ursache")), zelle(txt("vermeidung")), str(x["A"] or "–"), zelle(txt("entdeckung")), str(x["E"] or "–"), zelle(Roh(mass) if isinstance(txt("massnahme"), Roh) else mass)])
    aus += [tafel(r, (.05, .15, .13, .04, .15, .14, .04, .13, .04, .13)), ab("* Bedeutung nur vorgeschlagen, AP vorläufig. Aufgabenpriorität nach AIAG-VDA-Handbuch 2019.", KLEIN)]
    merkmale = [m for m in fm["merkmale"] if not m.get("annahme")]
    if merkmale:
        aus += [ab("Besondere Merkmale", H2), tafel([["Merkmal", "Jetzt", "Grenze", "Klasse"]] + [[merkmal_text(m), Roh(m["wert"]) if m.get("eigen") else m["wert"] or "–",
                                                                                              Roh(m["grenze"]) if m.get("eigen") else m["grenze"] or "–", m["klasse"] or "–"] for m in merkmale], (.42, .18, .3, .1))]
    if annahmen := [m for m in fm["merkmale"] if m.get("annahme")]:
        aus += [ab("Annahmen, die gelten müssen", H2)] + [ab(Roh(f"• {merkmal_text(m)}: {T(m['wert'])}"), P) for m in annahmen]
    return aus


def erstellen(ziel, d, fotos, angaben):
    """d: Stand wie in der Historie, dazu 'ausgerechnet' (Rechenwege), 'kurve'. fotos: Name -> JPEG. angaben: titel, bearbeiter, bemerkung, rechenwege."""
    fall, urteil, w, modell, s = d["fall"], d["urteil"], d["werkstoff"], d["modell"], []
    sprache = angaben.get("sprache", "de")
    SPRACHE.set(sprache)
    UEBERSETZER.set(uebersetzer(sprache))
    farbe, wort = STAND[urteil["stand"]]
    if urteil["stand"] == "passt" and urteil["luecken"]:
        wort = "Passt, soweit gerechnet"
    zeit = datetime.now()
    s += [Spacer(1, 25 * mm), ab(Roh(angaben["titel"]), TITEL), Spacer(1, 3), ab(Roh((f"Strength calculation of {zeit:%m/%d/%Y, %I:%M %p}" + (f", prepared by {angaben['bearbeiter']}" if angaben["bearbeiter"] else "")) if sprache == "en" else
                                                                         f"Festigkeitsberechnung vom {zeit:%d.%m.%Y, %H:%M} Uhr" + (f", Bearbeitung: {angaben['bearbeiter']}" if angaben["bearbeiter"] else "")), KLEIN), Spacer(1, 8)]
    m = urteil["massgebend"]
    feld = Table([[Paragraph(f'<font name="Fett" size="15" color="#ffffff">{escape(T(wort))}</font>', stil("u", leading=20)),
                   Paragraph('<font color="#ffffff">' + (f"{escape(T('Am stärksten ausgelastet:'))} <b>{escape(T(m['name']))}</b> {escape(T('mit'))} {escape(T(prozent(m['auslastung'])))}" if m else escape(T("Es liegt noch kein Nachweis vor."))) + "</font>", P)]], colWidths=[B * .42, B * .58])
    feld.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), farbe), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 11), ("ROUNDEDCORNERS", [8] * 4)]))
    s += [feld, Spacer(1, 8)]
    if angaben["bemerkung"]:
        s += [Paragraph(escape(angaben["bemerkung"]).replace("\n", "<br/>"), P), Spacer(1, 6)]
    if fotos.get("modell"):
        s += bilder([(fotos["modell"], "Modell mit Lagern (blau) und Lasten (orange)")])

    s.append(ab("Nachweise im Überblick", H1))
    if urteil["punkte"]:
        r = [["Stand", "Berechnung", "Maßgebend", "Auslastung"]]
        for p in sorted(urteil["punkte"], key=lambda p: -(p["auslastung"] or -1)):
            f, t = STAND[p["stand"]]
            r.append([Paragraph(f'<font color="{f.hexval().replace("0x", "#")}"><b>{escape(T(t))}</b></font>', P), p["name"], "; ".join(T(x) for x in [x for x in [p["worauf"]] if x] + p["offen"]), prozent(p["auslastung"])])
        s += [tafel(r, (.17, .3, .39, .14)), ab("100 % heißt: Die Grenze mit der gewählten Soll-Sicherheit ist genau erreicht.", KLEIN)]
    if urteil["luecken"]:
        s += [Spacer(1, 5), kasten(f"<b>{escape(T('Noch offen'))}</b><br/>" + "<br/>".join("• " + escape(T(x)) for x in urteil["luecken"]))]

    if d.get("art") == "baugruppe":
        s.append(ab("Teile der Baugruppe", H1))
        if d["glieder"]:
            r = [["Teil", "Anzahl", "Stand", "Maßgebend", "Auslastung", "Gewicht"]]
            for g in d["glieder"]:
                f, wort_ = STAND[g["stand"]]
                m_ = g["massgebend"]
                r.append([Roh(g["name"]), str(g["anzahl"]), Paragraph(f'<font color="{f.hexval().replace("0x", "#")}"><b>{escape(T(wort_))}</b></font>', P), m_["name"] if m_ else "–",
                          prozent(m_["auslastung"]) if m_ else "–", f"{z(g['masse_kg'] * g['anzahl'], 4)} kg" if g["masse_kg"] is not None else "–"])
            s.append(tafel(r, (.3, .1, .15, .22, .12, .11)))
            if d.get("masse_kg") is not None:
                s.append(ab(f"Gesamtgewicht {z(d['masse_kg'], 4)} kg", KLEIN))
        else:
            s.append(ab("Die Baugruppe hat noch keine Teile.", P))

    s.append(ab("Teil und Werkstoff", H1))
    teil = [("Bezeichnung", Roh(d["name"]))]
    if modell:
        a, b = modell["kasten"]
        teil += [("Außenmaße", " × ".join(z(y - x, 4) for x, y in zip(a, b)) + " mm"), ("Herkunft", {"scan": "Scan", "zeichnung": "Zeichnung"}.get(modell.get("herkunft"), "CAD-Datei") + (", Grobeinschätzung" if modell.get("grob") else "")), ("Volumen", f"{z(modell['volumen'] / 1000, 4)} cm³")]
        if w.get("dichte"):
            teil.append(("Gewicht", f"{z(modell['volumen'] * w['dichte'] * 1e-6, 4)} kg"))
    teil += [("Werkstoff", fall["werkstoff"]), ("Rohteildicke", f"{z(fall['dicke'], 4)} mm")]
    teil += [(n, f"{z(w[k], 6)}{e}") for k, n, e in (("Re", "Streckgrenze", " MPa"), ("Rm", "Zugfestigkeit", " MPa"), ("E", "E-Modul", " MPa"), ("nu", "Querkontraktion", ""), ("dichte", "Dichte", " kg/dm³")) if w.get(k)]
    s += [werte(teil), ab(f"Quelle der Kennwerte: {w.get('quelle') or 'eigene Eingabe, ungeprüft'}", KLEIN)]
    if modell and modell.get("koerper"):
        s += [ab("Körper und Fugen", H2), tafel([["Körper", "Werkstoff", "Vorspannkraft"]] + [[Roh(x["name"]), x["werkstoff"], f"{z(x['vorspannung'], 4)} N" if x.get("vorspannung") else "–"] for x in modell["koerper"]], (.4, .35, .25))]
        if modell.get("fugen"):
            s += [Spacer(1, 4), tafel([["Fuge", "Verbindung"]] + [[Roh(" / ".join(x["namen"])), "Fest verbunden" if x["art"] == "fest" else f"Kontakt, Reibwert {z(x['mu'], 2)}"] for x in modell["fugen"]], (.5, .5))]

    if modell and (fall["lager"] or fall["lasten"]):
        s.append(ab("Lager und Lasten", H1))
        namen = {"fest": "Fest", "gleitend": "Gleitend", "bohrung": "Bolzen, drehbar"}
        if fall["lager"]:
            s += [tafel([["Lager", "Art", "Wo"]] + [[str(i), namen[l["art"]], f"{len(l['flaechen'])} {'Fläche' if len(l['flaechen']) == 1 else 'Flächen'}"] for i, l in enumerate(fall["lager"], 1)], (.12, .4, .48)), Spacer(1, 6)]
        if fall["lasten"]:
            s.append(tafel([["Last", "Größe", "Richtung", "Wo", "Verlauf"]] + [[str(i), last_text(l), richtung_text(l), ort_text(l), l["verlauf"]] for i, l in enumerate(fall["lasten"], 1)], (.08, .26, .2, .31, .15)))

    if k := d["statik"]:
        s += [CondPageBreak(90 * mm), ab("Statik", H1), werte([("Sicherheit", f"{z(k['sicherheit'])} (Soll {z(fall['soll'])})"), ("Höchste Spannung", f"{z(k['spannung'])} MPa ({k['groesse']})"), ("Größte Verschiebung", f"{z(k['verformung'])} mm"), ("Netzvergleich", f"Spannung ± {z(k['abweichung_spannung'] * 100)} %, Verschiebung ± {z(k['abweichung_verformung'] * 100)} %"),
                                                                  ("Netz", f"{z(k['knoten'], 6)} Punkte, Stufe {fall['feinheit']}"), ("Lastsumme X / Y / Z", " / ".join(z(x, 4) if abs(x) > 1e-3 else "0" for x in k["lastsumme"]) + " N")]), Spacer(1, 6)]
        b = bilder([(fotos.get("statik"), "Auslastung, Verformung überhöht"), (fotos.get("statik_hinten"), "Ansicht von der Gegenseite")])
        s += b + ([farbskala()] if b else []) + schwachstellen(k, fall["soll"])
        s += [ab("Auflagerkräfte", H2), tafel([["Lager", "X in N", "Y in N", "Z in N"]] + [[str(i), *(z(x, 4) if abs(x) > 0.5 else "0" for x in a)] for i, a in enumerate(k["auflager"], 1)], (.16, .28, .28, .28))]
        if k["grosse_verformung"]:
            s.append(kasten("Die Verformung ist groß gegenüber der Wandstärke. Die Rechnung gilt nur für kleine Verformungen und ist hier ungenau."))

    if y := d["dynamik"]:
        e, a = fall["dynamik"], y["antwort"]
        s += [CondPageBreak(80 * mm), ab("Dynamik", H1), ab("Eigenfrequenzen", H2)]
        hz = y["hz"]
        s.append(tafel([[f"Form {j + 1}: {z(hz[j], 4)} Hz" if j < len(hz) else "" for j in range(i, i + 4)] for i in range(0, len(hz), 4)], (.25,) * 4, kopf=False))
        s.append(ab("Die Lager gelten als starr. In echt geben Schrauben, Tisch und Maschine nach, die wirklichen Frequenzen liegen tiefer.", KLEIN))
        if y["resonanz"]:
            s += [ab("Abstand zur Resonanz", H2), tafel([["Erregung", "Frequenz", "Nächste Eigenfrequenz", "Bewertung"]] + [[x["name"], f"{z(x['hz'], 4)} Hz", f"{z(x['eigen'], 4)} Hz (Form {x['form']})", "zu nah" if x["auslastung"] > 1 else "nicht sicher geprüft" if x["unklar"] else "ausreichend"] for x in y["resonanz"]], (.36, .18, .26, .2))]
        if a:
            sp = a["spitze"]
            s += [ab("Einzelner Stoß" if a["art"] == "stoss" else "Erzwungene Schwingung", H2),
                  werte([("Stoßdauer", f"{z(e['stoss_ms'])} ms")] * (a["art"] == "stoss") + [("Frequenz", f"{z(a['hz'], 4)} Hz" if a.get("hz") else "langsamer Lastwechsel")] * (a["art"] != "stoss") + [("Dämpfung", f"{z(e['daempfung'])} %"), ("Überhöhung", f"× {z(a['faktor'])}"), ("Größter Ausschlag", f"{z(a['weg'])} mm"), ("Höchste Spannung", f"{z(sp['spannung'])} MPa"), ("Sicherheit", f"{z(sp['sicherheit'])} (Soll {z(fall['soll'])})")]), Spacer(1, 5)]
            if a["art"] == "stoss":
                s += [kurve(a["zeit"], [x / a["langsam"] for x in a["verlauf"]], "Zeit in ms", zweite=[x / a["langsam"] for x in a["last"]]), ab("Ausschlag im Vergleich zur langsam aufgebrachten Last (gestrichelt)", KLEIN)]
            else:
                s += [kurve(a["kurve_hz"], [x / a["langsam"] for x in a["kurve"]], "Frequenz in Hz", [(x["hz"], x["name"].split(" ")[0]) for x in y["resonanz"] if not x["name"].endswith("doppelte Frequenz")]), ab("Überhöhung je Frequenz gegenüber langsamem Lastwechsel", KLEIN)]
            s += bilder([(fotos.get("form"), f"Erste Schwingform, {z(hz[0], 4)} Hz"), (fotos.get("dauer") or fotos.get("spitze"), "Auslastung, Dauerfestigkeit" if fotos.get("dauer") else "Auslastung bei der höchsten Spannung")])
            if q := a.get("dauer"):
                s += [ab("Dauerfestigkeit", H2), werte([("Sicherheit", f"{z(q['sicherheit'])} (Soll {z(e['soll'])})"), ("Gleichwertiger Ausschlag", f"± {z(q['spannung'])} MPa"), ("Dauerfest bis", f"± {z(q['grenze'])} MPa"), ("Rauheit", f"Rz {z(e['rz'])} µm, Faktor {z(q['rauheit'])}"), ("Werkstoffgruppe", q["gruppe"]), ("Lebensdauer", f"etwa {z(q['lastwechsel'], 1)} Lastwechsel, ohne Reserve" if q["lastwechsel"] else "dauerfest")])]
                s += schwachstellen(q, e["soll"])
            else:
                s += schwachstellen(sp, fall["soll"])
        elif fotos.get("form"):
            s += bilder([(fotos["form"], f"Erste Schwingform, {z(hz[0], 4)} Hz")])

    if d["ausgerechnet"]:
        s.append(ab("Berechnungen", H1))
        for r in d["ausgerechnet"]:
            if r["vorlage"] == "blatt":
                s += rechenblatt(r)
                continue
            teile = [ab(r["name"], H2), ab(Roh((T(r["art"]) + ". " if r.get("art") else "") + T(r["text"])), KLEIN)]
            ein = [f"{T(x['name'])}: {z(x['wert'], 6) if x['wert'] is not None else T('fehlt')} {x['einheit']}".strip() for x in r["eingaben"]]
            ein = [f"{T(a)}: {T(b)}" for a, b in r["wahl"]] + ein
            teile.append(tafel([[ein[j] if j < len(ein) else "" for j in range(i, i + 2)] for i in range(0, len(ein), 2)], (.5, .5), kopf=False))
            s.append(KeepTogether(teile))
            if angaben["rechenwege"]:
                s += [Spacer(1, 4)] + [Paragraph(f'<font color="#4b5260" size="7.6">{escape(T(x["name"]))}</font><br/>{zahlen(x["zeile"])}', stil("f", leading=14, spaceAfter=3)) for x in r["schritte"] if x.get("zeile")]
            if r["nachweise"]:
                s.append(tafel([["Nachweis", "Vorhanden", "Grenze", "Auslastung"]] + [[x["name"], *(f"{z(x[k][0], 4)} {x[k][1]}" if x.get(k) else "–" for k in ("istwert", "grenzwert")), prozent(x["auslastung"])] for x in r["nachweise"]], (.4, .22, .22, .16)))
            if r["fehler"] or r["fehlt"]:
                s.append(kasten(escape(T(r["fehler"]) if r["fehler"] else T("Es fehlt:") + " " + ", ".join(T(x) for x in r["fehlt"].values()))))
            if r["notiz"]:
                s.append(Paragraph(f"<b>{escape(T('Notiz:'))}</b> " + escape(r["notiz"]), P))
            s.append(ab(f"Quelle: {r['quelle'] or 'eigene Formel, ungeprüft'}", KLEIN))

    if angaben.get("dfmea", True) and (fm := d.get("dfmea")) and fm["zeilen"]:
        s += dfmea_teil(fm)

    s += [ab("Annahmen und Grenzen", H1)]
    kontakt = any(x["art"] == "kontakt" for x in (modell or {}).get("fugen", []))
    punkte = ["Gerechnet wird mit elastischem Werkstoff und kleinen Verformungen. " + ("Fugen mit Kontakt können abheben und bis zur Reibgrenze rutschen, alle übrigen Körper gelten als fest verbunden." if kontakt else "Mehrere Körper gelten als fest verbunden."),
              "Lager halten auch auf Zug und geben nicht nach. Abheben und Reibung an den Lagern sind nicht berücksichtigt.",
              "Rechnerische Spitzen an scharfen Innenecken und am Rand der Befestigung zählen nicht zur Sicherheit.", "Verbesserungsvorschläge und nötige Stärken sind Faustregeln. Danach ist neu zu rechnen.", *urteil["tipps"],
              "Dieser Bericht ist eine Vorauslegung. Er ersetzt keinen geprüften Festigkeitsnachweis nach geltendem Regelwerk."]
    s += [ab(Roh("• " + T(x))) for x in punkte]

    def seite(c, _):
        if c.getPageNumber() == 1:
            c.saveState()
            p = c.beginPath()
            p.rect(0, A4[1] - 30 * mm, A4[0], 30 * mm)
            c.clipPath(p, stroke=0)
            c.linearGradient(0, A4[1], A4[0], A4[1] - 30 * mm, (LILA, BLAU))
            c.setFillColor(white)
            c.setFont("Fett", 22)
            c.drawString(18 * mm, A4[1] - 18 * mm, "KupKon")
            c.restoreState()
    Seiten.fuss = f"{angaben['titel'][:70]}  ·  {zeit.strftime('%m/%d/%Y' if sprache == 'en' else '%d.%m.%Y')}  ·  " + T("Vorauslegung, kein Nachweis nach Regelwerk")
    doc = BaseDocTemplate(str(ziel), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm, title=angaben["titel"], author=angaben["bearbeiter"], subject=T("Festigkeitsberechnung"))
    doc.addPageTemplates(PageTemplate("s", [Frame(18 * mm, 18 * mm, B, A4[1] - 34 * mm, 0, 0, 0, 0)], onPage=seite))
    doc.build(s, canvasmaker=Seiten)
