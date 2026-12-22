"""Rechenkern gegen Lehrbuchlösungen. Ablauf wie im Programm: STEP schreiben, laden, rechnen."""
import json
import math
import sys
from pathlib import Path

import gmsh
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import kern  # noqa: E402

STAHL = {"E": 210000, "nu": 0.3, "dichte": 7.85, "Re": 235, "Rm": 360}


@pytest.fixture(autouse=True)
def gmsh_leer():
    """Kein Test darf das Modell eines anderen erben, auch wenn der mit einer Meldung endet."""
    yield
    if gmsh.isInitialized():
        gmsh.finalize()


def baue(ordner, zeichnen):
    assert not gmsh.isInitialized()
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    zeichnen(gmsh.model.occ)
    gmsh.model.occ.synchronize()
    gmsh.write(str(ordner / "original.step"))
    gmsh.finalize()
    return kern.laden(ordner / "original.step", ordner)["flaechen"]


def suche(flaechen, **wie):
    """Flächennummern nach Art, Normale oder Radius."""
    def passt(f):
        return all(f["art"] == w if k == "art" else np.allclose(f.get(k, np.inf), w, atol=1e-3) for k, w in wie.items())
    treffer = [f["nr"] for f in flaechen if passt(f)]
    assert treffer, f"keine Fläche für {wie}"
    return treffer


def rechne(ordner, lager, lasten, werkstoff=STAHL, feinheit="schnell"):
    fall = {"werkstoff": werkstoff, "soll": 1.5, "feinheit": feinheit, "lager": lager, "lasten": lasten}
    kopf = kern.rechnen(ordner, fall)
    roh, felder = (ordner / "ergebnis.bin").read_bytes(), json.loads((ordner / "ergebnis.json").read_text())["felder"]
    kopf["f"] = {k: np.frombuffer(roh, np.uint32 if t == "u" else np.float32, n, ort) for k, (ort, n, t) in felder.items()}
    kopf["p"] = kopf["f"]["ecken"].reshape(-1, 3)
    kopf["w"] = kopf["f"]["weg"].reshape(-1, 3)
    return kopf


def balken(o):
    o.addBox(0, 0, 0, 200, 10, 20)


@pytest.fixture
def kragarm(tmp_path):
    return tmp_path, baue(tmp_path, balken)


def test_kragarm(kragarm):
    ordner, f = kragarm
    last, l, i = 500, 200, 10 * 20**3 / 12
    e = rechne(ordner, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}],
               [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": last}])
    schub = last * l / (5 / 6 * 210000 / 2.6 * 200)
    assert e["verformung"] == pytest.approx(last * l**3 / (3 * 210000 * i) + schub, rel=0.02)
    mitte = (abs(e["p"][:, 0] - 100) < 4) & (e["p"][:, 2] > 19.99)
    x = e["p"][mitte, 0]
    verhaeltnis = e["f"]["spannung"][mitte] / (last * (l - x) * 10 / i)
    assert verhaeltnis.mean() == pytest.approx(1, abs=0.05) and abs(verhaeltnis - 1).max() < 0.05
    assert np.allclose(e["lastsumme"], [0, 0, -last], atol=1e-3)
    assert np.allclose(e["auflager"], [[0, 0, last]], atol=0.5)


def test_volumen_fuer_den_schnitt(kragarm):
    """Das Schnittnetz füllt das Teil ganz aus und zeigt in der Mitte die neutrale Faser."""
    ordner, f = kragarm
    e = rechne(ordner, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}],
               [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": 500}])
    p, t = e["f"]["knoten"].reshape(-1, 3), e["f"]["tet"].reshape(-1, 4)
    a, b, c, d = (p[t[:, i]].astype(float) for i in range(4))
    assert np.abs(np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a)).sum() / 6 == pytest.approx(40000, rel=1e-4)
    innen = (abs(p[:, 0] - 100) < 20) & (abs(p[:, 2] - 10) < 1.5)
    assert innen.any() and e["f"]["kspannung"][innen].max() < 0.25 * 500 * 100 * 10 / EI * 210000


