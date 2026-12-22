"""Zeichnungen (DXF, PDF, Foto) zu einem Körper machen: Kontur lesen oder nachzeichnen, dann extrudieren oder rotieren.

Aufruf als eigener Prozess: python kontur.py laden|entzerren|koerper ORDNER.
Eine Kontur ist eine Liste von Schleifen in Zeichnungseinheiten, Y nach oben:
  {"typ": "kreis", "x", "y", "r"}
  {"typ": "zug", "start": [x, y], "teile": [{"t": "l", "p"}, {"t": "b", "m", "p"}, {"t": "s", "ps"}]}   Linie, Bogen über m, Spline
"""
import json
import sys
from pathlib import Path

import gmsh
import numpy as np

import kern
from kern import Hinweis, deutsch, melde

MAX_BILD = 2600  # Pixel an der langen Seite
NEBENLINIEN = ("CENTER", "MITTE", "DASHDOT", "STRICHP", "PHANTOM", "HIDDEN", "VERDECKT", "DASHED", "GESTRICH", "DOT")


# ---------------------------------------------------------------- DXF

def dxf_lesen(pfad):
    """Alle geschlossenen Konturen im Modellbereich. Maße, Texte, Mittellinien und verdeckte Kanten bleiben außen vor."""
    from ezdxf import recover
    from ezdxf.path import make_path
    try:
        doc, _ = recover.readfile(pfad)
    except Exception as e:
        raise Hinweis(f"Die DXF-Datei lässt sich nicht lesen ({type(e).__name__}). Speichere sie im CAD neu als DXF, zum Beispiel Version 2013.")
    stuecke, kreise, weg = [], [], 0
    ebenen = {l.dxf.name: l for l in doc.layers}

    def linienart(e):
        name = e.dxf.get("linetype", "BYLAYER").upper()
        if name == "BYLAYER" and e.dxf.layer in ebenen:
            name = ebenen[e.dxf.layer].dxf.get("linetype", "CONTINUOUS").upper()
        return name

    def p2(p):
        return [float(p[0]), float(p[1])]

    def nimm(e, tiefe=0):
        nonlocal weg
        typ, ebene = e.dxftype(), ebenen.get(e.dxf.get("layer", "0"))
        if ebene is not None and (ebene.is_off() or ebene.is_frozen()):
            return
        if typ in ("INSERT", "LWPOLYLINE", "POLYLINE"):
            if tiefe < 5:
                if typ != "INSERT" and any(x in linienart(e) for x in NEBENLINIEN):
                    weg += 1
                    return
                for k in e.virtual_entities():
                    nimm(k, tiefe + 1)
            return
        if typ not in ("LINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"):
            return
        if any(x in linienart(e) for x in NEBENLINIEN):
            weg += 1
            return
        if typ == "CIRCLE":
            m = e.ocs().to_wcs(e.dxf.center)
            kreise.append({"typ": "kreis", "x": float(m[0]), "y": float(m[1]), "r": float(e.dxf.radius)})
        elif typ == "LINE":
            stuecke.append((p2(e.dxf.start), p2(e.dxf.end), {"t": "l"}))
        elif typ == "ARC":
            a, b = np.radians(e.dxf.start_angle), np.radians(e.dxf.end_angle)
            b += 2 * np.pi * (b <= a)
            m = e.ocs().to_wcs((e.dxf.center[0] + e.dxf.radius * np.cos((a + b) / 2), e.dxf.center[1] + e.dxf.radius * np.sin((a + b) / 2), 0))
            stuecke.append((p2(e.start_point), p2(e.end_point), {"t": "b", "m": p2(m)}))
        else:
            weg_ = make_path(e)
            q = [p2(x) for x in weg_.flattening(max(weg_.control_vertices()[0].distance(weg_.end) * 1e-3, 1e-4), 24)]
            if len(q) > 60:
                q = [q[i] for i in np.linspace(0, len(q) - 1, 60).astype(int)]
            if np.hypot(*np.subtract(q[0], q[-1])) < 1e-9:
                h = len(q) // 2
                stuecke.extend([(q[0], q[h], {"t": "s", "ps": q[1:h]}), (q[h], q[-1], {"t": "s", "ps": q[h + 1:-1]})])
            else:
                stuecke.append((q[0], q[-1], {"t": "s", "ps": q[1:-1]}))

    for e in doc.modelspace():
        nimm(e)
    stuecke = [s for s in stuecke if np.hypot(*np.subtract(s[0], s[1])) > 1e-9]
    if len(stuecke) + len(kreise) > 20_000:
        raise Hinweis("Die Zeichnung enthält zu viele Linien. Speichere nur die Ansicht mit der Kontur als eigene DXF.")
    schleifen, offen = verketten(stuecke)
    if not schleifen and not kreise:
        raise Hinweis("In der DXF ist keine geschlossene Kontur zu finden. Verbinde die Linien im CAD, zum Beispiel mit dem Befehl VERBINDEN.")
    einheit = {1: "zoll", 2: "fuss", 4: "mm", 5: "cm", 6: "m"}.get(doc.header.get("$INSUNITS", 4), "mm")
    return schleifen + kreise, {"einheit": einheit, "offen": offen, "uebersprungen": weg}


