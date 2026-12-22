"""DFMEA: Aufgabenpriorität, Vorschläge aus den Rechnungen, Eingaben des Anwenders, Historie und Bericht."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import ablage  # noqa: E402
import dfmea  # noqa: E402
from test_ablage import lesen  # noqa: E402
from test_web import c, dazu, neu  # noqa: E402,F401


@pytest.fixture
def eigener_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(ablage, "ORDNER", tmp_path / "ablage")
    (tmp_path / "ablage").mkdir()
    return tmp_path / "ablage"


# AIAG-VDA-Handbuch 2019, Tabelle der Aufgabenpriorität: Stichproben an allen Bandgrenzen
@pytest.mark.parametrize("b,a,e,soll", [
    (10, 10, 10, "H"), (9, 8, 1, "H"), (9, 6, 1, "H"), (9, 4, 1, "M"), (10, 5, 2, "H"), (9, 3, 7, "H"), (9, 2, 5, "M"), (9, 3, 4, "L"), (10, 1, 10, "L"),
    (8, 8, 1, "H"), (7, 6, 1, "M"), (7, 7, 2, "H"), (8, 5, 7, "H"), (7, 4, 5, "M"), (8, 4, 1, "M"), (7, 3, 7, "M"), (7, 2, 4, "L"), (8, 1, 10, "L"),
    (6, 8, 5, "H"), (4, 9, 4, "M"), (5, 10, 1, "M"), (6, 7, 7, "M"), (4, 6, 1, "L"), (5, 5, 7, "M"), (6, 4, 6, "L"), (6, 3, 10, "L"),
    (3, 8, 7, "M"), (2, 9, 5, "M"), (3, 10, 4, "L"), (3, 7, 10, "L"), (1, 10, 10, "L")])
def test_aufgabenprioritaet(b, a, e, soll):
    assert dfmea.ap(b, a, e) == soll


def test_auftreten_aus_auslastung():
    assert dfmea.auftreten(None)[0] == 8
    assert [dfmea.auftreten(x)[0] for x in (2, 1.2, 0.95, 0.8, 0.6, 0.2)] == [10, 9, 6, 4, 3, 2]
    a, grund = dfmea.auftreten(0.8, ["Werkstoffwerte sind ungeprüfte Richtwerte"])
    assert a == 5 and grund == ["Auslastung 80 %, mit Reserve.", "Werkstoffwerte sind ungeprüfte Richtwerte."]
    assert dfmea.auftreten(1.6, ["x", "y"])[0] == 10


def test_fehlerart():
    assert dfmea.fehlerart("Knicken")[0] == "Ausknicken"
    assert dfmea.fehlerart("Biegespannung")[2] == 8 and dfmea.fehlerart("Biegespannung", sproede=True)[0] == "Bruch"
    assert dfmea.fehlerart("Durchbiegung klein genug")[0] == "Zu große Durchbiegung"
    assert dfmea.fehlerart("Schub nach Gestaltänderungshypothese")[0] == "Bleibende Verformung, danach Bruch"
    assert dfmea.fehlerart("Etwas Eigenes")[0] == "Nachweis „Etwas Eigenes“ nicht erfüllt"


def zeilen(c, nr):
    return c.get(f"/api/teile/{nr}/dfmea").json()


def test_vorschlaege_aus_rechnung(c):
    nr = neu(c, "DFMEA")
    assert zeilen(c, nr)["zeilen"] == []
    id = dazu(c, nr, "halteblech", F=5000, f_zul=5)  # Biegespannung weit über der Grenze
    d = zeilen(c, nr)
    z = {x["fehlerart"]: x for x in d["zeilen"]}
    biege = z["Bleibende Verformung, danach Bruch"]
    assert biege["ziel"] == id and biege["A"] == 10 and biege["E"] == 5 and biege["B"] == 8 and biege["ap"] == "H" and not biege["B_eigen"]
    assert "Blechdicke zu klein (8 mm)" in biege["ursache"]
    assert z["Zu große Durchbiegung"]["B"] == 5
    m = next(m for m in d["merkmale"] if m["merkmal"].startswith("Blechdicke"))
    assert m["grenze"].startswith("mindestens") and m["klasse"] == "SC" and m["vorschlag"] == "SC"
    kraft = next(m for m in d["merkmale"] if m["merkmal"].startswith("Kraft"))
    assert kraft["annahme"] and kraft["klasse"] == ""
    # Grenze stimmt mit der Mindeststärke der Rechnung überein
    mindest = c.get(f"/api/teile/{nr}/rechnungen/{id}/mindest").json()["mindest"]
    assert m["grenze"] == f"mindestens {dfmea._z(mindest['wert'])} mm"
    assert d["zahlen"]["H"] >= 1 and d["zahlen"]["offen_b"] == len(d["zeilen"])


def test_eingaben_des_anwenders(c):
    nr = neu(c, "DFMEA Eingaben")
    dazu(c, nr, "halteblech", F=5000, f_zul=5)
    d = zeilen(c, nr)
    s = next(x["schluessel"] for x in d["zeilen"] if x["fehlerart"].startswith("Bleibende"))
    m = next(x["schluessel"] for x in d["merkmale"] if x["merkmal"].startswith("Blechdicke"))
    eingabe = {"kopf": {"funktion": "Sensor halten", "team": "Konstruktion"}, "zeilen": {s: {"B": 3, "E": 2, "massnahme": "Rippe setzen", "wer": "MK", "bis": "2027-01-15"}},
               "merkmale": {m: "-"}, "eigene": [{"schluessel": "eigen:abcd1234", "element": "Lack", "fehlerart": "Korrosion", "B": 6, "A": 5, "E": 7}],
               "eigene_merkmale": [{"schluessel": "eigen:merk1", "merkmal": "Bohrung Ø 10 H7", "wert": "10 mm", "grenze": "H7", "klasse": "CC"}]}
    d = c.put(f"/api/teile/{nr}/dfmea", json=eingabe).json()
    z = next(x for x in d["zeilen"] if x["schluessel"] == s)
    assert (z["B"], z["A"], z["E"], z["B_eigen"], z["A_eigen"], z["ap"]) == (3, 10, 2, True, False, "L")
    assert z["massnahme"] == "Rippe setzen" and z["texte"]["massnahme"] == "" and z["wer"] == "MK"
    eig = next(x for x in d["zeilen"] if x["schluessel"] == "eigen:abcd1234")
    assert eig["ap"] == "M" and eig["eigen"] and eig["fehlerart"] == "Korrosion"
    assert next(x for x in d["merkmale"] if x["schluessel"] == m)["klasse"] == ""
    assert next(x for x in d["merkmale"] if x["schluessel"] == "eigen:merk1")["klasse"] == "CC"
    assert d["eingaben"]["kopf"]["funktion"] == "Sensor halten"
    # zweimal dasselbe speichern: ein Protokolleintrag
    c.put(f"/api/teile/{nr}/dfmea", json=eingabe)
    log = [e for e in c.get("/api/protokoll").json()["eintraege"] if e["teil"] == nr and e["art"] == "dfmea"]
    assert len(log) == 1 and log[0]["aktion"] == "geaendert" and log[0]["anzahl"] == 1
    for falsch in ({"zeilen": {s: {"B": 11}}}, {"eigene": [{"schluessel": "x"}]}, {"zeilen": {s: {"bis": "morgen"}}}, {"kopf": {"anderes": "x"}}):
        assert c.put(f"/api/teile/{nr}/dfmea", json=falsch).status_code == 422
    c.delete(f"/api/teile/{nr}")
    assert c.get(f"/api/teile/{nr}/dfmea").status_code == 404
    import main
    assert not main.db("SELECT 1 FROM dfmea WHERE teil=?", nr)


def test_rechenblatt_und_luecken(c):
    nr = neu(c, "DFMEA Blatt")
    id = c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": "blatt", "daten": {"name": "Blatt", "blatt": "F = 1000 N\nA = 20 mm²\nsigma = F/A -> MPa\nsigma <= 80 MPa  # Zug"}}).json()["id"]
    d = zeilen(c, nr)
    z = next(x for x in d["zeilen"] if x["ziel"] == id)
    assert z["E"] == 6 and z["A"] == 3 and z["fehlerart"] == "Nachweis „Zug“ nicht erfüllt"  # 50 von 80 MPa
    assert "Fläche" not in z["ursache"] and "A zu klein (20 mm²)" not in z["ursache"]
    dazu(c, nr, "druckfeder")  # Zugfestigkeit fehlt: nicht nachgewiesen
    d = zeilen(c, nr)
    feder = [x for x in d["zeilen"] if x["element"] == "druckfeder"]
    assert feder and all(x["A"] == 8 and x["E"] == 9 for x in feder if x["auslastung"] is None)
    assert any(x["auslastung"] is None for x in feder) and all(x["E"] == 5 for x in feder if x["auslastung"] is not None)


def test_historie_und_wiederherstellen(c):
    nr = neu(c, "DFMEA Stand")
    dazu(c, nr, "halteblech", F=5000, f_zul=5)
    s = next(x["schluessel"] for x in zeilen(c, nr)["zeilen"] if x["fehlerart"].startswith("Bleibende"))
    c.put(f"/api/teile/{nr}/dfmea", json={"zeilen": {s: {"B": 4, "massnahme": "dicker"}}})
    h = c.post(f"/api/teile/{nr}/historie", json={"notiz": ""}).json()["id"]
    gesichert = c.get(f"/api/historie/{h}").json()["dfmea"]
    assert next(x for x in gesichert["zeilen"] if x["schluessel"] == s)["B"] == 4
    # Danach alles anders: Bewertung gelöscht, Rechnung weg
    c.put(f"/api/teile/{nr}/dfmea", json={})
    for r in c.get(f"/api/teile/{nr}").json()["rechnungen"]:
        c.delete(f"/api/teile/{nr}/rechnungen/{r['id']}")
    assert zeilen(c, nr)["zeilen"] == []
    dazu(c, neu(c, "Platzhalter"), "zugstab")  # belegt die frei gewordene Nummer
    c.post(f"/api/historie/{h}/wiederherstellen")
    d = zeilen(c, nr)
    z = next(x for x in d["zeilen"] if x["fehlerart"].startswith("Bleibende"))
    assert z["schluessel"] != s and z["B"] == 4 and z["massnahme"] == "dicker"  # neue Nummer der Rechnung, Bewertung zieht mit


def test_bericht_mit_dfmea(c, eigener_ordner):
    nr = neu(c, "DFMEA Bericht")
    dazu(c, nr, "knicken")
    c.put(f"/api/teile/{nr}/dfmea", json={"kopf": {"funktion": "Stütze trägt Last"}})
    c.post(f"/api/teile/{nr}/bericht", json={"titel": "Mit DFMEA"})
    _, t = lesen(next(eigener_ordner.glob("*/*/Bericht Mit DFMEA.pdf")))
    assert "DFMEA" in t and "Stütze trägt Last" in t and "Ausknicken" in t and "Besondere Merkmale" in t and "AIAG-VDA" in t
    c.post(f"/api/teile/{nr}/bericht", json={"titel": "Ohne DFMEA", "dfmea": False})
    _, t = lesen(next(eigener_ordner.glob("*/*/Bericht Ohne DFMEA.pdf")))
    assert "Ausknicken" not in t
