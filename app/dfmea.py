"""Design-FMEA nach AIAG-VDA (2019) aus den Rechnungen einer Konstruktion.

Die App schlägt vor: Fehlerarten aus den Nachweisen, Ursachen aus den Maßen mit dem größten Einfluss,
Auftreten (A) aus der Auslastung, Entdeckung (E) aus der Nachweisart, Bedeutung (B) grob aus der Fehlerart.
Was der Anwender einträgt, hat Vorrang. Besondere Merkmale sind die Maße und Werte, die einen kritischen Nachweis bestimmen.
"""
import hashlib
import math
import re

import formel

# ---------------------------------------------------------------- Aufgabenpriorität

_B = ((9, 10), (7, 8), (4, 6), (2, 3), (1, 1))
_A = ((8, 10), (6, 7), (4, 5), (2, 3), (1, 1))
_E = ((7, 10), (5, 6), (2, 4), (1, 1))
# Zeilen: Bedeutung 9-10, 7-8, 4-6, 2-3; je Auftreten 8-10, 6-7, 4-5, 2-3, 1; Spalten Entdeckung 7-10, 5-6, 2-4, 1
_AP = {
    0: ("HHHH", "HHHH", "HHHM", "HMLL", "LLLL"),
    1: ("HHHH", "HHHM", "HMMM", "MMLL", "LLLL"),
    2: ("HHMM", "MMML", "MLLL", "LLLL", "LLLL"),
    3: ("MMLL", "LLLL", "LLLL", "LLLL", "LLLL"),
}


def _band(x, baender):
    return next(i for i, (a, b) in enumerate(baender) if a <= x <= b)


def ap(b, a, e):
    """Aufgabenpriorität H, M oder L aus Bedeutung, Auftreten, Entdeckung (je 1 bis 10)."""
    i = _band(b, _B)
    if i == 4:
        return "L"
    return _AP[i][_band(a, _A)][_band(e, _E)]


# ---------------------------------------------------------------- Fehlerarten

# Teil des Nachweisnamens -> Fehlerart, Folge, Bedeutung (Vorschlag)
_ARTEN = [
    ("knick", "Ausknicken", "Bauteil knickt plötzlich aus, Last fällt herab oder Funktion fällt aus", 9),
    ("dauerfest", "Ermüdungsbruch", "Bruch ohne Vorwarnung nach vielen Lastwechseln", 9),
    ("tragfähig", "Anschlagmittel überlastet", "Last kann abstürzen", 10),
    ("neigungswinkel", "Strang zu flach, Kraft steigt", "Anschlagmittel überlastet, Last kann abstürzen", 10),
    ("abscher", "Abscheren", "Verbindung trennt sich, Funktion fällt aus", 8),
    ("gewinde reißt", "Gewinde reißt aus", "Verbindung löst sich, Teil fällt ab", 8),
    ("schraube nicht überlastet", "Schraube überlastet, reißt", "Verbindung löst sich, Teil fällt ab", 8),
    ("klemmkraft", "Verbindung rutscht oder klafft", "Teil verschiebt sich, Schraube lockert sich", 7),
    ("rutsch", "Verbindung rutscht durch", "Drehmoment wird nicht übertragen, Funktion fällt aus", 7),
    ("spannkraft", "Werkstück rutscht in der Spannung", "Werkstück löst sich, Ausschuss oder Gefahr an der Maschine", 8),
    ("selbsthemmung", "Gewinde dreht unter Last zurück", "Spindel oder Last bewegt sich ungewollt", 7),
    ("lebensdauer", "Lager fällt vorzeitig aus", "Laufgeräusch, Spiel, Stillstand", 6),
    ("block", "Feder setzt auf Block", "Federkraft fehlt, Feder bricht", 5),
    ("durchbiegung", "Zu große Durchbiegung", "Maß- oder Formabweichung, Funktion eingeschränkt", 5),
    ("verdrehung", "Zu große Verdrehung", "Winkelfehler, Funktion eingeschränkt", 5),
    ("verschiebung", "Zu große Verschiebung", "Maß- oder Formabweichung, Funktion eingeschränkt", 5),
    ("pressung", "Eindrücken oder Verschleiß an der Kontaktfläche", "Spiel, Lageabweichung, Fressen", 5),
    ("lochleibung", "Bohrung weitet sich auf", "Spiel in der Verbindung, Lageabweichung", 6),
    ("naht", "Riss in der Schweißnaht", "Verbindung versagt, Teil löst sich", 8),
    ("spannung", "Bleibende Verformung, danach Bruch", "Teil verbiegt sich oder bricht, Funktion fällt aus", 8),
    ("schub", "Bleibende Verformung, danach Bruch", "Teil verbiegt sich oder bricht, Funktion fällt aus", 8),
    ("mises", "Bleibende Verformung, danach Bruch", "Teil verbiegt sich oder bricht, Funktion fällt aus", 8),
]