def verketten(stuecke):
    """Einzelne Linien und Bögen an ihren Enden zu geschlossenen Zügen verbinden."""
    if not stuecke:
        return [], 0
    enden = np.array([p for a, b, _ in stuecke for p in (a, b)])
    from scipy.spatial import cKDTree
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    nah = max(np.ptp(enden, axis=0).max() * 2e-5, 1e-6)
    paare = cKDTree(enden).query_pairs(nah, output_type="ndarray").reshape(-1, 2)
    _, knoten = connected_components(coo_matrix((np.ones(len(paare)), paare.T), shape=(len(enden),) * 2), directed=False)
    am = {}
    for i in range(len(stuecke)):
        for seite in (0, 1):
            am.setdefault(knoten[2 * i + seite], []).append((i, seite))
    frei, schleifen, offen = set(range(len(stuecke))), [], 0

    def richtung(i, seite):  # Richtung, in der Stück i an diesem Ende beginnt
        a, b, t = stuecke[i]
        zug = [a, *([t["m"]] if t["t"] == "b" else t.get("ps", [])), b]
        zug = zug if seite == 0 else zug[::-1]
        d = np.subtract(zug[1], zug[0])
        return d / max(np.hypot(*d), 1e-30)

    while frei:
        i = min(frei)
        frei.discard(i)
        start, hier, zug = knoten[2 * i], knoten[2 * i + 1], [(i, 0)]
        while hier != start:
            weiter = [(j, s) for j, s in am[hier] if j in frei]
            if not weiter:
                break
            rueck = -richtung(zug[-1][0], 1 - zug[-1][1])
            j, s = max(weiter, key=lambda x: float(rueck @ richtung(*x)))  # an Kreuzungen möglichst geradeaus
            frei.discard(j)
            zug.append((j, s))
            hier = knoten[2 * j + 1 - s]
        if hier != start:
            offen += 1
            continue
        teile = []
        for j, s in zug:
            a, b, t = stuecke[j]
            teile.append(t | {"p": b if s == 0 else a} | ({"ps": t["ps"][::-1]} if t["t"] == "s" and s else {}))
        j, s = zug[0]
        schleifen.append({"typ": "zug", "start": stuecke[j][s], "teile": teile})
    return [s for s in schleifen if abs(flaeche(vieleck(s))) > 1e-12], offen


# ---------------------------------------------------------------- Geometrie der Schleifen

