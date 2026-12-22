"""Große STEP-Baugruppen: werden in Einzelteile zerlegt, gleiche Teile zählen zusammen, die Baugruppe bekommt die Stückliste."""
import sys
from pathlib import Path

import gmsh
import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import kern  # noqa: E402
from test_web import c  # noqa: E402,F401


def test_teilname():
    assert kern.teilname("Shapes/100200_--/ISO 4762 M16 x 110:13/ISO 4762 - M16 x 110ISO") == "ISO 4762 - M16 x 110"
    assert kern.teilname("Shapes/100200_--/100200-1_--:1/100200-1_--") == "100200-1"
    assert kern.teilname("Shapes/A/Gruppe:1/Gruppe/GEH_0/GEH/Volumenkörper1") == "GEH"
    assert kern.teilname("Shapes/A/Glas 500x760:1/Glas 500x760/") == "Glas 500x760"
    assert kern.teilname("") == "" and kern.teilname("Shapes") == ""
    assert kern.teilname("Shapes/Open CASCADE STEP translator 8.0 1/2/Open CASCADE STEP translator 8.0 1.2") == ""


def step_mit_vielen_koerpern(ziel):
    """Platte, 40 gleiche Würfel und 6 gleiche Zylinder, alle getrennt: 47 Körper, 3 verschiedene Teile."""
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.addBox(0, 0, -20, 400, 100, 10)
    for i in range(40):
        gmsh.model.occ.addBox(10 * i, 0, 0, 8, 8, 8)
    for i in range(6):
        gmsh.model.occ.addCylinder(50 * i, 50, 0, 0, 0, 30, 5)
    gmsh.model.occ.synchronize()
    gmsh.write(str(ziel))
    gmsh.finalize()


def test_grosse_baugruppe_wird_zerlegt(c, tmp_path):
    step_mit_vielen_koerpern(tmp_path / "gestell.step")
    with open(tmp_path / "gestell.step", "rb") as f:
        r = c.post("/api/teile", files={"datei": ("Gestell.step", f)})
    assert r.status_code == 200, r.text
    aus = r.json()
    assert aus["zerlegt"]["koerper"] == 47 and aus["zerlegt"]["teile"] == 3 and aus["zerlegt"]["fehler"] == []
    b = c.get(f"/api/teile/{aus['id']}").json()
    assert b["art"] == "baugruppe" and b["name"] == "Gestell"
    anzahl = sorted(g["anzahl"] for g in b["glieder"])
    assert anzahl == [1, 6, 40]
    wuerfel = next(g for g in b["glieder"] if g["anzahl"] == 40)
    t = c.get(f"/api/teile/{wuerfel['teil']}").json()
    assert t["anzeige"] and abs(t["anzeige"]["volumen"] - 512) < 1 and t["in"] == [{"id": aus["id"], "name": "Gestell"}]
    # Gewicht: Platte + 40 Würfel + 6 Zylinder in S235 (7,85 kg/dm³)
    soll = (400 * 100 * 10 + 40 * 512 + 6 * 3.14159 * 25 * 30) * 7.85e-6
    assert abs(b["masse_kg"] - soll) / soll < 0.01
    # Gesamtansicht: jedes Exemplar an seinem Platz, Klickfläche = Teil der Stückliste
    a = b["ansicht"]
    assert a["dreiecke"] > 0 and {x["teil"] for x in a["teile"]} == {g["teil"] for g in b["glieder"]}
    assert abs(a["kasten"][0][0] + 5) < 1 and abs(a["kasten"][1][0] - 400) < 1 and abs(a["kasten"][1][2] - 30) < 1  # Zylinder ab x = -5, Platte bis 400, Zylinder bis z = 30
    roh = c.get(f"/api/teile/{aus['id']}/ansicht.bin").content
    fl = np.frombuffer(roh, np.uint32, count=a["felder"]["flaeche"][1], offset=a["felder"]["flaeche"][0])
    assert set(fl.tolist()) == {x["nr"] for x in a["teile"]}
    ecken = np.frombuffer(roh, np.float32, count=a["felder"]["ecken"][1], offset=a["felder"]["ecken"][0]).reshape(-1, 3)
    assert ((ecken[:, 2] > 0) & (ecken[:, 1] < 9)).sum() > 0 and ecken[:, 0].max() > 390  # Würfel bis x = 398 vorhanden
    # Die Teile stehen nur in ihrer Baugruppe, nicht einzeln in der Liste
    liste = c.get("/api/start").json()["teile"]
    assert not any(x["id"] == wuerfel["teil"] for x in liste)
    assert next(x for x in liste if x["id"] == aus["id"])["eigene"] == 3
    assert any("3 Teile aus 47 Körpern" in e["inhalt"] for e in c.get("/api/protokoll").json()["eintraege"])
    # Löschen nimmt die eingelesenen Teile mit
    assert c.delete(f"/api/teile/{aus['id']}").status_code == 200
    assert c.get(f"/api/teile/{wuerfel['teil']}").status_code == 404


def test_kleine_baugruppe_bleibt_ein_modell(c, tmp_path):
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.addBox(0, 0, 0, 50, 20, 10)
    gmsh.model.occ.addBox(50, 0, 0, 50, 20, 10)
    gmsh.model.occ.synchronize()
    gmsh.write(str(tmp_path / "zwei.step"))
    gmsh.finalize()
    with open(tmp_path / "zwei.step", "rb") as f:
        aus = c.post("/api/teile", files={"datei": ("zwei.step", f)}).json()
    assert "zerlegt" not in aus
    t = c.get(f"/api/teile/{aus['id']}").json()
    assert t["art"] == "teil" and t["anzeige"]["koerper"] == 2
    c.delete(f"/api/teile/{aus['id']}")