def fehlerart(name, sproede=False):
    n = name.lower()
    for teil, art, folge, b in _ARTEN:
        if teil in n:
            if teil == "spannung" and sproede:
                return "Bruch", "Teil bricht ohne Vorwarnung", 8
            return art, folge, b
    return f"Nachweis „{name}“ nicht erfüllt", "Funktion eingeschränkt", 6


# ---------------------------------------------------------------- Bewertungsvorschläge

def auftreten(auslastung, zusatz=()):
    """Vorschlag für A aus der Auslastung (100 % = Grenze mit Soll-Sicherheit). Ohne Versuch nie besser als 2."""
    if auslastung is None:
        a, grund = 8, "nicht nachgewiesen"
    elif auslastung > 1.5:
        a, grund = 10, "weit über der Grenze"
    elif auslastung > 1.0005:
        a, grund = 9, "über der Grenze"
    elif auslastung > 0.9:
        a, grund = 6, "knapp unter der Grenze"
    elif auslastung > 0.7:
        a, grund = 4, "mit Reserve"
    elif auslastung > 0.5:
        a, grund = 3, "mit guter Reserve"
    else:
        a, grund = 2, "mit großer Reserve"
    teile = [f"Auslastung {round(auslastung * 100)} %, {grund}." if auslastung is not None else grund.capitalize() + "."]
    for t in zusatz:
        a, teile = min(a + 1, 10), teile + [t + "."]
    return a, teile


# ---------------------------------------------------------------- Einfluss der Eingaben

_LAENGE, _KRAFT = (1, 0, 0, 0), {(1, 1, -2, 0), (2, 1, -2, 0), (-1, 1, -2, 0), (2, 1, -3, 0), (0, 1, 0, 0)}


def _sorte(e):
    if e.get("aus"):
        return "werkstoff"
    try:
        dim = formel.einheit(e.get("einheit", ""))[1]
    except formel.Formelfehler:
        return "sonst"
    return "mass" if dim == _LAENGE else "last" if dim in _KRAFT else "sonst"


def einfluss(v, werte, auswahl, kontext):
    """Je Nachweis: wie stark seine Auslastung auf 5 % mehr von jeder Eingabe reagiert (Elastizität)."""
    basis = formel.rechnen(v, werte, auswahl, kontext, bilder=False)
    vorher = {n["name"]: n["auslastung"] for n in basis["nachweise"]}
    meta = {e["id"]: e for e in v["eingaben"]}
    aus = {n: [] for n in vorher}
    for x in basis["eingaben"]:
        w, e = x["wert"], meta.get(x["id"])
        if not e or not isinstance(w, (int, float)) or not w:
            continue
        r = formel.rechnen(v, werte | {x["id"]: w * 1.05}, auswahl, kontext, bilder=False)
        if r["fehler"]:
            continue
        for n in r["nachweise"]:
            a0, a1 = vorher.get(n["name"]), n["auslastung"]
            if a0 and a1 and a0 > 0 and a1 > 0:
                el = math.log(a1 / a0) / math.log(1.05)
                if abs(el) > 0.05:
                    aus[n["name"]].append({"id": x["id"], "name": e["name"], "einheit": e.get("einheit", ""), "wert": w, "sorte": _sorte(e), "el": el})
    for n in aus:
        aus[n].sort(key=lambda t: -abs(t["el"]))
    return aus


