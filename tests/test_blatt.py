"""Rechenblatt: getippte Zeilen, Einheiten, Fehler, Nachweise und der Weg durch Server, Urteil, Bericht und Historie."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import blatt  # noqa: E402
import formel as F  # noqa: E402
from test_ablage import eigener_ordner, lesen  # noqa: E402,F401
from test_web import c, neu  # noqa: E402,F401

K = {"Re": 235.0, "Rm": 360.0, "E": 210000.0, "nu": 0.3, "soll": 1.5}


def rechne(text, kontext=K):
    v, reihen = blatt.vorlage(text, kontext)
    e = F.rechnen(v, {}, {}, kontext)
    werte = {s["id"]: s["wert"] for s in e["schritte"]} | {x["id"]: x["wert"] for x in e["eingaben"]}
    return werte, e, reihen


def fehler(text):
    return [r["text"] for r in blatt.vorlage(text, K)[1] if r["art"] == "fehler"]


@pytest.mark.parametrize("zeilen,name,soll", [
    ("F = 12,5 kN\nb = 40 mm\nt = 8 mm\nA = b*t\nsigma = F/A -> MPa", "sigma", 12500 / 320),
    ("F = 12.5 kN\nA = 320 mm²\nsigma = F/A", "sigma", 12500 / 320),          # Punkt geht auch, Einheit ergibt sich: MPa
    ("p = 10 bar\nq = p*20 mm² -> N", "q", 20.0),                             # 1 bar = 0,1 N/mm²
    ("n = 1500 1/min\nw = 2*pi*n", "w", 2 * math.pi * 25),                     # Ergebnis in 1/s
    ("F = 1 kN\nalpha = 30°\nF_h = F*cos(alpha)", "F_h", 1000 * math.cos(math.pi / 6)),
    ("t = 8 mm\ny = 10 t", "y", 80.0),                                        # eigener Name schlägt die Einheit Tonne
    ("L = 1,2 m -> mm", "L", 1200.0),                                         # Eingabe umgerechnet
    ("m = 2 kg\na = 3 m/s²\nF = m*a", "F", 6.0),
    ("x = -5 kN\ny = 2*x -> kN", "y", -10.0),
    ("M = 150 Nm\nd = 30 mm\ntau = 16*M/(pi*d^3) -> MPa", "tau", 16 * 150e3 / (math.pi * 30**3)),
    ("r = 2,5e3 mm\nr_m = r -> m", "r_m", 2.5),
    ("E_eigen = 70 GPa\nx = E_eigen -> MPa", "x", 70000.0),
    ("a = 3 mm\nb = 4 mm\nc = wurzel(a^2 + b^2)", "c", 5.0),
    ("a = 3 mm\nb = 4 mm\nm = max(a; b)\nw = wenn(a > b; a; b)", "w", 4.0),
    # Regelgewinde: Tabellenwerte der ISO 898-1 (gerundet) und ISO 724
    ("A = gewinde_As(12 mm)", "A", pytest.approx(84.3, abs=0.05)),
    ("A = gewinde_As(16 mm)", "A", pytest.approx(157, abs=0.5)),
    ("A = gewinde_As(24 mm)", "A", pytest.approx(353, abs=0.5)),
    ("A = gewinde_As(5 mm)", "A", pytest.approx(14.2, abs=0.05)),
    ("A = gewinde_As(1,6 mm)", "A", pytest.approx(1.27, abs=0.005)),
    ("d = gewinde_d2(10 mm)", "d", pytest.approx(9.026, abs=0.0005)),
    ("d = gewinde_d3(20 mm)", "d", pytest.approx(16.933, abs=0.0005)),
    ("P = gewinde_P(64 mm)", "P", 6.0),
    ("F = 2 kN\nA = 100 mm²\nσ = F/A -> MPa\nx = 2 σ", "x", 40.0),             # griechische Namen, auch mit Zahl davor
])
def test_rechnet(zeilen, name, soll):
    w, e, reihen = rechne(zeilen)
    assert not [r for r in reihen if r["art"] == "fehler"], reihen
    assert e["fehler"] is None and w[name] == (soll if hasattr(soll, "expected") else pytest.approx(soll, rel=1e-12))


def test_einheit_ergibt_sich():
    _, e, _ = rechne("F = 12,5 kN\nA = 320 mm²\nsigma = F/A\nM = F*20 mm\nk = F/(2 mm)\nq = A/A")
    assert {s["id"]: s["einheit"] for s in e["schritte"]} == {"sigma": "MPa", "M": "Nm", "k": "N/mm", "q": ""}


def test_werkstoff_und_nachweis():
    w, e, reihen = rechne("F = 20 kN\nA = 100 mm²\nsigma = F/A -> MPa\nsigma <= Re/S  # Zug\nF >= 25 kN  # Mindestkraft")
    assert w["Re"] == 235 and w["S"] == 1.5 and [r["id"] for r in reihen if r.get("aus")] == ["Re", "S"]
    zug, mindest = e["nachweise"]
    assert zug["name"] == "Zug" and zug["auslastung"] == pytest.approx(200 / (235 / 1.5))
    assert mindest["name"] == "Mindestkraft" and mindest["min"] and mindest["auslastung"] == pytest.approx(25 / 20)
    assert e["auslastung"] == pytest.approx(200 / (235 / 1.5))
    # ohne Werkstoffwerte fehlt die Grenze, das Blatt rechnet trotzdem weiter
    _, e, _ = rechne("F = 20 kN\nA = 100 mm²\nsigma = F/A\nsigma <= Re/S", {"soll": 1.5})
    assert e["fehlt"] == {"Re": "Streckgrenze"} and e["auslastung"] is None


def test_eigene_werte_schlagen_werkstoff():
    w, _, reihen = rechne("Re = 355 MPa\nS = 2\nsigma = 100 MPa\nsigma <= Re/S")
    assert w["Re"] == 355 and w["S"] == 2 and not [r for r in reihen if r.get("aus")]


@pytest.mark.parametrize("zeile,teil", [
    ("x = F + b", "nicht addieren"),
    ("x = z*2", "„z“ ist noch nicht festgelegt"),
    ("b = 5 mm", "schon festgelegt"),
    ("2x = 3", "geht nicht als Name"),
    ("x = F -> mm", "verlangt ist mm"),
    ("x = 3 mm -> N", "lässt sich nicht in N angeben"),
    ("x = F/0", "kein Ergebnis"),
    ("einfach Text", "Erwartet ist"),
    ("F <= b", "dieselbe Einheit"),
    ("x = 3 Zentner", "„Zentner“ ist noch nicht festgelegt"),
    ("x = 3 mm -> Zentner", "kenne ich nicht"),
    ("x = 2 ** ** 3", "Tippfehler"),
    ("x = wurzel(-1)", "kein Ergebnis"),
    ("x = gewinde_As(13 mm)", "kein metrisches Regelgewinde"),
    ("x = gewinde_As(12)", "Nenndurchmesser als Länge"),
])
def test_fehler_je_zeile(zeile, teil):
    f = fehler(f"F = 1 kN\nb = 4 mm\n{zeile}\ny = F*2")
    assert len(f) == 1 and teil in f[0], f
    assert rechne(f"F = 1 kN\nb = 4 mm\n{zeile}\ny = F*2")[0]["y"] == 2000  # Zeilen danach rechnen weiter


def test_grenzen():
    assert fehler("\n".join(f"x{i} = {i} mm" for i in range(blatt.MAX_ZEILEN + 1)))
    assert fehler("x = " + "1+" * 400 + "1")


def test_anzeige_im_rechenweg():
    _, e, _ = rechne("F = 12,5 kN\nA = 216 mm²\nsigma = F/A -> MPa")
    s = e["schritte"][0]
    assert s["zeile"].replace("\u202f", " ") == "σ = F / A = 12,5 kN / 216 mm² = <b>57,87 MPa</b>"
    assert "<mfrac>" in s["voll"] and s["voll"].count("<mo>=</mo>") == 3


def test_ueber_den_server(c):
    nr = neu(c, "Blatt")
    text = "# Lasche\nF = 12,5 kN\nb = 40 mm\nt = 8 mm\nd = 13 mm\nA = (b - d)*t\nsigma = F/A -> MPa\nsigma <= Re/S  # Restquerschnitt"
    id = c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Lasche", "blatt": text}}).json()["id"]
    r = next(x for x in c.get(f"/api/teile/{nr}").json()["rechnungen"] if x["id"] == id)
    assert [x["art"] for x in r["reihen"]][:3] == ["text", "eingabe", "eingabe"] and r["reihen"][1]["einheit"] == "kN"
    assert next(s for s in r["schritte"] if s["id"] == "sigma")["wert"] == pytest.approx(12500 / 216)
    u = c.get(f"/api/teile/{nr}").json()["urteil"]
    assert any(p["ziel"] == id for p in u["punkte"])
    # Mindestbreite suchen, dann ins Blatt schreiben (macht die Oberfläche) und neu rechnen
    a = c.post(f"/api/teile/{nr}/rechnungen/{id}/loesen", json={"groesse": "b", "ziel": "auslastung", "soll": 1}).json()
    assert a["wert"] == pytest.approx(13 + 12500 / 8 / (235 / 1.5), rel=1e-6) and a["richtung"] == "mindestens"
    # Fehlerhafte Zeile: Speichern geht, die Berechnung meldet die Zeile
    neu_text = text + "\nx = F + b"
    p = c.put(f"/api/teile/{nr}/rechnungen/{id}", json={"name": "Lasche", "blatt": neu_text}).json()
    assert p["rechnung"]["fehler"].startswith("Zeile 9:") and p["rechnung"]["blatt"] == neu_text
    # Stand sichern, ändern, wiederherstellen: das Blatt kommt zurück
    h = c.post(f"/api/teile/{nr}/historie", json={"notiz": "vorher"}).json()["id"]
    c.put(f"/api/teile/{nr}/rechnungen/{id}", json={"name": "Lasche", "blatt": "F = 1 N"})
    eintrag = c.get(f"/api/historie/{h}").json()
    assert eintrag["rechnungen"][0]["blatt"] == neu_text
    assert c.post(f"/api/historie/{h}/wiederherstellen").status_code == 200
    r = c.get(f"/api/teile/{nr}").json()["rechnungen"]
    assert len(r) == 1 and r[0]["blatt"] == neu_text and r[0]["vorlage"] == "blatt"
    # zu lang wird abgewiesen
    assert c.put(f"/api/teile/{nr}/rechnungen/{r[0]['id']}", json={"name": "x", "blatt": "x" * 20001}).status_code == 422


def test_im_bericht(c, eigener_ordner):
    nr = neu(c, "Blatt im Bericht")
    c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Lasche", "notiz": "geprüft",
           "blatt": "# Restquerschnitt\nF = 12,5 kN\nA = 216 mm²  # Fläche\nsigma = F/A -> MPa\nsigma <= Re/S  # Zug\nx = F + A"}})
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "Blatt"}).status_code == 200
    _, t = lesen(next(eigener_ordner.glob("*/*/*.pdf")))
    t = t.replace("\u202f", " ")
    for wort in ("Restquerschnitt", "F = 12,5 kN", "A = 216 mm² Fläche", "σ = F / A = 12,5 kN / 216 mm² = 57,87 MPa", "Re = 235 MPa aus Werkstoff", "Passt Zug:", "Zeile 6:", "Notiz: geprüft"):
        assert wort in t, (wort, t[t.find("Lasche"):t.find("Lasche") + 600])


def test_varianten():
    text = "F = 12,5 kN\nb = 30; 40; 50 mm\nt = 8 mm\nA = (b - 13 mm)*t\nsigma = F/A -> MPa\nsigma <= Re/S  # Zug\nF >= 10 kN"
    v, reihen = blatt.vorlage(text, K)
    assert next(r for r in reihen if r["art"] == "eingabe" and r["id"] == "b")["varianten"] == [30, 40, 50]
    w = blatt.varianten(v, {}, {}, K)
    assert w["werte"] == [30, 40, 50] and [z["id"] for z in w["zeilen"]] == ["A", "sigma"]
    for i, b in enumerate((30, 40, 50)):
        assert w["zeilen"][1]["werte"][i] == pytest.approx(12500 / ((b - 13) * 8))
        assert w["nachweise"][0]["auslastung"][i] == pytest.approx(12500 / ((b - 13) * 8) / (235 / 1.5))
        assert w["gesamt"][i] == pytest.approx(max(12500 / ((b - 13) * 8) / (235 / 1.5), 10 / 12.5))
    assert rechne(text)[0]["sigma"] == pytest.approx(12500 / (17 * 8))  # oben gilt der erste Wert
    assert blatt.vorlage("b = 1; 2 m; 30 cm", K)[0]["eingaben"][0]["varianten"] == pytest.approx([1, 200, 30])  # ohne Einheit gilt die letzte
    assert blatt.vorlage("b = 1; 2 m -> mm", K)[0]["eingaben"][0]["varianten"] == pytest.approx([1, 2000])
    assert blatt.varianten(blatt.vorlage("b = 3 mm", K)[0], {}, {}, K) is None


@pytest.mark.parametrize("zeilen,teil", [
    ("a = 1; 2 mm\nb = 3; 4 mm", "Nur eine Größe"),
    ("a = 1; 2 mm; 3 N", "passt nicht zu"),
    ("a = 1; x; 3 mm", "Mehrere Werte so schreiben"),
    ("a = " + "; ".join(["1"] * 13) + " mm", "Höchstens 12"),
])
def test_varianten_fehler(zeilen, teil):
    assert any(teil in f for f in fehler(zeilen)), fehler(zeilen)


def test_varianten_im_bericht(c, eigener_ordner):
    nr = neu(c, "Varianten")
    id = c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Breite", "blatt": "F = 12,5 kN\nb = 30; 40 mm\nA = (b - 13 mm)*8 mm\nsigma = F/A -> MPa\nsigma <= Re/S"}}).json()["id"]
    r = next(x for x in c.get(f"/api/teile/{nr}").json()["rechnungen"] if x["id"] == id)
    assert r["varianten"]["werte"] == [30, 40]
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "V"}).status_code == 200
    _, t = lesen(next(eigener_ordner.glob("*/*/*.pdf")))
    t = t.replace("\u202f", " ")
    assert "Varianten von b" in t and "b = 30; 40 mm" in t and "91,91 MPa" in t and "57,87 MPa" in t, t[t.find("Breite"):][:500]


@pytest.mark.parametrize("vid", [v["id"] for v in __import__("vorlagen").V])
def test_jede_vorlage_als_blatt(vid):
    """Gegenprobe: jede Vorlage als Rechenblatt geschrieben ergibt dieselben Werte und dieselbe Auslastung."""
    from vorlagen import V
    v = next(x for x in V if x["id"] == vid)
    for auswahl in [{}] + [{a["id"]: o} for a in v.get("auswahl", []) for o in a["optionen"]]:
        e = F.rechnen(v, {}, auswahl, K, bilder=False)
        text = blatt.aus_vorlage(v, e)
        bv, reihen = blatt.vorlage(text, K)
        e2 = F.rechnen(bv, {}, {}, K, bilder=False)
        if e["fehlt"]:  # was der Vorlage fehlt, fehlt auch dem Blatt
            assert any(r["art"] == "fehler" for r in reihen) or e2["fehlt"]
            continue
        assert not [r for r in reihen if r["art"] == "fehler"], (auswahl, reihen)
        b = {s["id"]: s["wert"] for s in e2["schritte"]}
        for s in e["schritte"]:
            if s["wert"] is not None:
                assert b[s["id"]] == pytest.approx(s["wert"], rel=1e-9, abs=1e-12), (auswahl, s["id"])
        assert (e2["auslastung"] is None) == (e["auslastung"] is None)
        if e["auslastung"] is not None:
            assert e2["auslastung"] == pytest.approx(e["auslastung"], rel=1e-9)


def test_als_blatt_ueber_den_server(c):
    nr = neu(c, "Umwandeln")
    id = c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "zugstab", "daten": {"name": "Zug", "werte": {"F": 12000}}}).json()["id"]
    neu_id = c.post(f"/api/teile/{nr}/rechnungen/{id}/alsblatt").json()["id"]
    r = {x["id"]: x for x in c.get(f"/api/teile/{nr}").json()["rechnungen"]}
    assert r[neu_id]["vorlage"] == "blatt" and r[neu_id]["name"] == "Zug (Blatt)" and "F = 12000 N" in r[neu_id]["blatt"]
    assert r[neu_id]["auslastung"] == pytest.approx(r[id]["auslastung"], rel=1e-9)
    assert c.post(f"/api/teile/{nr}/rechnungen/{neu_id}/alsblatt").status_code == 422
    en = c.post(f"/api/teile/{nr}/rechnungen/{id}/alsblatt?sprache=en").json()["id"]
    r = next(x for x in c.get(f"/api/teile/{nr}").json()["rechnungen"] if x["id"] == en)
    assert r["name"] == "Zug (sheet)" and "# Tension or compression" in r["blatt"] and "# Stress" in r["blatt"], r["blatt"]


# Tabellenwerte nach EN 10365 (Querschnittsfläche in cm², Trägheitsmoment in cm⁴, Widerstandsmoment in cm³)
PROFILTAFEL = [("IPE", 80, 7.64, 80.14, 20.0), ("IPE", 200, 28.48, 1943, 194.3), ("IPE", 300, 53.81, 8356, 557.1), ("IPE", 400, 84.46, 23130, 1156),
               ("IPE", 600, 156.0, 92080, 3069), ("HEA", 100, 21.24, 349.2, 72.76), ("HEA", 200, 53.83, 3692, 388.6), ("HEA", 300, 112.5, 18260, 1260),
               ("HEA", 500, 197.5, 86970, 3550), ("HEB", 100, 26.04, 449.5, 89.91), ("HEB", 200, 78.08, 5696, 569.6), ("HEB", 300, 149.1, 25170, 1678),
               ("HEB", 500, 238.6, 107200, 4287)]


@pytest.mark.parametrize("reihe,n,A,Iy,Wy", PROFILTAFEL)
def test_profile_gegen_tabelle(reihe, n, A, Iy, Wy):
    w, e, _ = rechne(f"A = {reihe}_A({n}) -> cm²\nI = {reihe}_Iy({n}) -> cm⁴\nW = {reihe}_Wy({n}) -> cm³\nm = {reihe}_m({n})")
    assert e["fehler"] is None
    assert w["A"] == pytest.approx(A, rel=0.002) and w["I"] == pytest.approx(Iy, rel=0.004) and w["W"] == pytest.approx(Wy, rel=0.004)
    assert w["m"] == pytest.approx(A * 0.785, rel=0.002)  # kg/m = cm² · 0,785


def test_profile_anzeige_und_fehler():
    _, e, _ = rechne("M = 20 kNm\nsigma = M/IPE_Wy(200) -> MPa")
    assert e["schritte"][0]["zeile"].replace("\u202f", " ") == "σ = M / Wy(IPE 200) = 20 kNm / Wy(IPE 200) = <b>102,9 MPa</b>"
    assert "IPE 210 gibt es nicht" in fehler("x = IPE_Iy(210)")[0]
    assert "gibt es nicht" in fehler("x = HEB_A(200 mm)")[0]


def test_diagramm():
    text = "F = 12,5 kN\nb = 40 mm\nA = (b - 13 mm)*8 mm\nsigma = F/A -> MPa\ndiagramm(sigma; b; 20 mm; 6 cm)  # Spannung über Breite"
    v, reihen = blatt.vorlage(text, K)
    d = next(r for r in blatt.diagramme(v, reihen, {}, {}, K) if r["art"] == "diagramm")
    assert d["von"] == 20 and d["bis"] == 60 and len(d["xs"]) == 41 and d["einheit_y"] == "MPa" and d["name"] == "Spannung über Breite"
    for x, y in zip(d["xs"], d["ys"]):
        assert y == pytest.approx(12500 / ((x - 13) * 8))
    assert rechne(text)[0]["sigma"] == pytest.approx(12500 / 216)  # das Blatt selbst bleibt beim eingetragenen Wert


@pytest.mark.parametrize("zeile,teil", [
    ("diagramm(sigma; b; 20 mm)", "Diagramm so schreiben"),
    ("diagramm(sigma; A; 1 mm²; 2 mm²)", "keine Eingabe"),
    ("diagramm(z; b; 1 mm; 2 mm)", "noch nicht festgelegt"),
    ("diagramm(sigma; b; 1 N; 2 N)", "Einheit von b"),
    ("diagramm(sigma; b; 5 mm; 5 mm)", "verschieden"),
])
def test_diagramm_fehler(zeile, teil):
    f = fehler(f"F = 1 kN\nb = 40 mm\nA = b*2 mm\nsigma = F/A\n{zeile}")
    assert len(f) == 1 and teil in f[0], f


def test_diagramm_im_bericht(c, eigener_ordner):
    nr = neu(c, "Diagramm")
    c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Kurve", "blatt": "F = 1 kN\nb = 40 mm\nsigma = F/(b*2 mm) -> MPa\ndiagramm(sigma; b; 10 mm; 50 mm)  # Verlauf"}})
    r = c.get(f"/api/teile/{nr}").json()["rechnungen"][0]
    assert next(z for z in r["reihen"] if z["art"] == "diagramm")["ys"][0] == pytest.approx(50)
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "D"}).status_code == 200
    _, t = lesen(next(eigener_ordner.glob("*/*/*.pdf")))
    assert "Verlauf" in t and "b in mm" in t


def test_nur_auswerten():
    w, e, reihen = rechne("F = 12,5 kN\nA = 216 mm²\n= F/A -> MPa\nF/A =\nWert_3 = 5 mm\n= Wert_3*2")
    assert not [r for r in reihen if r["art"] == "fehler"]
    werte = [s for s in e["schritte"] if s.get("versteckt")]
    assert [round(s["wert"], 3) for s in werte] == [57.87, 57.87, 10.0] and werte[0]["einheit"] == "MPa"
    assert werte[0]["zeile"].replace("\u202f", " ") == "F / A = 12,5 kN / 216 mm² = <b>57,87 MPa</b>" and "<mi>W__" not in werte[0]["voll"]
    assert "Hinter = fehlt" in fehler("=")[0]


def startblaetter():
    import re
    js = (Path(__file__).parents[1] / "app" / "static" / "rechner.js").read_text()
    block = js[js.index("const STARTBLAETTER"):js.index("const BEISPIEL")]
    return [(n, b.encode().decode("unicode_escape").encode("latin-1").decode("utf-8")) for n, b in re.findall(r"\['([^']+)', '((?:[^'\\]|\\.)*)'\]", block)]


def test_startblaetter_rechnen():
    """Die Rechenblätter zum Anfangen (deutsch und englisch) rechnen ohne Fehler und mit Nachweis."""
    liste = startblaetter()
    assert len(liste) == 8
    for name, text in liste:
        w, e, reihen = rechne(text)
        assert not [r for r in reihen if r["art"] == "fehler"], (name, [r for r in reihen if r["art"] == "fehler"])
        assert e["fehler"] is None and e["fehlt"] == {} and e["nachweise"] and all(n["auslastung"] is not None for n in e["nachweise"]), name
    # deutsch und englisch rechnen gleich
    de, en = liste[:4], liste[4:]
    for (n1, t1), (n2, t2) in zip(de, en):
        assert rechne(t1)[1]["auslastung"] == pytest.approx(rechne(t2)[1]["auslastung"]), (n1, n2)
    # Träger IPE 160, F = 8 kN, L = 2 m: M = 4 kNm, sigma = 4e6/108,7e3, f = F L³/(48 E I)
    w = rechne(liste[1][1])[0]
    assert w["sigma"] == pytest.approx(4e6 / 108.7e3, rel=0.003) and w["f"] == pytest.approx(8000 * 2000**3 / (48 * 210000 * 869.3e4), rel=0.003)
