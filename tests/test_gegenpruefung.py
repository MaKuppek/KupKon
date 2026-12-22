"""Gegenprobe mit unabhängigen Wegen.

1. Statik und Eigenfrequenzen: dieselben Netze, Lager und Lasten, aber mit eigener Steifigkeits- und Massenmatrix und
   scipy gelöst statt mit CalculiX. Prüft Eingabedatei, Knotenreihenfolge, Gleichungen für schräge Lager und den Löser.
2. Rechner: jede Formel jeder Vorlage mit Python-Arithmetik und eigener Einheitentabelle nachgerechnet.
   Prüft Formelleser, Einheiten und Funktionen der App. Ob die Formeln selbst stimmen, prüfen die Handrechnungen in test_rechner.py.
"""
import itertools
import math
import re
import sys
from pathlib import Path

import gmsh
import numpy as np
import pytest
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import eigsh, spsolve

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import beispiele  # noqa: E402
import formel as F  # noqa: E402
import kern  # noqa: E402
import test_statik as T  # noqa: E402
from test_statik import gmsh_leer, suche  # noqa: E402,F401
from vorlagen import V  # noqa: E402

KANTEN = np.array([(0, 1), (1, 2), (2, 0), (3, 0), (2, 3), (1, 3)])
NACH_RST = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]])


def form(l):
    n = np.r_[l * (2 * l - 1), 4 * l[KANTEN[:, 0]] * l[KANTEN[:, 1]]]
    ab = np.zeros((10, 4))
    ab[range(4), range(4)] = 4 * l - 1
    ab[range(4, 10), KANTEN[:, 0]] = 4 * l[KANTEN[:, 1]]
    ab[range(4, 10), KANTEN[:, 1]] = 4 * l[KANTEN[:, 0]]
    return n, ab @ NACH_RST


def matrizen(p, tet, w):
    """Steifigkeit (4 Gaußpunkte wie C3D10) und konsistente Masse (Grad 4, 15 Punkte), eigene Aufstellung."""
    e, nu = w["E"], w["nu"]
    lam, mu = e * nu / (1 + nu) / (1 - 2 * nu), e / 2 / (1 + nu)
    d = lam * np.outer([1, 1, 1, 0, 0, 0], [1, 1, 1, 0, 0, 0]) + mu * np.diag([2, 2, 2, 1, 1, 1])
    n = len(tet)
    ke, me = np.zeros((n, 30, 30)), np.zeros((n, 10, 10))
    a, b = 0.5854101966249685, 0.1381966011250105
    for i in range(4):
        l = np.full(4, b)
        l[i] = a
        _, ab = form(l)
        jac = np.einsum("ia,eij->eaj", ab, p[tet])
        dv = np.linalg.det(jac) / 24
        g = np.einsum("eja,ia->eij", np.linalg.inv(jac), ab)  # (e, Knoten, Richtung)
        bm = np.zeros((n, 6, 30))
        for k in range(10):
            x, y, z = g[:, k, 0], g[:, k, 1], g[:, k, 2]
            bm[:, 0, 3 * k], bm[:, 1, 3 * k + 1], bm[:, 2, 3 * k + 2] = x, y, z
            bm[:, 3, 3 * k], bm[:, 3, 3 * k + 1] = y, x
            bm[:, 4, 3 * k + 1], bm[:, 4, 3 * k + 2] = z, y
            bm[:, 5, 3 * k], bm[:, 5, 3 * k + 2] = z, x
        ke += np.einsum("eki,kl,elj,e->eij", bm, d, bm, dv)
    s, t = (1 + math.sqrt(5 / 14)) / 4, (1 - math.sqrt(5 / 14)) / 4
    punkte = [([.25] * 4, -74 / 5625)] + [(np.where(np.arange(4) == i, 11 / 14, 1 / 14), 343 / 45000) for i in range(4)]
    punkte += [(np.where(np.isin(np.arange(4), (i, j)), s, t), 56 / 2250) for i in range(4) for j in range(i)]
    for l, gw in punkte:
        nf, ab = form(np.asarray(l, float))
        dv = np.linalg.det(np.einsum("ia,eij->eaj", ab, p[tet])) * gw * w["dichte"] * 1e-9
        me += np.einsum("i,j,e->eij", nf, nf, dv)
    dof = (3 * tet[:, :, None] + np.arange(3)).reshape(n, 30)
    gross = 3 * len(p)
    k = coo_matrix((ke.ravel(), (np.repeat(dof, 30, 1).ravel(), np.tile(dof, 30).ravel())), shape=(gross, gross)).tocsr()
    m3 = np.zeros((n, 30, 30))
    for r in range(3):
        m3[:, r::3, r::3] = me
    m = coo_matrix((m3.ravel(), (np.repeat(dof, 30, 1).ravel(), np.tile(dof, 30).ravel())), shape=(gross, gross)).tocsr()
    return k, m