def bogen(a, m, b, n=24):
    """Punkte auf dem Kreisbogen von a über m nach b."""
    (ax, ay), (mx, my), (bx, by) = a, m, b
    d = 2 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    if abs(d) < 1e-12 * max(1, np.hypot(bx - ax, by - ay) ** 2):
        return [b]
    qa, qm, qb = ax * ax + ay * ay, mx * mx + my * my, bx * bx + by * by
    c = np.array([(qa * (my - by) + qm * (by - ay) + qb * (ay - my)) / d, (qa * (bx - mx) + qm * (ax - bx) + qb * (mx - ax)) / d])
    w = [np.arctan2(p[1] - c[1], p[0] - c[0]) for p in (a, m, b)]
    zu, ueber = (w[2] - w[0]) % (2 * np.pi), (w[1] - w[0]) % (2 * np.pi)
    if ueber > zu:
        zu -= 2 * np.pi
    r = np.hypot(ax - c[0], ay - c[1])
    return [[c[0] + r * np.cos(w[0] + zu * i / n), c[1] + r * np.sin(w[0] + zu * i / n)] for i in range(1, n)] + [list(b)]


def vieleck(s):
    if s["typ"] == "kreis":
        w = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        return np.c_[s["x"] + s["r"] * np.cos(w), s["y"] + s["r"] * np.sin(w)]
    q = [s["start"]]
    for t in s["teile"]:
        q += [t["p"]] if t["t"] == "l" else bogen(q[-1], t["m"], t["p"]) if t["t"] == "b" else [*t["ps"], t["p"]]
    return np.array(q[:-1] if np.hypot(*np.subtract(q[0], q[-1])) < 1e-4 * np.ptp(np.array(q), axis=0).max() else q, float)


def flaeche(q):
    x, y = q.T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def innen(p, q):
    """Liegt Punkt p im Vieleck q?"""
    x, y = q.T
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    quer = (y > p[1]) != (y2 > p[1])
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool(((p[0] < (x2 - x) * (p[1] - y) / (y2 - y) + x) & quer).sum() % 2)


