"""Historie, Ablageordner und PDF-Bericht."""
import base64
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import ablage  # noqa: E402
import formel as F  # noqa: E402
from test_web import c, dazu, neu, warte  # noqa: E402,F401


@pytest.fixture(autouse=True)
def eigener_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(ablage, "ORDNER", tmp_path / "ablage")
    (tmp_path / "ablage").mkdir()
    return tmp_path / "ablage"


def foto(farbe="navy", groesse=(800, 540)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", groesse, farbe).save(b, "JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def lesen(pdf):
    import pypdfium2
    d = pypdfium2.PdfDocument(pdf)
    return len(d), " ".join(" ".join(s.get_textpage().get_text_bounded().split()) for s in d)


@pytest.mark.parametrize("name,soll", [("Halter A/B: 3", "Halter A B 3"), ("../../etc/passwd", "etc passwd"), ("..", "Ohne Namen"), ("CON", "Ohne Namen"), ("Prüfflansch Ø80", "Prüfflansch Ø80"), ("a" * 99, "a" * 60)])
def test_dateiname(name, soll):
    assert ablage.dateiname(name) == soll


def test_bericht_vollstaendig(c, eigener_ordner):
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    lies = lambda: c.get(f"/api/teile/{nr}").json()
    fall = lies()["fall"] | {"feinheit": "schnell"}
    fall["lasten"][0]["verlauf"] = "wechselnd"
    fall["dynamik"] |= {"drehzahl": 3000, "zaehne": 4, "moden": 4}
    for weg in ("rechnen", "dynamik"):
        c.post(f"/api/teile/{nr}/{weg}", json=fall)
        s = warte(c, nr)
        assert s["fehler"] is None and s["eintrag"]
    dazu(c, nr, "halteblech", F=800)
    c.put(f"/api/teile/{nr}/name", json={"name": "Halter <b>/Neu"})
    r = c.post(f"/api/teile/{nr}/bericht", json={"titel": "Mein Bericht & mehr", "bearbeiter": "M. <Muster>", "bemerkung": "Zeile 1\nZeile 2", "bilder": {k: foto() for k in ("modell", "statik", "statik_hinten", "form", "dauer")}})
    assert r.status_code == 200, r.text
    ordner = next((eigener_ordner / "Halter b Neu").iterdir())
    assert sorted(x.name for x in ordner.iterdir()) == ["Bericht Mein Bericht & mehr.pdf", "Daten.json", "Modell.step"]
    seiten, t = lesen(next(ordner.glob("*.pdf")))
    assert seiten >= 4 and f"Seite {seiten} von {seiten}" in t
    k = lies()["ergebnis"]
    for wort in ("Mein Bericht & mehr", "M. <Muster>", "Halter <b>/Neu", "Nachweise im Überblick", "S235JR", "Auflagerkräfte", "Eigenfrequenzen", "Dauerfestigkeit", "Halteblech auf Biegung", "Annahmen und Grenzen", "Vorauslegung",
                 "Kerbwirkung am Innenradius (R8)", ablage.z(k["sicherheit"]), "2 500 N", "wechselnd"):
        assert wort in t.replace("\u202f", " "), wort
    assert json.loads((ordner / "Daten.json").read_text())["statik"]["sicherheit"] == k["sicherheit"]
    id = r.json()["id"]
    assert c.get(f"/api/historie/{id}/bericht.pdf").content[:4] == b"%PDF" and c.get(f"/api/historie/{id}/bild.jpg").status_code == 200
    # auch nach dem Löschen der Konstruktion nachlesbar
    c.delete(f"/api/teile/{nr}")
    h = [x for x in c.get("/api/historie").json()["eintraege"] if x["teil"] == nr]
    assert [x["art"] for x in h] == ["bericht", "dynamik", "statik"] and not h[0]["vorhanden"] and h[0]["bericht"]
    assert "Berechnung dazu: Halteblech auf Biegung" not in h[0]["aenderungen"] and any(x.startswith("Berechnung dazu") for x in h[0]["aenderungen"])
    assert c.get(f"/api/historie/{id}").json()["lasten"][0]["was"].startswith("Kraft")
    assert c.post(f"/api/historie/{id}/wiederherstellen").status_code == 404
    assert c.delete(f"/api/historie/{id}").status_code == 200 and c.get(f"/api/historie/{id}").status_code == 404 and ordner.exists()


DEUTSCH = r"[äöüÄÖÜß]|\b(?:und|oder|der|die|das|mit|nicht|ist|Seite|von(?! Mises)|bei|auf|Sicherheit|Spannung|Auslastung|Lager|Last|Kraft|Fläche|Flächen|Werkstoff|Nachweis|Quelle|Form|Stoß|Dauer|eigene|Zeit|Frequenz|fehlt|Grenze|Vorhanden|ungeprüft)\b"


def test_bericht_englisch(c, eigener_ordner):
    """Englischer Bericht: kein deutsches Wort außer Eingaben des Anwenders, Zahlen englisch."""
    import re
    from vorlagen import V
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    fall = c.get(f"/api/teile/{nr}").json()["fall"] | {"feinheit": "schnell"}
    fall["lasten"][0]["verlauf"] = "wechselnd"
    fall["dynamik"] |= {"drehzahl": 3000, "zaehne": 4, "moden": 4}
    for weg in ("rechnen", "dynamik"):
        c.post(f"/api/teile/{nr}/{weg}", json=fall)
        assert warte(c, nr)["fehler"] is None
    for v in V:
        dazu(c, nr, v["id"])
    c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Sheet", "blatt": "# Plate\nF = 12,5 kN\nA = 216 mm²\nsigma = F/A -> MPa\nsigma <= Re/S  # tension\nx = F + A"}})
    c.put(f"/api/teile/{nr}/name", json={"name": "Probe"})
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "Probe", "sprache": "en", "bilder": {k: foto() for k in ("modell", "statik", "form", "dauer")}}).status_code == 200
    seiten, t = lesen(next(eigener_ordner.glob("*/*/*.pdf")))
    t = t.replace("\u202f", " ")
    assert "Kräfteberechnung" not in t
    assert f"Page {seiten} of {seiten}" in t and "Assumptions and limits" in t and "2,500 N" in t
    assert "σ = F / A = 12.5 kN / 216 mm² = 57.87 MPa" in t and "Line 6:" in t, t[t.find("Sheet"):t.find("Sheet") + 400]
    reste = sorted({t[max(0, m.start() - 40):m.end() + 40] for m in re.finditer(DEUTSCH, t)})
    assert not reste, "\n".join(reste)
    assert not re.search(r"\d,\d{1,2}\b(?!\d)", t.replace(", ", " ")), "deutsches Dezimalkomma"