def test_zugstab_mit_bohrung(tmp_path):
    b, dm, t = 100, 20, 4
    def zeichnen(o):
        o.cut([(3, o.addBox(0, 0, 0, 300, b, t))], [(3, o.addCylinder(150, 50, -1, 0, 0, t + 2, dm / 2))])
    f = baue(tmp_path, zeichnen)
    e = rechne(tmp_path, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}],
               [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [1, 0, 0], "kraft_N": 20000}], feinheit="normal")
    soll = (2 + (1 - dm / b) ** 3) * 20000 / ((b - dm) * t)  # Heywood, bezogen auf den Restquerschnitt
    am_loch = np.hypot(e["p"][:, 0] - 150, e["p"][:, 1] - 50) < 10.01
    assert e["f"]["spannung"][am_loch].max() == pytest.approx(soll, rel=0.05)
    assert "Bohrung (Ø 20)" in e["stellen"][0]["ursache"]


def test_kreisplatte(tmp_path):
    r, t, bar = 100, 4, 2
    f = baue(tmp_path, lambda o: o.addCylinder(0, 0, 0, 0, 0, t, r))
    e = rechne(tmp_path, [{"art": "fest", "flaechen": suche(f, art="zapfen")}],
               [{"art": "druck", "flaechen": suche(f, normale=[0, 0, 1]), "druck_bar": bar}], feinheit="normal")
    steif = 210000 * t**3 / (12 * (1 - 0.3**2))
    assert e["verformung"] == pytest.approx(bar * 0.1 * r**4 / (64 * steif), rel=0.03)
    assert e["lastsumme"][2] == pytest.approx(-bar * 0.1 * math.pi * r**2, rel=0.001)


def test_rohr_innendruck_schraeg(tmp_path):
    """Viertelrohr, um 30 Grad gedreht: prüft auch gleitende Lager auf schrägen Flächen."""
    ri, ra, bar = 50, 80, 100
    def zeichnen(o):
        o.cut([(3, o.addCylinder(0, 0, 0, 0, 0, 40, ra, angle=math.pi / 2))], [(3, o.addCylinder(0, 0, -1, 0, 0, 42, ri))])
        o.synchronize()
        o.rotate(gmsh.model.getEntities(3), 0, 0, 0, 0, 0, 1, math.pi / 6)
    f = baue(tmp_path, zeichnen)
    c, s = math.cos(math.pi / 6), math.sin(math.pi / 6)
    glatt = suche(f, normale=[s, -c, 0]) + suche(f, normale=[-c, -s, 0]) + suche(f, normale=[0, 0, -1])
    e = rechne(tmp_path, [{"art": "gleitend", "flaechen": glatt}],
               [{"art": "druck", "flaechen": suche(f, radius=ri), "druck_bar": bar}], feinheit="normal")
    q = bar * 0.1
    tangential = q * (ra**2 + ri**2) / (ra**2 - ri**2)
    mises = math.sqrt(tangential**2 + q**2 + tangential * q)  # radial -q, axial 0
    innen = np.hypot(e["p"][:, 0], e["p"][:, 1]) < ri + 0.01
    assert e["f"]["spannung"][innen].mean() == pytest.approx(mises, rel=0.05)
    weg = np.linalg.norm(e["w"][innen], axis=1).mean()
    assert weg == pytest.approx(ri / 210000 * (tangential + 0.3 * q), rel=0.03)


EI = 210000 * 10 * 20**3 / 12


def einspannung(f):
    return [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}]


def punktkraft(ort, **k):
    return [{"art": "kraft", "wo": "punkt", "flaechen": [], "ort": ort, "fleck": 8, "richtung": [0, 0, -1], "kraft_N": 500} | k]


def test_kraft_an_koordinate(kragarm):
    """Kraft bei x = 120 auf der Oberseite. Durchbiegung am freien Ende nach Biegelinie."""
    ordner, f = kragarm
    a = 120
    e = rechne(ordner, einspannung(f), punktkraft([a, 5, 20], richtung="senkrecht"))
    ende = abs(e["p"][:, 0] - 200) < 1e-3
    soll = 500 * a**3 / (3 * EI) + 500 * a**2 / (2 * EI) * (200 - a)
    assert -e["w"][ende, 2].mean() == pytest.approx(soll, rel=0.02)
    assert np.allclose(e["lastsumme"], [0, 0, -500], atol=1e-3) and np.allclose(e["auflager"], [[0, 0, 500]], atol=0.5)


