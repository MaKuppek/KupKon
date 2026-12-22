"""Selbst erzeugte Teile mit passenden Lasten: Beispiele und Kontrollmodelle aus dem Rechner.

Aufruf: python beispiele.py NAME ORDNER   oder   python beispiele.py rechnung ORDNER (liest rechnung.json)
"""
import json
import sys
from pathlib import Path

import gmsh
import numpy as np


def haltewinkel(o, radius=8):
    """Winkel mit zwei Bohrungen im Fuß und einer im Schenkel."""
    k = [(3, o.addBox(0, 0, 0, 90, 60, 12))]
    k, _ = o.fuse(k, [(3, o.addBox(0, 0, 0, 12, 60, 100))])
    o.synchronize()
    if radius:
        innen = [t for _, t in gmsh.model.getEntities(1)
                 if np.allclose(np.array(gmsh.model.getBoundingBox(1, t))[[0, 2, 3, 5]], 12, atol=1e-3)]
        k = o.fillet([k[0][1]], innen, [radius])
    loch = [(3, o.addCylinder(62, y, -1, 0, 0, 14, 5.5)) for y in (15, 45)] + [(3, o.addCylinder(-1, 30, 78, 14, 0, 0, 8))]
    o.cut(k, loch)


def pruefflansch(o):
    """Blindflansch: Platte mit Dichtleiste und acht Schraubenlöchern."""
    k, _ = o.fuse([(3, o.addCylinder(0, 0, 0, 0, 0, 18, 110))], [(3, o.addCylinder(0, 0, 18, 0, 0, 3, 69))])
    w = np.arange(8) * np.pi / 4 + np.pi / 8
    o.cut(k, [(3, o.addCylinder(90 * np.cos(a), 90 * np.sin(a), -1, 0, 0, 30, 9)) for a in w])


def spannpratze(o):
    """Spannpratze mit Langloch, Auflage und Spannnase."""
    k, _ = o.fuse([(3, o.addBox(0, 0, 10, 130, 40, 18))], [(3, o.addBox(0, 0, 0, 18, 40, 10)), (3, o.addBox(116, 0, 4, 14, 40, 6))])
    loch, _ = o.fuse([(3, o.addBox(50, 13.5, -1, 25, 13, 40))],
                     [(3, o.addCylinder(50, 20, -1, 0, 0, 40, 6.5)), (3, o.addCylinder(75, 20, -1, 0, 0, 40, 6.5))])
    o.cut(k, loch)


def finde(flaechen, art, **wie):
    return [f["nr"] for f in flaechen if f["art"] == art and all(np.allclose(f[k], v, atol=1e-2) for k, v in wie.items())]


def fall_haltewinkel(f):
    return {"werkstoff": "S235JR", "lager": [{"art": "fest", "flaechen": finde(f, "bohrung", radius=5.5)},
                                             {"art": "gleitend", "flaechen": finde(f, "ebene", normale=[0, 0, -1])}],
            "lasten": [{"art": "kraft", "flaechen": finde(f, "bohrung", radius=8), "richtung": [-1, 0, 0], "kraft_N": 2500}]}


def fall_pruefflansch(f):
    return {"werkstoff": "S355J2", "lager": [{"art": "fest", "flaechen": finde(f, "bohrung", radius=9)}],
            "lasten": [{"art": "druck", "flaechen": finde(f, "ebene", normale=[0, 0, 1], mitte=[0, 0, 21]), "druck_bar": 40}]}


def fall_spannpratze(f):
    unten = [x["nr"] for x in f if x["art"] == "ebene" and x["normale"][2] < -0.99]
    fuss = [n for n in unten if next(x for x in f if x["nr"] == n)["mitte"][2] < 1]
    nase = [n for n in unten if abs(next(x for x in f if x["nr"] == n)["mitte"][2] - 4) < 0.1]
    return {"werkstoff": "C45+N", "lager": [{"art": "fest", "flaechen": fuss}, {"art": "gleitend", "flaechen": nase}],
            "lasten": [{"art": "kraft", "flaechen": finde(f, "ebene", normale=[0, 0, 1]), "richtung": [0, 0, -1], "kraft_N": 12000}]}


BEISPIELE = {
    "haltewinkel": ("Haltewinkel", haltewinkel, fall_haltewinkel),
    "haltewinkel-scharf": ("Haltewinkel ohne Radius", lambda o: haltewinkel(o, 0), fall_haltewinkel),
    "pruefflansch": ("Prüfflansch", pruefflansch, fall_pruefflansch),
    "spannpratze": ("Spannpratze", spannpratze, fall_spannpratze),
}


# ---------------------------------------------------------------- Kontrollmodelle aus dem Rechner

def modell_moeglich(vorlage, auswahl):
    """Nur Fälle, deren Lagerung sich am Volumenmodell genauso abbilden lässt wie in der Formel."""
    quer = auswahl.get("quer") != "Eigene Werte"
    return {"traeger": quer and auswahl.get("lastfall") in ("Kragarm, Last am Ende", "Kragarm, Last verteilt", "Beidseitig eingespannt, Last verteilt"),
            "zugstab": quer, "lochstab": True, "torsion": True, "blindflansch": True,
            "kreisplatte": auswahl.get("rand") == "Eingespannt", "rechteckplatte": auswahl.get("rand") == "Eingespannt"}.get(vorlage, False)