def _z(x):
    return formel.zahl(x, 4)


def _wert(t):
    return f"{_z(t['wert'])} {t['einheit']}".strip()


def ursache_aus(einfluesse):
    """Ursachen in Worten aus den stärksten Einflüssen, als Liste; angezeigt mit „; “ dazwischen."""
    teile = []
    for t in einfluesse[:3]:
        if t["sorte"] == "mass" and t["el"] < 0:
            teile.append(f"{t['name']} zu klein ({_wert(t)})")
        elif t["sorte"] == "mass":
            teile.append(f"{t['name']} zu groß ({_wert(t)})")
        elif t["sorte"] == "last" and t["el"] > 0:
            teile.append(f"{t['name']} höher als angenommen ({_wert(t)})")
        elif t["sorte"] == "werkstoff" and t["el"] < 0:
            teile.append(f"{t['name']} des Werkstoffs geringer als angenommen")
        if len(teile) == 2:
            break
    return teile or ["Annahmen der Berechnung treffen nicht zu"]


# ---------------------------------------------------------------- Zeilen bauen

def _schluessel(*teile):
    roh = ":".join(str(t) for t in teile)
    return roh if len(roh) <= 80 else roh[:60] + hashlib.sha1(roh.encode()).hexdigest()[:12]


def _zeile(schluessel, element, funktion, art, folge, b, ursache, vermeidung, entdeckung, e, auslastung, zusatz=(), massnahme="", ziel=None, a=None, a_grund=None):
    a_vor, grund = auftreten(auslastung, zusatz) if a is None else (a, a_grund)
    teile = ursache if isinstance(ursache, list) else [ursache]
    ursache = "; ".join(teile)
    return {"ursache_teile": teile, "schluessel": schluessel, "element": element, "funktion": funktion, "fehlerart": art, "folge": folge, "ursache": ursache,
            "vermeidung": vermeidung, "entdeckung": entdeckung[0], "massnahme": massnahme, "auslastung": auslastung, "ziel": ziel,
            "vorschlag": {"B": b, "A": a_vor, "E": e if isinstance(e, int) else entdeckung[1]},
            "grund": {"B": ["Vorschlag aus der Fehlerart.", "Die Bedeutung hängt von der Folge in deiner Maschine ab, bitte selbst bewerten."],
                      "A": grund if isinstance(grund, list) else [grund], "E": [x for x in entdeckung[2:] if x]}}