def strafe(k, sperre, gross):
    """Gesperrte Richtungen über eine sehr steife Feder. Genügt hier, die Abweichung liegt weit unter der Prüfschranke."""
    zeilen, spalten, werte = [], [], []
    for knoten, z in sperre.items():
        for r in z:
            for i in range(3):
                for j in range(3):
                    zeilen.append(3 * knoten + i), spalten.append(3 * knoten + j), werte.append(r[i] * r[j])
    return coo_matrix((np.array(werte) * gross, (zeilen, spalten)), shape=k.shape).tocsr()


def netz_und_fall(ordner, zeichnen, lager, lasten, h):
    flaechen = {x["nr"]: x for x in T.baue(ordner, zeichnen)}
    lager, lasten = lager(list(flaechen.values())), lasten(list(flaechen.values()))
    kern.start()
    kern.modell_oeffnen(ordner)
    p, tet, d, f = kern.vernetzen(h, 16, stellen=[(l["ort"], l["fleck"] / 2) for l in lasten if l.get("wo") == "punkt"])
    sperre = kern.lager_setzen(p, d, f, lager, flaechen)
    kraefte, gewicht = kern.lasten_setzen(p, d, f, lasten)
    gmsh.finalize()
    return p, tet, sperre, kraefte, gewicht


def viertelrohr(o):
    o.cut([(3, o.addCylinder(0, 0, 0, 0, 0, 40, 80, angle=math.pi / 2))], [(3, o.addCylinder(0, 0, -1, 0, 0, 42, 50))])
    o.synchronize()
    o.rotate(gmsh.model.getEntities(3), 0, 0, 0, 0, 0, 1, math.pi / 6)


def winkel_mit_lagern(o):
    beispiele.haltewinkel(o)