def aus_rechnung(vorlage, w, auswahl):
    """Geometrie und Lastfall zu einer Berechnung. w: Werte in mm, N, bar, Nm."""
    ebene = lambda f, *n: finde(f, "ebene", normale=list(n))
    fest = lambda *listen: {"art": "fest", "flaechen": sum(listen, [])}

    def profil(o):
        l, q = w["L"], auswahl["quer"]
        if q == "Rechteck":
            o.addBox(0, -w["b"] / 2, -w["h"] / 2, l, w["b"], w["h"])
        elif q == "Rundstab":
            o.addCylinder(0, 0, 0, l, 0, 0, w["d"] / 2)
        elif q == "Rohr":
            o.cut([(3, o.addCylinder(0, 0, 0, l, 0, 0, w["D"] / 2))], [(3, o.addCylinder(-1, 0, 0, l + 2, 0, 0, w["D"] / 2 - w["s"]))])
        else:
            b, h, s = w["B"], w["H"], w["s"]
            o.cut([(3, o.addBox(0, -b / 2, -h / 2, l, b, h))], [(3, o.addBox(-1, s - b / 2, s - h / 2, l + 2, b - 2 * s, h - 2 * s))])

    if vorlage in ("traeger", "zugstab"):
        def fall(f):
            anfang, ende = ebene(f, -1, 0, 0), ebene(f, 1, 0, 0)
            if vorlage == "zugstab":
                return [fest(anfang)], [{"art": "kraft", "flaechen": ende, "richtung": [1, 0, 0], "kraft_N": w["F"]}]
            if auswahl["lastfall"] == "Kragarm, Last am Ende":
                auf = ende
            elif auswahl["quer"] in ("Rundstab", "Rohr"):
                auf = [x["nr"] for x in f if x["art"] == "zapfen"]
            else:
                oben = max(x["mitte"][2] for x in f if x["nr"] in ebene(f, 0, 0, 1))
                auf = [x["nr"] for x in f if x["nr"] in ebene(f, 0, 0, 1) and x["mitte"][2] > oben - 0.01]
            lager = fest(anfang, ende) if auswahl["lastfall"].startswith("Beidseitig") else fest(anfang)
            return [lager], [{"art": "kraft", "flaechen": auf, "richtung": [0, 0, -1], "kraft_N": w["F"]}]
        return profil, fall
    if vorlage == "lochstab":
        b, t = w["b"], w["t"]
        return (lambda o: o.cut([(3, o.addBox(-1.5 * b, -b / 2, 0, 3 * b, b, t))], [(3, o.addCylinder(0, 0, -1, 0, 0, t + 2, w["d"] / 2))]),
                lambda f: ([fest(ebene(f, -1, 0, 0))], [{"art": "kraft", "flaechen": ebene(f, 1, 0, 0), "richtung": [1, 0, 0], "kraft_N": w["F"]}]))
    if vorlage == "torsion":
        def rohr(o):
            k = [(3, o.addCylinder(0, 0, 0, w["L"], 0, 0, w["d"] / 2))]
            if w["d_i"]:
                o.cut(k, [(3, o.addCylinder(-1, 0, 0, w["L"] + 2, 0, 0, w["d_i"] / 2))])
        return rohr, lambda f: ([fest(ebene(f, -1, 0, 0))], [{"art": "moment", "flaechen": ebene(f, 1, 0, 0), "achse": [1, 0, 0], "moment_Nm": w["T"]}])
    if vorlage == "kreisplatte":
        return (lambda o: o.addCylinder(0, 0, 0, 0, 0, w["t"], w["r"]),
                lambda f: ([fest([x["nr"] for x in f if x["art"] == "zapfen"])], [{"art": "druck", "flaechen": ebene(f, 0, 0, 1), "druck_bar": w["p"]}]))
    if vorlage == "rechteckplatte":
        return (lambda o: o.addBox(-w["a"] / 2, -w["b"] / 2, 0, w["a"], w["b"], w["t"]),
                lambda f: ([fest(ebene(f, 1, 0, 0), ebene(f, -1, 0, 0), ebene(f, 0, 1, 0), ebene(f, 0, -1, 0))], [{"art": "druck", "flaechen": ebene(f, 0, 0, 1), "druck_bar": w["p"]}]))

    def flansch(o):  # Außendurchmesser und Durchgangsloch aus der Schraubengröße geschätzt
        d, t, n = w["d"], w["t"], int(round(w["n"]))
        k, _ = o.fuse([(3, o.addCylinder(0, 0, 0, 0, 0, t, w["d_t"] / 2 + 1.75 * d))], [(3, o.addCylinder(0, 0, t, 0, 0, 1, w["d_D"] / 2))])
        a = 2 * np.pi * (np.arange(n) + 0.5) / n
        o.cut(k, [(3, o.addCylinder(w["d_t"] / 2 * np.cos(x), w["d_t"] / 2 * np.sin(x), -1, 0, 0, t + 3, 0.55 * d)) for x in a])
    return flansch, lambda f: ([fest(finde(f, "bohrung", radius=0.55 * w["d"]))],
                               [{"art": "druck", "flaechen": [x["nr"] for x in f if x["art"] == "ebene" and abs(x["mitte"][2] - w["t"] - 1) < 1e-3], "druck_bar": w["p"]}])


if __name__ == "__main__":
    name, ordner = sys.argv[1], Path(sys.argv[2])
    if name == "rechnung":
        r = json.loads((ordner / "rechnung.json").read_text())
        zeichnen, bau = aus_rechnung(r["vorlage"], r["werte"], r["auswahl"])
        fall = lambda f: r["fall"] | dict(zip(("lager", "lasten"), bau(f)))
    else:
        _, zeichnen, fall = BEISPIELE[name]
    import kern
    kern.start()
    zeichnen(gmsh.model.occ)
    gmsh.model.occ.synchronize()
    gmsh.write(str(ordner / "original.step"))
    gmsh.finalize()
    kopf = kern.laden(ordner / "original.step", ordner)
    (ordner / "start.json").write_text(json.dumps(fall(kopf["flaechen"])))