def zeilen_statik(q):
    """Statik, Dynamik und Lücken aus aktueller_stand und urteil."""
    aus, merkmale = [], []
    fall, st, w = q["fall"], q.get("statik"), q.get("werkstoff") or {}
    sproede = bool(w.get("sproede"))
    zusatz = [t for t, da in (("Werkstoffwerte sind ungeprüfte Richtwerte", w.get("richtwert")),
                              ("Modell aus Scan oder Foto, Maße unsicher", (q.get("modell") or {}).get("grob"))) if da]
    vermeidung = f"Auslegung mit Soll-Sicherheit {_z(fall['soll'])} gegen {'Zugfestigkeit' if sproede else 'Streckgrenze'}, Werkstoff {fall['werkstoff']}"
    if st:
        abw = st.get("abweichung_spannung", 0)
        fem = ("FEM-Rechnung mit zwei Netzen", 5 if abw <= 0.1 else 6,
               f"FEM mit Kontrolle durch ein zweites Netz, Abweichung {round(abw * 100)} %." + ("" if abw <= 0.1 else " Noch netzabhängig, deshalb schlechter."))
        art, folge, b = ("Bruch", "Teil bricht ohne Vorwarnung", 8) if sproede else ("Bleibende Verformung, danach Bruch", "Teil verbiegt sich oder bricht, Funktion fällt aus", 8)
        for i, s in enumerate(st.get("stellen", [])):
            if i and s["auslastung"] < 0.3:
                continue
            z = _zeile(_schluessel("statik", s["ursache"], s["seite"]), "Teil, Statik am Modell", "Lasten aufnehmen und weiterleiten", art, folge, b,
                       f"{s['ursache']}, Stelle {i + 1} ({'Zug' if s['seite'] == 'Zug' else 'Druck'})", vermeidung, fem, None, s["auslastung"],
                       zusatz + (["Spannung noch netzabhängig"] if s.get("abweichung", 0) > 0.1 else []),
                       s["vorschlag"] if s["auslastung"] > 0.9 else "", "statik")
            aus.append(z)
            if s.get("dicke") and s.get("dicke_min"):
                merkmale.append({"schluessel": _schluessel("m", "statik", s["ursache"], s["seite"]), "merkmal": f"Wandstärke an Stelle {i + 1}",
                                 "wert": f"{_z(s['dicke'])} mm", "grenze": f"mindestens {_z(math.ceil(s['dicke_min'] * 10) / 10)} mm", "zeilen": [z["schluessel"]]})
            elif m := re.search(r"\((R[\d,]+|Ø [\d,]+)\)", s["ursache"]):
                merkmale.append({"schluessel": _schluessel("m", "statik", s["ursache"]), "merkmal": s["ursache"].split(" (")[0] + f", Stelle {i + 1}",
                                 "wert": m[1], "grenze": "nicht kleiner als gezeichnet" if m[1].startswith("R") else "Lage und Randabstand wie gezeichnet", "zeilen": [z["schluessel"]]})
        for buchstabe, s in zip("ABC", st.get("spitzen", [])):  # wie im 3D-Bild beschriftet
            if s.get("ecke"):
                aus.append(_zeile(_schluessel("spitze", *[round(x) for x in s["ort"]]), "Teil, Statik am Modell", "Lasten aufnehmen und weiterleiten",
                                  "Anriss an scharfer Innenecke", "Riss wächst, Teil bricht", 8, f"Scharfe Innenecke ohne Radius im Modell (Ecke {buchstabe})", vermeidung,
                                  ("FEM kann scharfe Ecken nicht bewerten", 8, "Die Spannung an einer scharfen Ecke hängt nur vom Netz ab."),
                                  None, None, (), "Echten Radius einzeichnen und neu rechnen.", "statik", a=6, a_grund="Spannung an der Ecke nicht bewertbar."))
        if fall.get("verformung_max"):
            g = st["verformung"] / fall["verformung_max"]
            aus.append(_zeile("statik:verformung", "Teil, Statik am Modell", f"Lage halten, höchstens {_z(fall['verformung_max'])} mm Verschiebung",
                              "Zu große Verschiebung", "Maß- oder Formabweichung, Funktion eingeschränkt", 5,
                              f"Steifigkeit zu gering ({_z(st['verformung'])} mm)", vermeidung, fem, None, g, zusatz, "", "statik"))
    dy = q.get("dynamik")
    if dy:
        modal = ("Modalanalyse mit FEM", 5, "Eigenfrequenzen aus der FEM-Modalanalyse.")
        for x in dy.get("resonanz", []):
            if x["name"].endswith("doppelte Frequenz") and x["auslastung"] <= 1:
                continue
            aus.append(_zeile(_schluessel("dyn", "res", x["name"]), "Teil, Dynamik", "Ruhig laufen, nicht mitschwingen", f"Resonanz: {x['name']}",
                              "Starke Schwingung, Lärm, Maßabweichung, Ermüdung", 6,
                              f"Eigenfrequenz {_z(x['eigen'])} Hz nahe der Anregung {_z(x['hz'])} Hz", "Abstand der Eigenfrequenzen zur Anregung",
                              modal, None, x["auslastung"], ["Frequenz am Rand des geprüften Bereichs"] if x.get("unklar") else [],
                              "Steifer bauen oder Masse ändern, damit die Eigenfrequenz wegrückt." if x["auslastung"] > 0.9 else "", "dynamik"))
        if a := dy.get("antwort"):
            k = a.get("spitze") or {}
            ort = k["stellen"][0]["ursache"] if k.get("stellen") else "höchste Spannung"
            stoss = a.get("art") == "stoss"
            aus.append(_zeile("dyn:spitze", "Teil, Dynamik", "Schwingung oder Stoß aushalten", "Bruch oder bleibende Verformung beim Stoß" if stoss else "Bleibende Verformung durch Schwingung",
                              "Teil verbiegt sich oder bricht", 8, ort, vermeidung, ("FEM, zeitabhängige Rechnung", 5, "Spitzenwert aus der FEM-Schwingungsrechnung."),
                              None, k.get("auslastung"), zusatz, "", "dynamik"))
            if d := a.get("dauer"):
                ort = d["stellen"][0]["ursache"] if d.get("stellen") else "höchste Wechselspannung"
                z = _zeile("dyn:dauer", "Teil, Dynamik", "Wechsellast dauerhaft ertragen", "Ermüdungsbruch", "Bruch ohne Vorwarnung nach vielen Lastwechseln", 9,
                           ort, f"Dauerfestigkeit mit Soll-Sicherheit {_z(fall['dynamik']['soll'])}, Rauheit Rz {_z(fall['dynamik']['rz'])} µm",
                           ("FEM mit Dauerfestigkeitsbewertung", 6, "Rechnerische Dauerfestigkeit, ohne Versuch."), None, d.get("auslastung"), zusatz, "", "dynamik")
                aus.append(z)
                merkmale.append({"schluessel": "m:rauheit", "merkmal": "Oberflächenrauheit an der Stelle höchster Wechselspannung",
                                 "wert": f"Rz {_z(fall['dynamik']['rz'])} µm", "grenze": f"höchstens Rz {_z(fall['dynamik']['rz'])} µm", "zeilen": [z["schluessel"]]})
    # Was laut Urteil offen ist und oben nicht schon steht
    for p in q["urteil"]["punkte"]:
        if p["ziel"] in ("statik", "dynamik") and p["auslastung"] is None and p["offen"]:
            aus.append(_zeile(_schluessel("offen", p["name"]), f"Teil, {p['name']}", "Lasten aufnehmen und weiterleiten", "Versagen nicht ausgeschlossen",
                              "Teil verformt sich oder bricht", 8, p["offen"][0], vermeidung, ("Noch keine gültige Rechnung", 9, "Ergebnis fehlt oder ist veraltet."),
                              None, None, (), "Neu berechnen.", p["ziel"]))
    for l in q["urteil"]["luecken"]:
        if l.startswith("Grobeinschätzung") or "Richtwerte" in l:
            continue  # steckt schon in A
        aus.append(_zeile(_schluessel("luecke", hashlib.sha1(l.encode()).hexdigest()[:10]), "Konstruktion", "Vollständig nachgewiesen",
                          "Verbindung oder Nachweis fehlt", "Versagen an nicht gerechneter Stelle", 7, l, "", ("Nicht gerechnet", 9, "Dafür gibt es noch keine Rechnung."),
                          None, None, (), "Fehlende Berechnung anlegen."))
    if aus and (w.get("Re") or w.get("Rm")):
        merkmale.append({"schluessel": "m:werkstoff", "merkmal": f"Werkstoff {fall['werkstoff']}",
                         "wert": f"Zugfestigkeit {_z(w['Rm'])} MPa" if sproede else f"Streckgrenze {_z(w['Re'])} MPa",
                         "grenze": "mit Zeugnis 3.1 nach EN 10204 belegen", "zeilen": [z["schluessel"] for z in aus if z["ziel"] in ("statik", "dynamik")]})
    return aus, merkmale