FAELLE = {
    "Haltewinkel: Bohrungen fest, Fuß gleitend, Kraft an Bohrung": (winkel_mit_lagern, lambda f: [{"art": "fest", "flaechen": [x["nr"] for x in f if x["art"] == "bohrung" and abs(x["radius"] - 5.5) < .01]}, {"art": "gleitend", "flaechen": suche(f, normale=[0, 0, -1])}],
                                                                      lambda f: [{"art": "kraft", "flaechen": [x["nr"] for x in f if x["art"] == "bohrung" and abs(x["radius"] - 8) < .01], "richtung": [-1, 0, 0], "kraft_N": 2500}], 5),
    "Viertelrohr um 30 Grad gedreht, schräge Gleitlager, Innendruck": (viertelrohr,
                                                                      lambda f: [{"art": "gleitend", "flaechen": suche(f, normale=[.5, -math.sqrt(3) / 2, 0]) + suche(f, normale=[-math.sqrt(3) / 2, -.5, 0]) + suche(f, normale=[0, 0, -1])}],
                                                                      lambda f: [{"art": "druck", "flaechen": suche(f, radius=50), "druck_bar": 100}], 8),
    "Lochplatte am Bolzen, Moment und Punktlast": (lambda o: o.cut([(3, o.addBox(-60, -15, 0, 120, 30, 10))], [(3, o.addCylinder(0, 0, -1, 0, 0, 12, 6)), (3, o.addCylinder(45, 0, -1, 0, 0, 12, 5))]),
                                                    lambda f: [{"art": "bohrung", "flaechen": [x["nr"] for x in f if x["art"] == "bohrung" and abs(x["radius"] - 6) < .01]}, {"art": "fest", "flaechen": [x["nr"] for x in f if x["art"] == "bohrung" and abs(x["radius"] - 5) < .01]}],
                                                    lambda f: [{"art": "moment", "flaechen": suche(f, normale=[-1, 0, 0]), "achse": [1, 0, 0], "moment_Nm": 20},
                                                               {"art": "kraft", "wo": "punkt", "ort": [-30, 0, 10], "fleck": 6, "flaechen": [], "richtung": [0, 0, -1], "kraft_N": 300},
                                                               {"art": "traegheit", "richtung": [0, 1, 0], "beschl_g": 50}], 5),
}


@pytest.mark.parametrize("fall", FAELLE)
def test_eigener_loeser_gleich_calculix(tmp_path, fall):
    p, tet, sperre, kraefte, gewicht = netz_und_fall(tmp_path, *FAELLE[fall])
    u_ccx, s_ccx = kern.loesen(tmp_path, "x", p, tet, T.STAHL, sperre, kraefte, gewicht)
    k, m = matrizen(p, tet, T.STAHL)
    last = kraefte.ravel().copy()
    for r in gewicht:  # Volumenlast über die Massenmatrix: dasselbe Integral wie *DLOAD GRAV
        last += m @ np.tile(r * 9810, len(p))
    u = spsolve(k + strafe(k, sperre, 1e6 * k.diagonal().max()), last).reshape(-1, 3)
    groesste = np.abs(u).max()
    assert groesste > 0 and np.abs(u - u_ccx).max() < 1e-4 * groesste  # CalculiX schreibt sechs Stellen
    # an freien Knoten heben sich innere und äußere Kräfte auf; an gelagerten bleibt die Auflagerkraft
    rest = (k @ u.ravel() - last).reshape(-1, 3)
    frei = np.setdiff1d(np.arange(len(p)), list(sperre))
    assert np.abs(rest[frei]).max() < 1e-8 * np.abs(last).sum()


def test_eigenfrequenzen_eigener_loeser(tmp_path):
    lager = lambda f: [{"art": "fest", "flaechen": [x["nr"] for x in f if x["art"] == "bohrung" and abs(x["radius"] - 5.5) < .01]}, {"art": "gleitend", "flaechen": suche(f, normale=[0, 0, -1])}]
    p, tet, sperre, *_ = netz_und_fall(tmp_path, winkel_mit_lagern, lager, lambda f: [], 6)
    hz, _ = kern.loesen(tmp_path, "x", p, tet, T.STAHL, sperre, np.zeros_like(p), [], moden=6)
    k, m = matrizen(p, tet, T.STAHL)
    frei = np.ones(3 * len(p), bool)
    for knoten, z in sperre.items():  # hier liegen alle Lager achsparallel: gesperrte Richtungen einfach streichen
        for r in z:
            assert np.isclose(np.abs(r).max(), 1)
            frei[3 * knoten + int(np.abs(r).argmax())] = False
    w2 = eigsh(k[frei][:, frei], 6, m[frei][:, frei], sigma=0, which="LM")[0]
    assert np.sort(np.sqrt(w2) / 2 / math.pi) == pytest.approx(hz, rel=1e-4)


# ---------------------------------------------------------------- Rechner