def tiefen(vielecke):
    """Verschachtelung: gerade Tiefe ist Material, ungerade ein Loch. Dazu die umschließende Schleife."""
    f = [abs(flaeche(q)) for q in vielecke]
    um = [[j for j, r in enumerate(vielecke) if f[j] > f[i] and innen(q[0], r) and innen(q[len(q) // 2], r)] for i, q in enumerate(vielecke)]
    return [len(u) for u in um], [min(u, key=lambda j: f[j]) if u else None for u in um]


# ---------------------------------------------------------------- Bild und PDF

def bild_lesen(pfad, seite=0):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 120_000_000
    kopf = {}
    try:
        if pfad.suffix == ".pdf":
            import pypdfium2
            doc = pypdfium2.PdfDocument(pfad)
            kopf["seiten"] = len(doc)
            blatt = doc[min(max(seite, 0), len(doc) - 1)]
            mass = min(MAX_BILD / max(blatt.get_size()), 4)
            bild = blatt.render(scale=mass).to_pil()
            kopf["mm_je_px"] = 25.4 / 72 / mass  # stimmt, wenn das Blatt im Maßstab 1:1 gezeichnet ist
        else:
            if pfad.suffix in (".heic", ".heif"):
                import pillow_heif
                pillow_heif.register_heif_opener()
            bild = ImageOps.exif_transpose(Image.open(pfad))
    except Exception as e:
        raise Hinweis(f"Das Bild lässt sich nicht lesen ({type(e).__name__}). Speichere es als JPG oder PNG.")
    bild = bild.convert("RGB")
    bild.thumbnail((MAX_BILD, MAX_BILD))
    return bild, kopf


def abbildung(von, nach):
    """Perspektive, die vier Punkte auf vier andere legt (3x3-Matrix)."""
    m, r = [], []
    for (x, y), (u, v) in zip(von, nach):
        m += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        r += [u, v]
    return np.append(np.linalg.solve(np.array(m, float), np.array(r, float)), 1).reshape(3, 3)


def entzerren(ordner):
    """Vier angeklickte Ecken eines Rechtecks bekannter Größe gerade ziehen. Danach ist der Maßstab bekannt."""
    from PIL import Image
    a = json.loads((ordner / "entzerren.json").read_text())
    bild, b, h = Image.open(ordner / "bild.jpg"), a["breite"], a["hoehe"]
    ecken = np.array(a["punkte"], float)
    q = ecken - ecken.mean(0)
    kreuz = [np.cross([*(q[(i + 1) % 4] - q[i]), 0], [*(q[(i + 2) % 4] - q[(i + 1) % 4]), 0])[2] for i in range(4)]
    if min(kreuz) * max(kreuz) <= 0:
        raise Hinweis("Die vier Ecken bilden kein Viereck. Klicke sie der Reihe nach an, rundherum.")
    if kreuz[0] < 0:
        ecken = ecken[[0, 3, 2, 1]]
    m = abbildung(ecken, [(0, 0), (b, 0), (b, h), (0, h)])
    rand = np.c_[np.array([(0, 0), (bild.width, 0), (bild.width, bild.height), (0, bild.height)], float), np.ones(4)] @ m.T
    hinten = rand[:, 2] * np.sign(m[2] @ [*ecken.mean(0), 1]) <= 1e-6  # Punkte hinter dem Horizont
    rand = rand[:, :2] / rand[:, 2:]
    u, o = (np.zeros(2), np.array([b, h])) if hinten.any() else (np.maximum(rand.min(0), [-b, -h]), np.minimum(rand.max(0), [2 * b, 2 * h]))
    mm = max((o - u) / MAX_BILD)
    g = np.ceil((o - u) / mm).astype(int)
    k = (np.linalg.inv(m) @ np.array([[mm, 0, u[0]], [0, mm, u[1]], [0, 0, 1]])).ravel()
    bild.transform(tuple(int(x) for x in g), Image.Transform.PERSPECTIVE, tuple(k / k[8]), Image.Resampling.BICUBIC, fillcolor=(235, 235, 240)).save(ordner / "bild.jpg", quality=90)
    kopf = json.loads((ordner / "zeichnung.json").read_text())
    (ordner / "zeichnung.json").write_text(json.dumps(kopf | {"breite": int(g[0]), "hoehe": int(g[1]), "mm_je_px": float(mm), "entzerrt": True}))


def laden(ordner):
    melde(ordner, "Zeichnung wird gelesen", 0.2)
    quelle = next(ordner.glob("original.*"))
    if quelle.suffix == ".dxf":
        schleifen, kopf = dxf_lesen(quelle)
        ecken = [vieleck(s) for s in schleifen]
        tiefe, um = tiefen(ecken)
        for s, q, t, u in zip(schleifen, ecken, tiefe, um):
            s |= {"umriss": np.round(q, 5).tolist(), "tiefe": t, "in": u, "flaeche": abs(flaeche(q))}
        kopf |= {"art": "dxf", "schleifen": schleifen}
    else:
        wahl = ordner / "seite.txt"
        bild, kopf = bild_lesen(quelle, int(wahl.read_text()) if wahl.exists() else 0)
        bild.save(ordner / "bild.jpg", quality=90)
        kopf |= {"art": "bild", "breite": bild.width, "hoehe": bild.height}
    (ordner / "zeichnung.json").write_text(json.dumps(kopf))


# ---------------------------------------------------------------- Körper

def koerper(ordner):
    """Kontur mit Dicke versehen oder um eine Achse drehen. Auftrag steht in kontur.json, Maße nach Faktor in mm."""
    a = json.loads((ordner / "kontur.json").read_text())
    k, schleifen = a["faktor"], a["schleifen"]
    ecken = [vieleck(s) * k for s in schleifen]
    alle = np.vstack(ecken)
    u, o = alle.min(0), alle.max(0)
    if a["art"] == "dreh":
        null = np.array([u[0], u[1] - a["abstand"]]) if a["achse"] == "x" else np.array([u[0] - a["abstand"], u[1]])
        if a["abstand"] < 0:
            raise Hinweis("Der Abstand zur Drehachse darf nicht negativ sein.")
    else:
        null = u
    tiefe, um = tiefen(ecken)
    melde(ordner, "Körper wird aufgebaut", 0.3)
    kern.start()
    occ, punkte = gmsh.model.occ, {}

    def punkt(p):
        q = np.array(p, float) * k - null
        s = tuple(np.round(q / max((o - u).max() * 1e-5, 1e-7)).astype(int))
        return punkte.setdefault(s, occ.addPoint(*q, 0) if s not in punkte else punkte[s])

    def rand(s):
        if s["typ"] == "kreis":
            return occ.addCurveLoop([occ.addCircle(s["x"] * k - null[0], s["y"] * k - null[1], 0, s["r"] * k)])
        start = hier = punkt(s["start"])
        linien = []
        for i, t in enumerate(s["teile"]):
            ziel = start if i == len(s["teile"]) - 1 and np.hypot(*np.subtract(t["p"], s["start"])) * k < (o - u).max() * 1e-3 else punkt(t["p"])
            if ziel == hier and t["t"] == "l":
                continue
            if t["t"] == "l":
                linien.append(occ.addLine(hier, ziel))
            elif t["t"] == "b":
                linien.append(occ.addCircleArc(hier, occ.addPoint(*(np.array(t["m"]) * k - null), 0), ziel, center=False))
            else:
                linien.append(occ.addSpline([hier, *[occ.addPoint(*(np.array(x) * k - null), 0) for x in t["ps"]], ziel]))
            hier = ziel
        if hier != start:
            linien.append(occ.addLine(hier, start))
        return occ.addCurveLoop(linien)

    try:
        raender = [rand(s) for s in schleifen]
        blatt = [occ.addPlaneSurface([raender[i], *[raender[j] for j in range(len(schleifen)) if um[j] == i and tiefe[j] % 2]]) for i in range(len(schleifen)) if tiefe[i] % 2 == 0]
        if a["art"] == "dreh":
            occ.revolve([(2, x) for x in blatt], 0, 0, 0, *((1, 0, 0) if a["achse"] == "x" else (0, 1, 0)), 2 * np.pi)
        else:
            occ.extrude([(2, x) for x in blatt], 0, 0, a["dicke"])
        occ.synchronize()
        inhalt = sum(occ.getMass(3, t) for _, t in gmsh.model.getEntities(3))
    except Exception as e:
        raise Hinweis(f"Aus der Kontur lässt sich kein Körper bilden. Meist kreuzen sich Linien oder Löcher ragen über den Rand. ({str(e)[:120]})")
    netto = sum(abs(flaeche(q)) * (-1) ** t for q, t in zip(ecken, tiefe))
    if a["art"] == "platte" and abs(inhalt / (netto * a["dicke"]) - 1) > 0.02:
        raise Hinweis("Die Kontur überschneidet sich selbst. Prüfe die Punkte und zeichne sie neu.")
    for e in gmsh.model.getEntities():
        if e[0] < 3 and not len(gmsh.model.getAdjacencies(*e)[0]) and e[0] == 2:
            occ.remove([e], recursive=True)
    occ.synchronize()
    gmsh.write(str(ordner / "kontur.step"))
    gmsh.finalize()
    kern.laden(ordner / "kontur.step", ordner)
    kopf = json.loads((ordner / "anzeige.json").read_text())
    bericht = [{"bild": "Aus Foto oder PDF nachgezeichnet, ", "leer": "Aus selbst gezeichneter Kontur, "}.get(a.get("quelle"), "Aus DXF-Kontur, ") + (f"{deutsch(a['dicke'], 4)} mm dick" if a["art"] == "platte" else "um eine Achse gedreht")]
    (ordner / "anzeige.json").write_text(json.dumps(kopf | {"grob": a["grob"], "herkunft": "zeichnung", "bericht": bericht}))


if __name__ == "__main__":
    auftrag, ordner = sys.argv[1], Path(sys.argv[2])
    try:
        {"laden": laden, "entzerren": entzerren, "koerper": koerper}[auftrag](ordner)
    except Hinweis as e:
        (ordner / "fehler.txt").write_text(str(e))
        sys.exit(2)