def zeilen_rechnung(r, v, kontext, sproede=False, zusatz=()):
    """Eine Zeile je Nachweis einer Berechnung, mit Ursachen und besonderen Merkmalen aus dem Einfluss der Eingaben."""
    aus, merkmale = [], []
    if not r["nachweise"]:
        return aus, merkmale
    try:
        einf = einfluss(v, r["werte"], r["auswahl"], kontext) if not r["fehlt"] and not r["fehler"] else {}
    except formel.Formelfehler:
        einf = {}
    quelle = (v.get("quelle") or "").strip()
    if r["vorlage"] == "blatt":
        entd = ("Eigenes Rechenblatt", 6, "Eigene Rechnung, Formeln nicht von einer Norm geprüft.")
    elif r["vorlage"].startswith("e"):
        entd = ("Eigene Formel", 6, "Eigene Formel, nicht von einer Norm geprüft.")
    else:
        entd = ("Rechnerischer Nachweis nach Formel", 5, "Nachweis mit bekannter Formel.", quelle)
    offen = ("Berechnung unvollständig", 9, "Für diesen Nachweis gibt es noch kein Ergebnis.")
    starke = {}
    for n in r["nachweise"]:
        art, folge, b = fehlerart(n["name"], sproede)
        e_n = einf.get(n["name"], [])
        z = _zeile(_schluessel(f"r{r['id']}", n["name"]), r["name"], v.get("name", r["name"]), art, folge, b,
                   ursache_aus(e_n) if e_n else (r["fehler"] or ("Es fehlt: " + ", ".join(r["fehlt"].values()) if r["fehlt"] else "Annahmen der Berechnung treffen nicht zu")),
                   f"Nachweis „{n['name']}“" + (f" mit Soll-Sicherheit {_z(kontext['soll'])}" if any(e["id"] == "S" for e in v["eingaben"]) else ""),
                   entd if n["auslastung"] is not None else offen, None, n["auslastung"], zusatz, "", r["id"])
        aus.append(z)
        for t in e_n:
            if t["sorte"] in ("mass", "last") and abs(t["el"]) >= 0.5:
                starke.setdefault(t["id"], (t, []))[1].append(z["schluessel"])
    # die zwei Maße mit dem größten Einfluss bekommen eine Grenze
    massgebend = sorted((x for x in starke.values() if x[0]["sorte"] == "mass"), key=lambda x: -abs(x[0]["el"]))[:2]
    for t, zs in massgebend:
        grenze = ""
        try:
            l = formel.loesen(v, r["werte"], r["auswahl"], kontext, t["id"], "auslastung", 1)
            grenze = f"{l['richtung']} {_z(l['wert'])} {t['einheit']}".strip()
        except formel.Formelfehler:
            pass
        merkmale.append({"schluessel": _schluessel("m", f"r{r['id']}", t["id"]), "merkmal": t["name"], "rechnung": r["name"], "wert": _wert(t),
                         "grenze": grenze or "wie berechnet", "zeilen": zs})
    for t, zs in (x for x in starke.values() if x[0]["sorte"] == "last"):
        merkmale.append({"schluessel": _schluessel("m", f"r{r['id']}", t["id"]), "merkmal": t["name"], "rechnung": r["name"], "wert": _wert(t),
                         "grenze": "Annahme, im Betrieb nicht überschreiten", "zeilen": zs, "annahme": True})
    return aus, merkmale