EINHEIT = {"": 1, "%": .01, "°": math.pi / 180, "mm": 1e-3, "cm": 1e-2, "m": 1, "µm": 1e-6, "mm²": 1e-6, "cm²": 1e-4, "mm³": 1e-9, "cm³": 1e-6, "mm⁴": 1e-12, "cm⁴": 1e-8, "l": 1e-3,
           "N": 1, "kN": 1e3, "N/mm": 1e3, "MPa": 1e6, "GPa": 1e9, "bar": 1e5, "Nm": 1, "kNm": 1e3, "kg": 1, "s": 1, "ms": 1e-3, "h": 3600, "1/min": 1 / 60, "Hz": 1, "m/s": 1,
           "m/min": 1 / 60, "kW": 1e3, "J": 1, "kJ": 1e3, "K": 1, "1/K": 1}


def nachrechnen(text, werte):
    """Formel ohne den Formelleser der App: als Python-Ausdruck in SI-Einheiten."""
    t = re.sub(r"(?<=\d),(?=\d)", ".", text).replace(";", ",").replace("^", "**")

    def stufe(x, *g):
        for a, b in zip(g[::2], g[1::2]):
            if x <= a * (1 + 1e-9):
                return b
        raise ValueError

    def tabelle(x, *g):
        xs, ys = g[::2], g[1::2]
        if x <= xs[0]:
            return ys[0]
        for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return ys[-1]
    umgebung = {"wurzel": math.sqrt, "betrag": abs, "min": min, "max": max, "wenn": lambda b, x, y: x if b else y, "sin": math.sin, "cos": math.cos, "tan": math.tan,
                "asin": math.asin, "acos": math.acos, "atan": math.atan, "ln": math.log, "log": math.log10, "exp": math.exp, "runden": round, "pi": math.pi,
                "e_mm": 1e-3, "e_MPa": 1e6, "e_g": 1.0, "stufe": stufe, "tabelle": tabelle}
    # wenn() rechnet in Python beide Zweige; die Vorlagen nutzen es nur, wo das harmlos ist
    return eval(t, {"__builtins__": {}}, umgebung | werte)  # noqa: S307 - nur feste Vorlagen aus dem Quelltext


K = {"Re": 235, "Rm": 360, "E": 210000, "nu": 0.3, "soll": 1.5}


@pytest.mark.parametrize("v", V, ids=lambda v: v["id"])
def test_rechner_unabhaengig(v):
    listen = [[(a["id"], o) for o in a["optionen"]] for a in v.get("auswahl", [])]
    for wahl in itertools.product(*listen):
        wahl = dict(wahl)
        e = F.rechnen(v, {"R_F": 1800} if v["id"] == "druckfeder" else {}, wahl, K, bilder=False)
        werte = {}
        for a in v.get("auswahl", []):
            for n, w in a["optionen"][e["auswahl"][a["id"]]].items():
                x, u = w if isinstance(w, tuple) else (w, "")
                werte[n] = x * EINHEIT[u]
        einheit = {x["id"]: x["einheit"] for x in v["eingaben"]}
        werte |= {x["id"]: x["wert"] * EINHEIT[einheit[x["id"]]] for x in e["eingaben"]}
        for s in e["schritte"]:
            text = F.formel_von(next(x for x in v["schritte"] if x["id"] == s["id"]), e["auswahl"])
            soll = nachrechnen(text, werte) / EINHEIT[s["einheit"]]
            assert s["wert"] == pytest.approx(soll, rel=1e-9, abs=1e-12), (wahl, s["id"], text)
            werte[s["id"]] = s["wert"] * EINHEIT[s["einheit"]]
        for n in e["nachweise"]:  # Auslastung unabhängig gebildet
            ist, grenze = werte[n["ist"]], werte[n["grenze"]]
            soll = (grenze / ist if ist > 0 else 1e6) if n["min"] else abs(ist) / grenze
            assert n["auslastung"] == pytest.approx(min(soll, 1e6), rel=1e-9), (wahl, n["name"])