def test_kraft_ueber_hebelarm(kragarm):
    """Kraft greift 100 mm vor dem Ende in der Luft an und erzeugt dort zusätzlich ein Moment."""
    ordner, f = kragarm
    last = [{"art": "kraft", "wo": "abseits", "ort": [300, 5, 10], "fleck": 10, "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": 500}]
    e = rechne(ordner, einspannung(f), last)
    assert e["verformung"] == pytest.approx(500 * 200**3 / (3 * EI) + 500 * 100 * 200**2 / (2 * EI), rel=0.02)


def test_aussermittige_kraft_trifft_moment(kragarm):
    """Summe der Knotenkräfte und ihr Moment müssen exakt zur Koordinate passen, auch am Rand."""
    ordner, f = kragarm
    kern.start()
    kern.modell_oeffnen(ordner)
    ort = np.array([150.0, 1.0, 20.0])
    p, _, d, fl = kern.vernetzen(5, 22, stellen=[(ort, 4)])
    k, _ = kern.lasten_setzen(p, d, fl, punktkraft(ort.tolist()))
    gmsh.finalize()
    assert np.allclose(k.sum(0), [0, 0, -500]) and np.allclose(np.cross(p - ort, k).sum(0), 0, atol=1e-6)


def test_kraft_neben_dem_teil(kragarm):
    ordner, f = kragarm
    with pytest.raises(kern.Hinweis, match="15 mm neben dem Teil"):
        rechne(ordner, einspannung(f), punktkraft([100, 5, 35]))


@pytest.mark.parametrize("t", [5, 10])
def test_platte_mit_einzelkraft(tmp_path, t):
    """FEM mit Druckstelle gegen die Vorlage im Rechner."""
    import formel
    from vorlagen import VORLAGEN
    f = baue(tmp_path, lambda o: o.addCylinder(0, 0, 0, 0, 0, t, 100))
    e = rechne(tmp_path, [{"art": "fest", "flaechen": suche(f, art="zapfen")}], punktkraft([0, 0, t], fleck=20, kraft_N=2000), feinheit="normal")
    r = {s["id"]: s["wert"] for s in formel.rechnen(VORLAGEN["platte_kraft"], {"F": 2000, "t": t}, {}, {"Re": 235, "E": 210000, "nu": .3, "soll": 1.5})["schritte"]}
    assert e["verformung"] == pytest.approx(r["f"], rel=0.03)
    unten = (np.hypot(e["p"][:, 0], e["p"][:, 1]) < 2) & (e["p"][:, 2] < 1e-3)
    assert e["f"]["spannung"][unten].mean() == pytest.approx(r["sigma_m"], rel=0.05)


def test_wandstaerke_und_mindeststaerke(kragarm):
    ordner, f = kragarm
    e = rechne(ordner, einspannung(f), [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": 800}])
    s = e["stellen"][0]
    assert s["dicke"] in (pytest.approx(20, abs=0.01), pytest.approx(10, abs=0.01))
    p = np.array([[0, 0, 0], [9, 0, 0], [0, 9, 0], [0, 0, -4], [9, 0, -4], [0, 9, -4], [2, 2, 0.]])
    d = np.array([[0, 1, 2], [3, 5, 4]])
    assert kern.wandstaerke(p, d, 6, [np.array([0, 0, 1.])])[0] == pytest.approx(4)


def test_welle_torsion(tmp_path):
    d, l, nm = 20, 150, 100
    f = baue(tmp_path, lambda o: o.addCylinder(0, 0, 0, l, 0, 0, d / 2))
    e = rechne(tmp_path, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}],
               [{"art": "moment", "flaechen": suche(f, normale=[1, 0, 0]), "achse": [1, 0, 0], "moment_Nm": nm}])
    mitte = (abs(e["p"][:, 0] - l / 2) < 8) & (np.hypot(e["p"][:, 1], e["p"][:, 2]) > d / 2 - 0.01)
    assert e["f"]["spannung"][mitte].mean() == pytest.approx(math.sqrt(3) * 16 * nm * 1000 / (math.pi * d**3), rel=0.05)
    winkel = nm * 1000 * l / (210000 / 2.6 * math.pi * d**4 / 32)
    assert e["verformung"] == pytest.approx(winkel * d / 2, rel=0.03)


