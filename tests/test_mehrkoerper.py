"""Baugruppenmodell, Stufen 2 und 3: Werkstoff je Körper und Kontakt mit Reibung an den Fugen.

Prüfling: zwei aufeinanderliegende Balken 100 × 20 × 10 mm, links eingespannt, oben 2000 N nach unten.
Fest verbunden wirken sie wie ein Balken mit 20 mm Höhe. Mit Kontakt rutschen sie aufeinander: Jeder trägt die Hälfte,
die Biegespannung verdoppelt sich ungefähr, die Durchbiegung wird rund viermal so groß.
"""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
from test_web import c  # noqa: E402,F401


@pytest.fixture(scope="module")
def modell(c, tmp_path_factory):
    import gmsh
    pfad = tmp_path_factory.mktemp("step") / "zwei.step"
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("zwei")
    gmsh.model.occ.addBox(0, 0, 0, 100, 20, 10)
    gmsh.model.occ.addBox(0, 0, 10, 100, 20, 10)
    gmsh.model.occ.synchronize()
    gmsh.write(str(pfad))
    gmsh.finalize()
    nr = c.post("/api/teile", files={"datei": ("zwei.step", pfad.read_bytes())}).json()["id"]
    t = c.get(f"/api/teile/{nr}").json()
    a = t["anzeige"]
    stirn = [f["nr"] for f in a["flaechen"] if f["art"] == "ebene" and f["normale"][0] < -0.99]
    oben = [f["nr"] for f in a["flaechen"] if f["art"] == "ebene" and f["normale"][2] > 0.99]
    fall = t["fall"] | {"feinheit": "schnell", "lager": [{"art": "fest", "flaechen": stirn, "axial": True}],
                        "lasten": [{"art": "kraft", "flaechen": oben, "richtung": [0, 0, -1], "kraft_N": 2000}]}
    return nr, a, fall


def rechne(c, nr, fall):
    assert c.post(f"/api/teile/{nr}/rechnen", json=fall).status_code == 200
    while (s := c.get(f"/api/teile/{nr}/stand").json())["laeuft"]:
        time.sleep(0.2)
    assert not s.get("fehler"), s.get("fehler")
    return c.get(f"/api/teile/{nr}").json()["ergebnis"]


def test_koerper_und_fugen_erkannt(modell):
    _, a, _ = modell
    assert a["koerper"] == 2 and [k["name"] for k in a["koerper_liste"]] == ["Körper 1", "Körper 2"]
    assert [k["volumen"] for k in a["koerper_liste"]] == pytest.approx([20000, 20000])
    assert len(a["fugen"]) == 1 and a["fugen"][0]["paar"] == "1-2" and a["fugen"][0]["flaeche"] == pytest.approx(2000)


def test_werkstoff_je_koerper(c, modell):
    nr, a, fall = modell
    stahl = rechne(c, nr, fall)
    assert stahl["masse_kg"] == pytest.approx(0.314, rel=0.01) and stahl["lastsumme"][2] == pytest.approx(-2000)
    alu = rechne(c, nr, fall | {"koerper": {"2": "EN AW-6082 T651"}})
    assert alu["masse_kg"] == pytest.approx(0.157 + 0.054, rel=0.02)
    assert alu["verformung"] > 1.3 * stahl["verformung"] and alu["sicherheit"] < stahl["sicherheit"]  # weicher und schwächer
    assert c.get(f"/api/teile/{nr}").json()["masse_kg"] == pytest.approx(alu["masse_kg"], rel=0.01)
    assert c.post(f"/api/teile/{nr}/rechnen", json=fall | {"koerper": {"2": "Gibt es nicht"}}).status_code == 422


def test_kontakt_mit_reibung(c, modell):
    nr, a, fall = modell
    fest = rechne(c, nr, fall)
    rutscht = rechne(c, nr, fall | {"fugen": {"1-2": {"art": "kontakt", "mu": 0.2}}})
    assert rutscht["kontakt"] and not fest["kontakt"]
    assert 3 < rutscht["verformung"] / fest["verformung"] < 4.5
    assert 1.6 < rutscht["spannung"] / fest["spannung"] < 2.6
    assert rutscht["auflager"][0][2] == pytest.approx(2000, rel=0.01)
    # Dynamik rechnet Kontakt noch nicht: klare Absage statt falschem Ergebnis
    r = c.post(f"/api/teile/{nr}/dynamik", json=fall | {"fugen": {"1-2": {"art": "kontakt", "mu": 0.2}}})
    assert r.status_code == 422 and "fest verbunden" in r.json()["detail"]


@pytest.mark.parametrize("falsch", [{"fugen": {"1-2": {"art": "kontakt", "mu": 0}}}, {"fugen": {"a-b": {"art": "fest"}}}, {"koerper": {"x": "S235JR"}}, {"fugen": {"1-2": {"art": "lose"}}}])
def test_ungueltig(c, modell, falsch):
    nr, _, fall = modell
    assert c.put(f"/api/teile/{nr}/fall", json=fall | falsch).status_code == 422