def test_bericht_ohne_modell_und_mit_luecken(c, eigener_ordner):
    import main
    from vorlagen import V
    nr = neu(c, "Nur gerechnet")
    for v in V:  # jede Vorlage muss sich drucken lassen, auch unvollständig
        dazu(c, nr, v["id"])
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "Alle"}).status_code == 200
    _, t = lesen(next(eigener_ordner.glob("*/*/*.pdf")))
    assert "Passt nicht" in t and "Es fehlt: Zugfestigkeit des Drahts" in t and all(v["name"] in t.replace("\u202f", " ") for v in V)
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "x", "bilder": {"modell": "data:image/jpeg;base64,AAAA"}}).status_code == 422
    assert c.post(f"/api/teile/{nr}/bericht", json={"titel": "x", "bilder": {"fremd": foto()}}).status_code == 422
    assert len(list(eigener_ordner.glob("*/*"))) == 1  # kein halber Ordner zurückgeblieben


def test_verlauf_und_wiederherstellen(c):
    nr = neu(c, "Verlauf")
    a = dazu(c, nr, "zugstab", F=1000)
    erst = c.post(f"/api/teile/{nr}/historie", json={"notiz": "Entwurf 1"}).json()["id"]
    fall = c.get(f"/api/teile/{nr}").json()["fall"]
    c.put(f"/api/teile/{nr}/fall", json=fall | {"werkstoff": "S355J2", "soll": 2})
    c.put(f"/api/teile/{nr}/rechnungen/{a}", json={"name": "Zug oder Druck neu", "werte": {"F": 5000}})
    c.post(f"/api/teile/{nr}/historie", json={})
    h = [x for x in c.get("/api/historie").json()["eintraege"] if x["teil"] == nr]
    assert h[1]["notiz"] == "Entwurf 1" and h[1]["aenderungen"] == []
    assert "Werkstoff: S235JR → S355J2" in h[0]["aenderungen"] and "Soll-Sicherheit: 1,5 → 2" in h[0]["aenderungen"] and "Berechnung dazu: Zug oder Druck neu" in h[0]["aenderungen"]
    c.put(f"/api/historie/{erst}", json={"notiz": "Entwurf eins"})
    assert c.post(f"/api/historie/{erst}/wiederherstellen").json() == {"teil": nr}
    t = c.get(f"/api/teile/{nr}").json()
    assert t["fall"]["werkstoff"] == "S235JR" and [(r["name"], r["werte"]["F"]) for r in t["rechnungen"]] == [("zugstab", 1000)]
    h = [x for x in c.get("/api/historie").json()["eintraege"] if x["teil"] == nr]
    assert h[0]["art"] == "vorher" and h[0]["werkstoff"] == "S355J2" and h[2]["notiz"] == "Entwurf eins"


