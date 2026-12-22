"""Baugruppen, Stufe 1: Stückliste aus Konstruktionen, gemeinsames Urteil, Gewicht, DFMEA, Historie und Bericht."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import ablage  # noqa: E402
from test_ablage import lesen  # noqa: E402
from test_web import c, dazu, neu, warte  # noqa: E402,F401


@pytest.fixture
def eigener_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(ablage, "ORDNER", tmp_path / "ablage")
    (tmp_path / "ablage").mkdir()
    return tmp_path / "ablage"


def bg(c, name="Vorrichtung", glieder=()):
    return c.post("/api/baugruppen", json={"name": name, "glieder": [{"teil": t, "anzahl": n} for t, n in glieder]}).json()["id"]


def test_urteil_und_stueckliste(c):
    gut, schlecht = neu(c, "Stütze"), neu(c, "Lasche")
    dazu(c, gut, "zugstab", F=1000)
    dazu(c, schlecht, "halteblech", F=5000, f_zul=5)
    b = bg(c)
    t = c.get(f"/api/teile/{b}").json()
    assert t["art"] == "baugruppe" and t["glieder"] == [] and t["urteil"]["stand"] == "leer" and "noch keine Teile" in t["urteil"]["luecken"][0]
    assert next(x for x in c.get("/api/start").json()["teile"] if x["id"] == b)["art"] == "baugruppe"
    r = c.put(f"/api/teile/{b}/glieder", json={"glieder": [{"teil": gut, "anzahl": 4}]}).json()
    assert r["urteil"]["stand"] == "passt" and r["glieder"][0]["name"] == "Stütze" and r["glieder"][0]["anzahl"] == 4
    p = r["urteil"]["punkte"][0]
    assert p["name"] == "Stütze (4×)" and p["ziel"] == f"teil:{gut}" and p["auslastung"] < 1
    r = c.put(f"/api/teile/{b}/glieder", json={"glieder": [{"teil": gut, "anzahl": 4}, {"teil": schlecht}, {"teil": schlecht}]}).json()
    assert r["urteil"]["stand"] == "nicht" and r["urteil"]["massgebend"]["name"] == "Lasche (2×)"  # doppelt genannt zählt zusammen
    assert c.get(f"/api/teile/{gut}").json()["in"] == [{"id": b, "name": "Vorrichtung"}]
    # eigene Verbindungsrechnung der Baugruppe
    dazu(c, b, "schraube")
    assert any(p["ziel"] != f"teil:{gut}" and not str(p["ziel"]).startswith("teil:") for p in c.get(f"/api/teile/{b}").json()["urteil"]["punkte"])
    log = [e for e in c.get("/api/protokoll").json()["eintraege"] if e["teil"] == b and e["art"] == "baugruppe"]
    assert {e["aktion"] for e in log} == {"angelegt", "geaendert"} and any("Stütze dazu" in e["inhalt"] for e in log)


def test_kreis_und_fehler(c):
    a, x = neu(c, "Teil A"), neu(c, "Teil X")
    oben = bg(c, "Oben", [(a, 1)])
    unten = bg(c, "Unten", [(oben, 2)])
    assert c.put(f"/api/teile/{oben}/glieder", json={"glieder": [{"teil": unten}]}).status_code == 422
    assert c.put(f"/api/teile/{oben}/glieder", json={"glieder": [{"teil": oben}]}).status_code == 422
    assert c.put(f"/api/teile/{a}/glieder", json={"glieder": [{"teil": x}]}).status_code == 409  # keine Baugruppe
    assert c.put(f"/api/teile/{oben}/glieder", json={"glieder": [{"teil": "0" * 32}]}).status_code == 404
    assert c.put(f"/api/teile/{oben}/glieder", json={"glieder": [{"teil": a, "anzahl": 0}]}).status_code == 422
    # verschachtelt: das Urteil reicht durch
    dazu(c, a, "halteblech", F=5000, f_zul=5)
    assert c.get(f"/api/teile/{unten}").json()["urteil"]["stand"] == "nicht"
    # Löschen eines Teils nimmt es aus der Baugruppe
    c.delete(f"/api/teile/{a}")
    assert c.get(f"/api/teile/{oben}").json()["glieder"] == []
    assert any(e["inhalt"] == "Teil A entfernt, weil gelöscht" for e in c.get("/api/protokoll").json()["eintraege"] if e["teil"] == oben)


def test_gewicht(c):
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    m = c.get(f"/api/teile/{nr}").json()["masse_kg"]
    assert 0.3 < m < 3
    b = bg(c, "Gewicht", [(nr, 3)])
    assert c.get(f"/api/teile/{b}").json()["masse_kg"] == pytest.approx(3 * m)
    ohne = neu(c, "Ohne Modell")
    c.put(f"/api/teile/{b}/glieder", json={"glieder": [{"teil": nr, "anzahl": 3}, {"teil": ohne}]})
    assert c.get(f"/api/teile/{b}").json()["masse_kg"] is None


def test_dfmea_der_baugruppe(c):
    t = neu(c, "Lasche")
    dazu(c, t, "halteblech", F=5000, f_zul=5)
    b = bg(c, "Mit DFMEA", [(t, 1)])
    dazu(c, b, "knicken")
    d = c.get(f"/api/teile/{b}/dfmea").json()
    fremd = [z for z in d["zeilen"] if z.get("fremd")]
    eigen = [z for z in d["zeilen"] if not z.get("fremd")]
    assert fremd and all(z["element"].startswith("Lasche: ") and z["ziel"] == f"teil:{t}" for z in fremd)
    assert any(z["fehlerart"] == "Ausknicken" for z in eigen)
    assert any(m["merkmal"].startswith("Lasche: Blechdicke") for m in d["merkmale"])
    # Bewertung im Teil erscheint in der Baugruppe
    s = next(z["schluessel"] for z in c.get(f"/api/teile/{t}/dfmea").json()["zeilen"] if z["fehlerart"].startswith("Bleibende"))
    c.put(f"/api/teile/{t}/dfmea", json={"zeilen": {s: {"B": 1}}})
    z = next(z for z in c.get(f"/api/teile/{b}/dfmea").json()["zeilen"] if z.get("fremd") and z["fehlerart"].startswith("Bleibende"))
    assert z["B"] == 1 and z["B_eigen"] and z["ap"] == "L"
    assert d["zahlen"]["H"] + d["zahlen"]["M"] + d["zahlen"]["L"] == len(d["zeilen"])


def test_historie_und_bericht(c, eigener_ordner):
    t1, t2 = neu(c, "Platte"), neu(c, "Winkel")
    dazu(c, t1, "zugstab", F=1000)
    b = bg(c, "Gestell", [(t1, 2)])
    h = c.post(f"/api/teile/{b}/historie", json={"notiz": "zwei Platten"}).json()["id"]
    c.put(f"/api/teile/{b}/glieder", json={"glieder": [{"teil": t2}]})
    c.post(f"/api/historie/{h}/wiederherstellen")
    assert [(g["teil"], g["anzahl"]) for g in c.get(f"/api/teile/{b}").json()["glieder"]] == [(t1, 2)]
    c.post(f"/api/teile/{b}/bericht", json={"titel": "Gestell"})
    _, t = lesen(next(eigener_ordner.glob("*/*/Bericht Gestell.pdf")))
    assert "Teile der Baugruppe" in t and "Platte" in t and "Passt" in t
    # Teile, die es nicht mehr gibt, kommen beim Wiederherstellen nicht zurück
    c.delete(f"/api/teile/{t1}")
    c.post(f"/api/historie/{h}/wiederherstellen")
    assert c.get(f"/api/teile/{b}").json()["glieder"] == []