# ---------------------------------------------------------------- Zusammenführen mit den Eingaben des Anwenders

TEXTE = ("folge", "vermeidung", "entdeckung", "massnahme", "wer", "bis", "ursache")


def klasse_vorschlag(b, a):
    """CC: Sicherheit oder Gesetz betroffen (B 9-10). SC: wichtige Funktion (B 5-8) und nicht selten (A ab 4)."""
    return "CC" if b >= 9 else "SC" if b >= 5 and a >= 4 else ""


def zusammenfuehren(zeilen, merkmale, eigen):
    """Vorschläge plus Eingaben des Anwenders: Werte, Texte, eigene Zeilen und Klassen der Merkmale."""
    eingaben, aus = eigen.get("zeilen", {}), []
    for z in zeilen + [{"auslastung": None, "ziel": None, "grund": {}, "element": "", "funktion": "", "fehlerart": ""} | x | {"eigen": True} for x in eigen.get("eigene", [])]:
        e = eingaben.get(z["schluessel"], {}) if not z.get("eigen") else z
        z = dict(z)
        z["texte"] = {k: z.get(k, "") for k in TEXTE} if not z.get("eigen") else {}
        vor = z.get("vorschlag") or {}
        for k in "BAE":
            z[k] = e.get(k) or vor.get(k)
            z[f"{k}_eigen"] = bool(e.get(k)) or z.get("eigen", False)
        for k in TEXTE:
            z[k] = e[k] if e.get(k) is not None else z.get(k, "")
        z["ap"] = ap(z["B"], z["A"], z["E"]) if z["B"] and z["A"] and z["E"] else None
        aus.append(z)
    nach = {z["schluessel"]: z for z in aus}
    merkmale = merkmale + [{"zeilen": [], "wert": "", "grenze": ""} | m | {"eigen": True} for m in eigen.get("eigene_merkmale", [])]
    for m in merkmale:
        betroffen = [nach[s] for s in m["zeilen"] if s in nach and nach[s]["B"] and nach[s]["A"]]
        m["vorschlag"] = "" if m.get("annahme") else max((klasse_vorschlag(z["B"], z["A"]) for z in betroffen), key=lambda k: {"CC": 2, "SC": 1, "": 0}[k], default="")
        if not m.get("eigen"):
            m["klasse"] = eigen.get("merkmale", {}).get(m["schluessel"], m["vorschlag"])
            m["klasse"] = "" if m["klasse"] == "-" else m["klasse"]
    reihenfolge = {"H": 0, "M": 1, "L": 2, None: 3}
    aus.sort(key=lambda z: (reihenfolge[z["ap"]], -(z["B"] or 0) * (z["A"] or 0)))
    zahl = {k: sum(z["ap"] == k for z in aus) for k in "HML"}
    return {"kopf": eigen.get("kopf", {}), "zeilen": aus, "merkmale": merkmale, "zahlen": zahl | {
        "offen_b": sum(not z["B_eigen"] for z in aus), "merkmale": sum(bool(m["klasse"]) for m in merkmale)}}