def test_last_unterschiede():
    last = {"art": "kraft", "flaechen": [1], "richtung": [0, 0, -1], "achse": [0, 0, 1], "kraft_N": 100, "wo": "flaeche", "ort": [0, 0, 0], "fleck": 10, "druck_bar": 0, "moment_Nm": 0, "verlauf": "ruhend", "beschl_g": 1}
    s = lambda *l, **k: {"fall": {"werkstoff": "a", "dicke": 10, "soll": 1.5, "lager": [], "lasten": list(l), "dynamik": {}}, "rechnungen": [], "modell": None, "statik": None} | k
    u = ablage.unterschiede
    assert u(s(last), s(last)) == [] and u(s(last | {"kraft_N": 250}), s(last)) == ["Last 1: Kraft 100 N → Kraft 250 N"]
    assert u(s(last, last), s(last)) == ["Last 2 dazu: Kraft 100 N"] and u(s(last | {"verlauf": "wechselnd"}), s(last)) == ["Last 1: ruhend → wechselnd"]
    assert u(s(last | {"flaechen": [2]}), s(last)) == ["Last 1 (Kraft 100 N): Ort oder Richtung geändert"]
    assert u(s(statik={"sicherheit": 2.0}), s(statik={"sicherheit": 1.0})) == ["Sicherheit: 1 → 2"]
    assert ablage.richtung_text(last) == "−Z" and ablage.richtung_text(last | {"richtung": [1, 1, 0]}) == "1 / 1 / 0"


@pytest.mark.parametrize("f,soll", [("a/(b*c)", "a / (b · c)"), ("a/b*c", "a / b · c"), ("(a+b)^2", "(a + b)<super>2</super>"), ("a-(b-c)", "a − (b − c)"), ("wurzel(sigma_b^2+3*tau^2)", "√(σ<sub>b</sub><super>2</super> + 3 · τ<super>2</super>)"), ("a/b/c", "a / b / c"), ("a/(b/c)", "a / (b / c)"), ("16*e_mm", "16\u202fmm")])
def test_formelzeile(f, soll):
    assert F.zeile(f) == soll