def test_eigengewicht(kragarm):
    ordner, f = kragarm
    e = rechne(ordner, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}], [{"art": "gewicht", "richtung": [0, 0, -1]}])
    q = 7.85e-9 * 9810 * 200
    assert e["verformung"] == pytest.approx(q * 200**4 / (8 * 210000 * 10 * 20**3 / 12), rel=0.03)
    assert e["masse_kg"] == pytest.approx(0.314, rel=0.001)


def test_bolzen_dreht_frei(tmp_path):
    def zeichnen(o):
        o.cut([(3, o.addBox(-60, -15, 0, 120, 30, 10))], [(3, o.addCylinder(0, 0, -1, 0, 0, 12, 6))])
    f = baue(tmp_path, zeichnen)
    with pytest.raises(kern.Hinweis, match=r"noch drehen um Z\. "):
        rechne(tmp_path, [{"art": "bohrung", "flaechen": suche(f, art="bohrung")}],
               [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 1, 0], "kraft_N": 100}])


def winkel(radius):
    def zeichnen(o):
        o.fuse([(3, o.addBox(0, 0, 0, 80, 40, 10))], [(3, o.addBox(0, 0, 0, 10, 40, 80))])
        o.synchronize()
        if radius:
            kante = [t for _, t in gmsh.model.getEntities(1)
                     if np.allclose(np.array(gmsh.model.getBoundingBox(1, t))[[0, 2, 3, 5]], 10, atol=1e-3)]
            o.fillet([gmsh.model.getEntities(3)[0][1]], kante, [radius])
    return zeichnen


@pytest.mark.parametrize("radius", [0, 6])
def test_spitze_oder_schwachstelle(tmp_path, radius):
    """Scharfe Innenecke: als rechnerische Spitze gemeldet. Mit Radius: echte Schwachstelle am Radius."""
    f = baue(tmp_path, winkel(radius))
    e = rechne(tmp_path, [{"art": "fest", "flaechen": suche(f, normale=[0, 0, -1])}],
               [{"art": "kraft", "flaechen": suche(f, normale=[0, 0, 1], flaeche=400), "richtung": [1, 0, 0], "kraft_N": 800}], feinheit="normal")
    an_ecke = [x for x in e["spitzen"] if x["ecke"]]
    if radius:
        assert not an_ecke and e["stellen"][0]["ursache"] == "Kerbwirkung am Innenradius (R6)"
        assert e["stellen"][0]["abweichung"] < 0.1  # das grobe Vergleichsnetz liegt am Radius etwas daneben
        assert sum("Innenradius" in x["ursache"] for x in e["stellen"]) == 1
        assert e["spannung"] == pytest.approx(99.4, rel=0.02)  # auskonvergiert, Stufe „fein“
    else:
        assert an_ecke and e["spannung"] < e["f"]["spannung"].max()


@pytest.mark.parametrize("stoerung", ["oertlich", "gleichmaessig"])
def test_falsches_ergebnis_faellt_auf(kragarm, monkeypatch, stoerung):
    """Ein örtlich gestörtes Löserergebnis darf nie angezeigt werden."""
    ordner, f = kragarm
    echt = kern.loesen
    def gestoert(*a, **k):
        u, s = echt(*a, **k)
        if stoerung == "oertlich":
            u[np.argmin(np.linalg.norm(a[2] - [100, 5, 20], axis=1))] *= 1.02
        else:
            u *= 0.95
        return u, s
    monkeypatch.setattr(kern, "loesen", gestoert)
    with pytest.raises(kern.Hinweis, match="Kräftegleichgewichts"):
        rechne(ordner, [{"art": "fest", "flaechen": suche(f, normale=[-1, 0, 0])}],
               [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": 500}])


def test_sproede_nimmt_hauptspannung():
    guss = {"sproede": True, "Rm": 250, "Rd": 840}
    zug, _, a = kern.bewerten(np.array([[100., 0, 0, 0, 0, 0], [-420, 0, 0, 0, 0, 0]]), guss)
    assert a == pytest.approx([0.4, 0.5]) and zug == pytest.approx([100, 420])