def anhaengen(aus, name, teil, fremd):
    """Zeilen und Merkmale eines Teils in die DFMEA der Baugruppe übernehmen, nur zum Lesen."""
    for z in fremd["zeilen"]:
        aus["zeilen"].append(z | {"schluessel": _schluessel("g", teil, z["schluessel"]), "element": f"{name}: {z['element']}", "ziel": f"teil:{teil}", "fremd": True, "eigen": False,
                                  "teilname": name, "element_roh": z["element"], "eigener_name": z.get("eigen") or isinstance(z["ziel"], int) or bool(z.get("eigener_name"))})
    for m in fremd["merkmale"]:
        aus["merkmale"].append(m | {"schluessel": _schluessel("g", teil, m["schluessel"]), "merkmal": f"{name}: {m['merkmal']}", "fremd": True, "eigen": False,
                                    "teilname": name, "merkmal_roh": m["merkmal"], "eigener_text": bool(m.get("eigen") or m.get("eigener_text"))})
    reihenfolge = {"H": 0, "M": 1, "L": 2, None: 3}
    aus["zeilen"].sort(key=lambda z: (reihenfolge[z["ap"]], -(z["B"] or 0) * (z["A"] or 0)))
    aus["zahlen"] = {k: sum(z["ap"] == k for z in aus["zeilen"]) for k in "HML"} | {
        "offen_b": sum(not z["B_eigen"] for z in aus["zeilen"]), "merkmale": sum(bool(m["klasse"]) for m in aus["merkmale"])}
