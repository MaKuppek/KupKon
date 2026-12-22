"""Rechenkern: Geometrie laden, vernetzen, mit CalculiX lösen, auswerten.

Läuft immer als eigener Prozess (python kern.py laden|rechnen ORDNER), damit die
Weboberfläche ihn abbrechen und begrenzen kann. Einheiten: N, mm, MPa, t, s.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import gmsh
import numpy as np
from scipy.spatial import cKDTree

MAX_KNOTEN = 220_000  # mehr passt nicht in die 8 GB des Containers
ZIEL = {"schnell": 25_000, "normal": 70_000, "fein": 170_000}  # angestrebte Knotenzahl
JE_KREIS = 22  # Elemente auf einem vollen Kreisumfang
GROB = 1.6  # so viel gröber ist das Vergleichsnetz
STEIGT = 1.05  # ab diesem Verhältnis fein/grob gilt eine Spannung als weiter steigend
GROSS = 40  # ab so vielen Körpern wird eine Baugruppe in Einzelteile zerlegt statt als ein Modell geladen


ZULETZT = {}  # vom letzten vernetzen(): Körper je Tetraeder, innere Trennflächen; nach fugen_oeffnen(): Kontakte


class Hinweis(Exception):
    """Fehler, dessen Text für den Anwender gedacht ist."""


def melde(ordner, text, anteil):
    tmp = Path(ordner) / "stand.tmp"
    tmp.write_text(json.dumps({"text": text, "anteil": anteil}))
    tmp.replace(Path(ordner) / "stand.json")


# ---------------------------------------------------------------- Geometrie und Netz

def je_kreis_faktor(je_kreis):
    """Das grobe Vergleichsnetz ist auch an Druckstellen gröber."""
    return JE_KREIS / je_kreis


def start():
    if gmsh.isInitialized():  # nie auf Resten eines abgebrochenen Laufs aufbauen
        gmsh.finalize()
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("General.NumThreads", 4)
    gmsh.option.setString("Geometry.OCCTargetUnit", "MM")


def masse():
    """Volumen und Oberfläche aus dem CAD-Modell."""
    v = sum(gmsh.model.occ.getMass(3, t) for _, t in gmsh.model.getEntities(3))
    a = sum(gmsh.model.occ.getMass(2, t) for _, t in gmsh.model.getEntities(2))
    return v, a


def netzweite(v, a, feinheit):
    """Kantenlänge, mit der das feine Netz ungefähr die Zielzahl an Knoten trifft."""
    ziel = ZIEL[feinheit]
    h = (11.5 * v / ziel) ** (1 / 3)
    dicke = 2 * v / a  # mittlere Wandstärke; dünne Wände brauchen Elemente in dieser Größe
    h = max(min(h, dicke), (11.5 * v / (2 * ziel)) ** (1 / 3))
    while knotenzahl(v, a, h) > 0.85 * MAX_KNOTEN:
        h *= 1.03
    return h


def knotenzahl(v, a, h):
    return 4.6 * v / h**3 + 8 * a / h**2  # an eigenen Netzen angepasst


def schaetzen(teil, feinheit):
    """Knotenzahl und Arbeitsspeicher (GB) vor dem Start; Speicher an eigenen Läufen angepasst."""
    v, a = teil["volumen"], teil["oberflaeche"]
    h = netzweite(v, a, feinheit)
    rund = sum(40 * f["flaeche"] * max(0, (JE_KREIS / (2 * np.pi * f["radius"])) ** 2 - 1 / h**2)
               for f in teil["flaechen"] if "radius" in f)  # um Bohrungen und Radien wird das Netz feiner
    knoten = knotenzahl(v, a, h) + rund
    return int(knoten), round(3 * (knoten / 120_000) ** 1.35, 1)


def vernetzen(h, je_kreis, ordnung=2, gerade=False, stellen=()):
    """Tetraedernetz. Liefert Knoten, Tetraeder, Oberflächendreiecke (nach außen gedreht), Flächennummern."""
    o = gmsh.option.setNumber
    gmsh.model.mesh.clear()
    o("Mesh.MeshSizeMax", h)
    o("Mesh.MeshSizeMin", h / 12)
    feld = gmsh.model.mesh.field  # um Druckstellen herum feiner: stellen = [(Ort, Radius)]
    for nr in feld.list():
        feld.remove(nr)
    if stellen:
        kugeln = []
        for ort, r in stellen:
            k = feld.add("Ball")
            for name, wert in zip(("XCenter", "YCenter", "ZCenter", "Radius", "Thickness", "VIn", "VOut"),
                                  (*ort, 1.3 * r, 4 * h, min(h, max(r / 2.5 * je_kreis_faktor(je_kreis), h / 12)), h)):
                feld.setNumber(k, name, float(wert))
            kugeln.append(k)
        k = feld.add("Min")
        feld.setNumbers(k, "FieldsList", kugeln)
        feld.setAsBackgroundMesh(k)
    o("Mesh.MeshSizeFromCurvature", je_kreis)
    o("Mesh.ElementOrder", ordnung)
    o("Mesh.SecondOrderLinear", int(gerade))
    o("Mesh.HighOrderOptimize", 0 if gerade or ordnung == 1 else 1)
    for algo in (1, 10):
        o("Mesh.Algorithm3D", algo)
        try:
            gmsh.model.mesh.generate(3)
            break
        except Exception as e:
            gmsh.model.mesh.clear()
            fehler = e
    else:
        raise Hinweis("Das Teil lässt sich nicht vernetzen. Häufig sind winzige oder sich "
                      f"überschneidende Flächen schuld. Meldung von Gmsh: {fehler}")
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    if len(tags) > MAX_KNOTEN:
        raise Hinweis(f"Das Netz hätte {len(tags) // 1000}.000 Punkte, erlaubt sind {MAX_KNOTEN // 1000}.000. Wähle eine "
                      "gröbere Stufe oder entferne kleine Details wie Gewinde und Gravuren im CAD.")
    xyz = xyz.reshape(-1, 3)
    nr = np.zeros(int(tags.max()) + 1, np.int64)
    nr[tags.astype(np.int64)] = np.arange(len(tags))
    breite = 4 if ordnung == 1 else 10
    je = [(v, gmsh.model.mesh.getElementsByType(4 if ordnung == 1 else 11, v)[1].astype(np.int64)) for _, v in gmsh.model.getEntities(3)]
    tet = nr[np.concatenate([e for _, e in je])].reshape(-1, breite)
    koerper = np.concatenate([np.full(len(e) // breite, v) for v, e in je])
    if not len(tet):
        raise Hinweis("Aus dem Teil ließ sich kein Volumennetz bilden.")
    dreiecke, flaeche = [], []
    for _, f in gmsh.model.getEntities(2):
        d = gmsh.model.mesh.getElementsByType(2 if ordnung == 1 else 9, f)[1]
        d = nr[d.astype(np.int64)].reshape(-1, 3 if ordnung == 1 else 6)
        dreiecke.append(d)
        flaeche.append(np.full(len(d), f))
    dreiecke, flaeche = np.vstack(dreiecke), np.concatenate(flaeche)

    # Jedes Dreieck seinem Tetraeder zuordnen: innere Trennflächen weglassen, Rest nach außen drehen
    n = len(xyz)
    def schluessel(d):
        d = np.sort(d, axis=1)
        return (d[:, 0] * n + d[:, 1]) * n + d[:, 2]
    seiten = np.vstack([tet[:, [0, 1, 2]], tet[:, [0, 1, 3]], tet[:, [0, 2, 3]], tet[:, [1, 2, 3]]])
    gegen = np.concatenate([tet[:, 3], tet[:, 2], tet[:, 1], tet[:, 0]])
    k = schluessel(seiten)
    folge = np.argsort(k)
    k = k[folge]
    kd = schluessel(dreiecke[:, :3])
    links, rechts = np.searchsorted(k, kd), np.searchsorted(k, kd, "right")
    aussen = rechts - links == 1
    fuge, fuge_flaeche = dreiecke[rechts - links == 2], flaeche[rechts - links == 2]  # Fugen zwischen zwei Körpern
    dreiecke, flaeche, links = dreiecke[aussen], flaeche[aussen], links[aussen]
    p = xyz[dreiecke[:, :3]]
    innen = xyz[gegen[folge[links]]] - p[:, 0]
    falsch = np.einsum("ij,ij->i", np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), innen) > 0
    tausch = [0, 2, 1] if ordnung == 1 else [0, 2, 1, 5, 4, 3]
    dreiecke[falsch] = dreiecke[falsch][:, tausch]

    benutzt = np.unique(tet)
    neu = np.full(n, -1)
    neu[benutzt] = np.arange(len(benutzt))
    ZULETZT.clear()
    ZULETZT.update(koerper=koerper, innen=neu[fuge], innen_flaeche=fuge_flaeche)
    return xyz[benutzt], neu[tet], neu[dreiecke], flaeche


def flaeche_beschreiben(nr, p, d, netz=None):
    """Ebene, Bohrung, Zapfen oder Freiform. Nach außen zeigt, was die Dreiecke sagen. netz: geglättete Normalen eines Scans."""
    scan = netz is not None
    nr = int(nr)
    e = p[d]
    n = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]) / 2
    a = np.linalg.norm(n, axis=1)
    ok = a > 1e-12
    n, a, e = n[ok] / a[ok, None], a[ok], e[ok]
    info = {"nr": nr, "flaeche": float(a.sum()), "mitte": (e.mean(1) * a[:, None]).sum(0) / a.sum()}
    summe = (n * a[:, None]).sum(0) / a.sum()
    if np.linalg.norm(summe) > (0.985 if scan else 0.99999):  # ein Scan ist nie ganz eben
        summe /= np.linalg.norm(summe)
        info |= {"art": "ebene", "normale": summe}
    else:
        if scan:
            genau, grenze, rund = netz[ok] * np.sqrt(len(a) * a / a.sum())[:, None], 0.15, 0.1
        else:
            _, _, uv = gmsh.model.mesh.getNodes(2, nr, includeBoundary=True, returnParametricCoord=True)
            genau, grenze, rund = gmsh.model.getNormal(nr, uv).reshape(-1, 3), 1e-4, 0.005  # exakt, Dreiecke wären leicht gekippt
        _, s, vt = np.linalg.svd(genau / np.sqrt(len(genau)), full_matrices=False)
        achse, art = vt[2], "freiform"
        if s[2] < grenze:  # alle Normalen senkrecht zu einer Achse: Zylinder?
            u, v = vt[0], vt[1]
            q = p[np.unique(d)]
            x, y = q @ u, q @ v
            m = np.c_[2 * x, 2 * y, np.ones(len(x))]
            (cx, cy, c), *_ = np.linalg.lstsq(m, x**2 + y**2, rcond=None)
            r = float(np.sqrt(max(c + cx**2 + cy**2, 0)))
            # beim Scan zählen 90 % der Punkte, Ausreißer sind normal
            if r > 0 and np.quantile(np.abs(np.hypot(x - cx, y - cy) - r), 0.9 if scan else 1) < rund * r and r < (1.5 if scan else 5) * np.ptp(q, axis=0).max():
                mitten = e.mean(1)
                nach_aussen = ((mitten @ u - cx) * (n @ u) + (mitten @ v - cy) * (n @ v)) @ a
                laenge = np.ptp(q @ achse)
                voll = a.sum() / (2 * np.pi * r * laenge) > (0.75 if scan else 0.9) if laenge else False
                art = ("bohrung" if voll else "innenradius") if nach_aussen < 0 else ("zapfen" if voll else "aussenradius")
                info |= {"radius": r, "achse": achse}
        info["art"] = art
    return {k: (np.round(v, 6).tolist() if isinstance(v, np.ndarray) else v) for k, v in info.items()}


def netz_vernetzen(ordner, h):
    """Rechennetz aus einem Scan: Oberfläche mit Kantenlänge h, Tetraeder darin, Flächennummern vom Referenznetz."""
    import scan
    k, r = np.load(ordner / "koerper.npz"), np.load(ordner / "referenz.npz")
    for versuch in range(3):
        v, f = scan.gleichmaessig(k["v"], k["f"], h * (1 - 0.08 * versuch))
        v, f = scan.reparieren(v, f)
        gmsh.model.add("netz")
        flaeche = gmsh.model.addDiscreteEntity(2)
        gmsh.model.mesh.addNodes(2, flaeche, np.arange(1, len(v) + 1), v.ravel())
        gmsh.model.mesh.addElementsByType(flaeche, 2, [], (f + 1).ravel())
        gmsh.model.geo.addVolume([gmsh.model.geo.addSurfaceLoop([flaeche])])
        gmsh.model.geo.synchronize()
        for name, wert in (("Mesh.MeshSizeMax", 2 * h), ("Mesh.MeshSizeMin", 0), ("Mesh.ElementOrder", 1), ("Mesh.Algorithm3D", 1), ("Mesh.OptimizeNetgen", 1)):
            gmsh.option.setNumber(name, wert)
        try:
            gmsh.model.mesh.generate(3)
            tags, xyz, _ = gmsh.model.mesh.getNodes()
            tet = gmsh.model.mesh.getElementsByType(4)[1].astype(np.int64).reshape(-1, 4)
            if len(tet):
                break
        except Exception:
            pass
        gmsh.model.remove()
    else:
        raise Hinweis("Aus dem Scan ließ sich kein Rechennetz bilden. Glätte ihn stärker oder wähle eine andere Stufe.")
    nr = np.zeros(int(tags.max()) + 1, np.int64)
    nr[tags.astype(np.int64)] = np.arange(len(tags))
    p, tet = xyz.reshape(-1, 3), nr[tet]
    gmsh.model.remove()
    e = p[tet]
    dreh = np.einsum("ij,ij->i", np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), e[:, 3] - e[:, 0]) < 0
    tet[dreh] = tet[dreh][:, [0, 2, 1, 3]]
    # Oberfläche aus den Tetraedern, nach außen gedreht
    seiten = np.vstack([tet[:, [0, 2, 1]], tet[:, [0, 1, 3]], tet[:, [0, 3, 2]], tet[:, [1, 2, 3]]])
    _, erste, anzahl = np.unique(np.sort(seiten, axis=1), axis=0, return_index=True, return_counts=True)
    d = seiten[erste[anzahl == 1]]
    # Mittelknoten für quadratische Elemente
    n = len(p)
    paare = [(0, 1), (1, 2), (2, 0), (3, 0), (2, 3), (1, 3)]
    alle = np.sort(np.vstack([tet[:, x] for x in paare]), axis=1)
    schluessel, mitte = np.unique(alle[:, 0] * n + alle[:, 1], return_inverse=True)
    if n + len(schluessel) > MAX_KNOTEN:
        raise Hinweis(f"Das Netz hätte {(n + len(schluessel)) // 1000}.000 Punkte, erlaubt sind {MAX_KNOTEN // 1000}.000. Wähle eine gröbere Stufe.")
    tet10 = np.hstack([tet, n + mitte.reshape(6, -1).T])
    rand = [np.searchsorted(schluessel, (s := np.sort(d[:, x], axis=1))[:, 0] * n + s[:, 1]) + n for x in paare[:3]]
    p = np.vstack([p, (p[schluessel // n] + p[schluessel % n]) / 2])
    # Flächennummer vom nächsten Referenzdreieck, das in dieselbe Richtung zeigt
    rn, _ = scan.normalen(r["v"], r["f"])
    dn, _ = scan.normalen(p, d)
    _, nah = cKDTree(r["v"][r["f"]].mean(1)).query(p[d].mean(1), k=min(8, len(rn)))
    gleich = np.einsum("ijk,ik->ij", rn[nah], dn) > 0.6
    wahl = nah[np.arange(len(nah)), np.where(gleich.any(1), gleich.argmax(1), 0)]
    ZULETZT.clear()
    ZULETZT.update(koerper=np.ones(len(tet10), np.int64), innen=np.zeros((0, 6), np.int64), innen_flaeche=np.zeros(0, np.int64))
    return p, tet10, np.column_stack([d, *rand]), r["marke"][wahl]


def trennen(flaeche, *dreiecke):
    """Ecken je CAD-Fläche vervielfachen, damit Kanten in der Anzeige scharf bleiben."""
    d = np.vstack(dreiecke)
    f = np.tile(flaeche, len(dreiecke))
    n = int(d.max()) + 1
    eindeutig, index = np.unique(f[:, None] * n + d, return_inverse=True)
    return eindeutig % n, index.reshape(-1, 3), f


def speichern(pfad, kopf, **felder):
    """Zahlenfelder hintereinander in eine Binärdatei, Beschreibung daneben als JSON."""
    teile, ort = {}, 0
    with open(f"{pfad}.bin", "wb") as f:
        for name, feld in felder.items():
            feld = np.ascontiguousarray(feld, np.uint32 if np.issubdtype(feld.dtype, np.integer) else np.float32)
            f.write(feld.tobytes())
            teile[name] = [ort, int(feld.size), "u" if feld.dtype == np.uint32 else "f"]
            ort += feld.nbytes
    Path(f"{pfad}.json").write_text(json.dumps(kopf | {"felder": teile}))


def kantenlinien():
    """Alle CAD-Kanten als Linienstücke für die Anzeige."""
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    nr = np.zeros(int(tags.max()) + 1, np.int64)
    nr[tags.astype(np.int64)] = np.arange(len(tags))
    l = gmsh.model.mesh.getElementsByType(1)[1].astype(np.int64)
    return xyz.reshape(-1, 3)[nr[l]]


def laden(quelle, ordner):
    """CAD-Datei prüfen, als BREP ablegen und die Anzeige vorbereiten."""
    ordner = Path(ordner)
    start()
    melde(ordner, "Datei wird gelesen", 0.1)
    try:
        gmsh.model.occ.importShapes(str(quelle), highestDimOnly=True)
        gmsh.model.occ.synchronize()
    except Exception as e:
        raise Hinweis(f"Die Datei lässt sich nicht lesen. Meldung von Gmsh: {e}")
    if not gmsh.model.getEntities(3) and gmsh.model.getEntities(2):
        gmsh.model.occ.healShapes(makeSolids=True)
        gmsh.model.occ.synchronize()
    koerper = gmsh.model.getEntities(3)
    if not koerper:
        raise Hinweis("Die Datei enthält keinen geschlossenen Körper, nur Flächen oder Linien. "
                      "Exportiere das Teil im CAD als Volumenkörper.")
    if len(koerper) > GROSS:
        return zerlegen(ordner, koerper)
    namen = {}
    if len(koerper) > 1:
        alte = [(t, (gmsh.model.getEntityName(3, t) or "").rsplit("/", 1)[-1]) for _, t in koerper]
        _, karte = gmsh.model.occ.fragment(koerper[:1], koerper[1:])
        gmsh.model.occ.synchronize()
        for (_, name), kinder in zip(alte, karte):
            for dim, tag in kinder:
                if dim == 3 and name:
                    namen.setdefault(tag, name)
    gmsh.write(str(ordner / "teil.brep"))
    gmsh.model.remove()
    modell_oeffnen(ordner)
    melde(ordner, "Anzeige wird vorbereitet", 0.4)
    v, a = masse()
    kasten = np.array(gmsh.model.getBoundingBox(-1, -1)).reshape(2, 3)
    laenge = np.linalg.norm(kasten[1] - kasten[0])
    p, _, d, f = vernetzen(laenge / 14, 40, ordnung=1)
    # Der CAD-Kern überschätzt das Außenmaß an Rundungen; wo er deutlich über dem Netz liegt, gilt das Netz
    netz = np.array([p.min(0), p.max(0)])
    kasten = np.where(np.abs(kasten - netz) < 0.004 * laenge, kasten, netz)
    flaechen = [flaeche_beschreiben(nr, p, d[f == nr]) for nr in np.unique(f)]
    ecken, index, fd = trennen(f, d)
    kopf = {"volumen": v, "oberflaeche": a, "kasten": kasten.tolist(), "koerper": len(gmsh.model.getEntities(3)),
            "flaechen": flaechen}
    if kopf["koerper"] > 1:
        kopf |= koerper_beschreiben([namen.get(t) for t in sorted(namen)] if len(namen) == kopf["koerper"] else [])
    speichern(ordner / "anzeige", kopf, ecken=p[ecken], index=index, flaeche=fd, kanten=kantenlinien())
    gmsh.finalize()
    return kopf


def teilname(pfad):
    """Teilename aus dem Pfad, den Gmsh aus der STEP-Struktur bildet, z. B. Shapes/100200/ISO 4762 M16 x 110:1/ISO 4762 - M16 x 110ISO."""
    teile = [t for t in (pfad or "").split("/") if t]
    while teile and re.fullmatch(r"(Volumenkörper|Solid|Body|Körper)\s*\d*|\d+|Open CASCADE.*", teile[-1]):
        teile.pop()
    if len(teile) < 2:  # nur "Shapes": ohne Namen
        return ""
    name = re.sub(r":\d+$", "", teile[-1])
    name = re.sub(r"(?<=\d)ISO$", "", name)  # Inventor-Normteile: "ISO 4762 - M16 x 110ISO"
    return re.sub(r"_--$", "", name).strip()[:80]


def zerlegen(ordner, koerper):
    """Große Baugruppe: gleiche Teile über Name und Form erkennen, je Teil ein Modell vorbereiten, Stückliste in zerlegt.json."""
    melde(ordner, "Teile werden erkannt", 0.1)
    gruppen = {}
    for _, t in koerper:
        _, seiten = gmsh.model.getAdjacencies(3, t)
        v = gmsh.model.occ.getMass(3, t)
        a = sum(gmsh.model.occ.getMass(2, s) for s in seiten)
        gruppen.setdefault((f"{v:.5g}", f"{a:.5g}", len(seiten)), []).append((int(t), teilname(gmsh.model.getEntityName(3, t)), v))
    teile = []
    for liste in gruppen.values():
        namen = {}
        for _, n, _ in liste:
            if n:
                namen[n] = namen.get(n, 0) + 1
        if len(namen) > 1:  # gleiche Form, eigene Nummer, z. B. Spiegelteile
            haupt = max(namen, key=namen.get)
            for n in namen:
                teile.append((n, [x for x in liste if x[1] == n or (not x[1] and n == haupt)]))
        else:
            teile.append((next(iter(namen), ""), liste))
    teile.sort(key=lambda x: -x[1][0][2])
    gesehen, ohne = {}, 0
    for i, (n, liste) in enumerate(teile):
        if not n:
            ohne += 1
            n = f"Teil ohne Namen {ohne}"
        if n in gesehen:  # gleicher Name, andere Form
            gesehen[n] += 1
            n = f"{n} ({gesehen[n]})"
        gesehen.setdefault(n, 1)
        teile[i] = (n, liste)
    lagen = [[einbaulage(liste[0][0], x[0]) for x in liste] for _, liste in teile]
    kasten = np.array(gmsh.model.getBoundingBox(-1, -1)).reshape(2, 3)
    ziel = ordner / "teile"
    ziel.mkdir(exist_ok=True)
    gmsh.option.setNumber("Geometry.OCCExportOnlyVisible", 1)
    alle = gmsh.model.getEntities()
    for i, (_, liste) in enumerate(teile):
        gmsh.model.setVisibility(alle, 0)
        gmsh.model.setVisibility([(3, liste[0][0])], 1, recursive=True)
        (ziel / f"{i:03}").mkdir(exist_ok=True)
        gmsh.write(str(ziel / f"{i:03}" / "original.brep"))
    gmsh.finalize()
    stueckliste = []
    for i, (n, liste) in enumerate(teile):
        melde(ordner, f"Teil {i + 1} von {len(teile)}: {n}", 0.15 + 0.85 * i / len(teile))
        unter = ziel / f"{i:03}"
        eintrag = {"name": n, "anzahl": len(liste), "ordner": unter.name, "koerper": [x[0] for x in liste], "lagen": lagen[i]}
        try:
            laden(unter / "original.brep", unter)
        except Hinweis as e:
            eintrag["fehler"] = str(e)
        except Exception as e:  # ein schwieriges Teil darf die Baugruppe nicht verhindern
            eintrag["fehler"] = f"Das Teil ließ sich nicht vorbereiten ({type(e).__name__})."
        stueckliste.append(eintrag)
    melde(ordner, "Gesamtansicht wird zusammengesetzt", 0.99)
    ansicht_bauen(ordner, stueckliste, float(np.linalg.norm(kasten[1] - kasten[0])))
    kopf = {"koerper": len(koerper), "teile": stueckliste}
    (ordner / "zerlegt.json").write_text(json.dumps(kopf, ensure_ascii=False))
    return kopf


def eckpunkte(v):
    """CAD-Eckpunkte eines Körpers in fester Reihenfolge; gleiche Teile liefern sie in gleicher Reihenfolge."""
    return np.array([gmsh.model.getValue(0, t, []) for _, t in gmsh.model.getBoundary([(3, v)], combined=False, oriented=False, recursive=True)])


def einbaulage(erster, weiterer):
    """Drehung R und Verschiebung t, die das erste Exemplar auf ein weiteres legen (Kabsch über die Eckpunkte), als 12 Zahlen."""
    if erster == weiterer:
        return [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
    a, b = eckpunkte(erster), eckpunkte(weiterer)
    if len(a) == len(b) and len(a) >= 3:
        ca, cb = a.mean(0), b.mean(0)
        u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
        d = np.sign(np.linalg.det(vt.T @ u.T)) or 1
        rot = vt.T @ np.diag([1, 1, d]) @ u.T
        t = cb - rot @ ca
        if np.sqrt(((a @ rot.T + t - b) ** 2).sum(1).mean()) < 1e-3 * max(1, np.ptp(a, 0).max()):
            return [*rot.ravel().tolist(), *t.tolist()]
    # Reihenfolge passt nicht: nur verschieben, Schwerpunkt auf Schwerpunkt
    t = np.array(gmsh.model.occ.getCenterOfMass(3, weiterer)) - np.array(gmsh.model.occ.getCenterOfMass(3, erster))
    return [1, 0, 0, 0, 1, 0, 0, 0, 1, *t.tolist()]


def lesen(pfad):
    """Gegenstück zu speichern()."""
    kopf = json.loads(Path(f"{pfad}.json").read_text())
    roh = Path(f"{pfad}.bin").read_bytes()
    return kopf, {n: np.frombuffer(roh, np.uint32 if art == "u" else np.float32, count=anzahl, offset=ort) for n, (ort, anzahl, art) in kopf["felder"].items()}


ANSICHT_DREIECKE = 1_500_000  # mehr schafft ein Browser auf dem Laptop nicht flüssig


def vergroebern(p, d, f, k, zelle):
    """Ecken je CAD-Fläche auf ein Raster ziehen (Vertex-Clustering); zusammengefallene Dreiecke und Kanten entfallen."""
    fe = np.zeros(len(p), np.int64)
    fe[d.ravel()] = np.repeat(f.astype(np.int64), 3)
    raster = np.floor(p / zelle).astype(np.int64)
    _, neu, anzahl = np.unique(np.column_stack([fe, raster]), axis=0, return_inverse=True, return_counts=True)
    neu = neu.ravel()
    q = np.zeros((len(anzahl), 3))
    np.add.at(q, neu, p)
    q /= anzahl[:, None]
    e = neu[d]
    gut = (e[:, 0] != e[:, 1]) & (e[:, 1] != e[:, 2]) & (e[:, 0] != e[:, 2])
    e, f = e[gut], f[gut]
    benutzt, e = np.unique(e, return_inverse=True)
    kr = np.floor(k / zelle).astype(np.int64).reshape(-1, 2, 3)
    lang = (kr[:, 0] != kr[:, 1]).any(1)
    kk = ((kr[lang] + 0.5) * zelle).reshape(-1, 6)
    kk = np.unique(kk, axis=0).reshape(-1, 3) if len(kk) else np.zeros((0, 3))
    return q[benutzt], e.reshape(-1, 3), f, kk


def ansicht_nachholen(ordner):
    """Für eine Baugruppe, die vor der Gesamtansicht eingelesen wurde: Einbaulagen aus der Originaldatei, Anzeigen aus den fertigen Teilen.
    Die Körpernummern in zerlegt.json gelten wieder, weil dieselbe Datei gleich eingelesen wird."""
    z = json.loads((ordner / "zerlegt.json").read_text())
    start()
    gmsh.model.occ.importShapes(str(ordner / "original.step"), highestDimOnly=True)
    gmsh.model.occ.synchronize()
    if len(gmsh.model.getEntities(3)) != z["koerper"]:
        raise Hinweis("Die Originaldatei passt nicht mehr zur Stückliste.")
    for t in z["teile"]:
        t["lagen"] = [einbaulage(t["koerper"][0], k) for k in t["koerper"]]
    kasten = np.array(gmsh.model.getBoundingBox(-1, -1)).reshape(2, 3)
    gmsh.finalize()
    ansicht_bauen(ordner, z["teile"], float(np.linalg.norm(kasten[1] - kasten[0])), lambda t: ordner.parent / t["teil"] / "anzeige" if t.get("teil") else None)
    (ordner / "zerlegt.json").write_text(json.dumps(z, ensure_ascii=False))


def ansicht_bauen(ordner, stueckliste, laenge, anzeige_von=None):
    """Gesamtansicht einer zerlegten Baugruppe aus den Anzeigen der Teile, jedes Exemplar in seiner Einbaulage.
    flaeche = Nummer des Teils in der Stückliste (ab 1), damit ein Klick das Teil findet. Für die Anzeige vergröbert."""
    teile = []
    for nr, t in enumerate(stueckliste, 1):
        pfad = anzeige_von(t) if anzeige_von else ordner / "teile" / t["ordner"] / "anzeige"
        if t.get("fehler") or not pfad or not Path(f"{pfad}.json").exists():
            continue
        _, f = lesen(pfad)
        teile.append((nr, t, f["ecken"].reshape(-1, 3).astype(np.float64), f["index"].reshape(-1, 3).astype(np.int64), f["flaeche"], f["kanten"].reshape(-1, 3).astype(np.float64)))
    if not teile:
        return
    zelle = laenge / 800
    while True:
        grob = [(nr, t, *vergroebern(p, d, f, k, zelle)) for nr, t, p, d, f, k in teile]
        if sum(len(d) * len(t["lagen"]) for _, t, _, d, _, _ in grob) <= ANSICHT_DREIECKE or zelle > laenge / 50:
            break
        zelle *= 1.5
    ecken, index, flaeche, kanten, versatz = [], [], [], [], 0
    for nr, t, p, d, _, k in grob:
        for lage in t["lagen"]:
            rot, ver = np.array(lage[:9]).reshape(3, 3), np.array(lage[9:])
            ecken.append(p @ rot.T + ver)
            kanten.append(k @ rot.T + ver)
            index.append(d + versatz)
            flaeche.append(np.full(len(d), nr))
            versatz += len(p)
    alle = np.vstack(ecken)
    kopf = {"kasten": [alle.min(0).tolist(), alle.max(0).tolist()], "dreiecke": int(sum(len(x) for x in index)), "raster_mm": round(zelle, 2),
            "teile": [{"nr": nr, "ordner": t["ordner"], "name": t["name"], "anzahl": t["anzahl"], "teil": t.get("teil")} for nr, t in enumerate(stueckliste, 1)]}
    speichern(ordner / "ansicht", kopf, ecken=alle, index=np.vstack(index), flaeche=np.concatenate(flaeche), kanten=np.vstack(kanten) if kanten else np.zeros((0, 3)))


def koerper_beschreiben(namen=()):
    """Körper einer Baugruppe mit ihren Flächen und die Fugen, an denen zwei Körper aneinanderliegen."""
    liste, fugen = [], {}
    for i, (_, v) in enumerate(gmsh.model.getEntities(3)):
        _, unten = gmsh.model.getAdjacencies(3, v)
        name = namen[i] if i < len(namen) and namen[i] and not re.match(r"Open CASCADE|\d+$", namen[i]) else f"Körper {i + 1}"
        liste.append({"nr": int(v), "name": name, "volumen": gmsh.model.occ.getMass(3, v), "flaechen": [int(s) for s in unten],
                      "mitte": [round(x, 3) for x in gmsh.model.occ.getCenterOfMass(3, v)]})
    for _, s in gmsh.model.getEntities(2):
        oben, _ = gmsh.model.getAdjacencies(2, s)
        if len(oben) == 2:
            paar = "-".join(str(int(x)) for x in sorted(oben))
            f = fugen.setdefault(paar, {"paar": paar, "koerper": sorted(int(x) for x in oben), "flaechen": [], "flaeche": 0.0})
            f["flaechen"].append(int(s))
            f["flaeche"] += gmsh.model.occ.getMass(2, s)
    return {"koerper_liste": liste, "fugen": list(fugen.values())}


def modell_oeffnen(ordner):
    gmsh.model.add("teil")
    gmsh.model.occ.importShapes(str(Path(ordner) / "teil.brep"), highestDimOnly=True)
    gmsh.model.occ.synchronize()


# ---------------------------------------------------------------- Lager und Lasten

_a, _b = 0.445948490915965, 0.091576213509771
_PUNKTE = np.array([[_a, _a], [1 - 2 * _a, _a], [_a, 1 - 2 * _a], [_b, _b], [1 - 2 * _b, _b], [_b, 1 - 2 * _b]])
_GEWICHTE = np.array([0.223381589678011] * 3 + [0.109951743655322] * 3) / 2


def form6(r, s):
    """Formfunktionen des 6-Knoten-Dreiecks und ihre Ableitungen."""
    t = 1 - r - s
    n = np.array([t * (2 * t - 1), r * (2 * r - 1), s * (2 * s - 1), 4 * r * t, 4 * r * s, 4 * s * t])
    dr = np.array([1 - 4 * t, 4 * r - 1, 0 * r, 4 * (t - r), 4 * s, -4 * s])
    ds = np.array([1 - 4 * t, 0 * r, 4 * s - 1, -4 * r, 4 * r, 4 * (t - s)])
    return n, dr, ds


def normalen_an(p, d, r, s):
    _, dr, ds = form6(r, s)
    return np.cross(np.einsum("i,tij->tj", dr, p[d]), np.einsum("i,tij->tj", ds, p[d]))


def flaechenlast(p, d, spannung):
    """Knotenkräfte aus einer verteilten Last. spannung(x, n) liefert N/mm² an Punkten x mit Normalen n."""
    f = np.zeros_like(p)
    for (r, s), g in zip(_PUNKTE, _GEWICHTE):
        form = form6(r, s)[0]
        n = normalen_an(p, d, r, s)
        da = np.linalg.norm(n, axis=1)
        x = np.einsum("i,tij->tj", form, p[d])
        q = spannung(x, n / da[:, None]) * (da * g)[:, None]
        for i in range(6):
            np.add.at(f, d[:, i], form[i] * q)
    return f


def integral(p, d, wert):
    """Integral von wert(x, n) über die Dreiecke."""
    summe = 0
    for (r, s), g in zip(_PUNKTE, _GEWICHTE):
        n = normalen_an(p, d, r, s)
        da = np.linalg.norm(n, axis=1)
        x = np.einsum("i,tij->tj", form6(r, s)[0], p[d])
        summe = summe + np.tensordot(da * g, wert(x, n / da[:, None]), 1)
    return summe


def naechste_stelle(p, d, ort, anzahl=40):
    """Nächster Punkt der Oberfläche: Abstand, Normale."""
    e = p[d[:, :3]]
    bester = (np.inf, None)
    for i in np.argsort(np.linalg.norm(e.mean(1) - ort, axis=1))[:anzahl]:
        a, b, c = e[i]
        rs = np.linalg.lstsq(np.c_[b - a, c - a], ort - a, rcond=None)[0].clip(0, 1)
        rs /= max(1, rs.sum())
        x = form6(*rs)[0] @ p[d[i]]
        if (abstand := np.linalg.norm(x - ort)) < bester[0]:
            n = normalen_an(p, d[i:i + 1], *rs)[0]
            bester = (float(abstand), n / np.linalg.norm(n))
    return bester


def kraft_am_ort(p, d, f, l, i):
    """Kraft, deren Wirkungslinie genau durch l["ort"] geht.

    „punkt“: verteilt auf eine kleine runde Druckstelle. „abseits“: über die gewählten Flächen, samt Hebelarm.
    Die Verteilung a + w x (x - c) trifft Kraft und Moment exakt, auch wenn das Netz die Druckstelle nur ungefähr abbildet.
    """
    ort = np.array(l["ort"], float)
    if l["wo"] == "abseits":
        t = d[np.isin(f, l["flaechen"])]
        if not len(t):
            raise Hinweis(f"Last {i}: Wähle die Fläche, über die die Kraft ins Teil geht.")
        maske = lambda x, n: np.ones(len(x))
        richtung = l["richtung"]
    else:
        abstand, n0 = naechste_stelle(p, d, ort)
        if abstand > max(1, 0.01 * np.linalg.norm(np.ptp(p, axis=0))):
            raise Hinweis(f"Last {i}: Die Kraftstelle liegt {deutsch(abstand)} mm neben dem Teil. Wähle „abseits über Hebelarm“ oder ändere die Koordinaten.")
        r, t = l["fleck"] / 2, d
        # nur die getroffene Seite, nicht die Rückseite eines dünnen Blechs
        maske = lambda x, n: ((np.linalg.norm(x - ort, axis=1) < r) & (n @ n0 > 0.5)).astype(float)
        richtung = -n0 if l["richtung"] == "senkrecht" else l["richtung"]
    k = np.array(richtung, float)
    k *= l["kraft_N"] / np.linalg.norm(k)
    a = integral(p, t, maske)
    if a < (0.2 * np.pi * r**2 if l["wo"] == "punkt" else 1e-9):
        raise Hinweis(f"Last {i}: Die Druckstelle ist für dieses Netz zu klein. Vergrößere ihren Durchmesser oder rechne feiner.")
    c = integral(p, t, lambda x, n: x * maske(x, n)[:, None]) / a
    j = integral(p, t, lambda x, n: maske(x, n)[:, None, None] * (np.einsum("ij,ij->i", x - c, x - c)[:, None, None] * np.eye(3)
                                                                  - np.einsum("ij,ik->ijk", x - c, x - c)))
    w = np.linalg.solve(j, np.cross(ort - c, k))
    return flaechenlast(p, t, lambda x, n: maske(x, n)[:, None] * (k / a + np.cross(w, x - c)))


def lasten_setzen(p, d, f, lasten):
    """Alle Lasten als Knotenkräfte. Eigengewicht getrennt, weil es am Volumen angreift."""
    kraefte, gewicht = np.zeros_like(p), []
    for i, l in enumerate(lasten, 1):
        if l["art"] == "gewicht":
            r = np.array(l["richtung"], float)
            gewicht.append(r / np.linalg.norm(r))
            continue
        if l["art"] == "traegheit":  # beschleunigt das Teil nach +X, drückt seine Masse nach -X
            r = np.array(l["richtung"], float)
            gewicht.append(-l["beschl_g"] * r / np.linalg.norm(r))
            continue
        if l.get("wo", "flaeche") != "flaeche":
            kraefte += kraft_am_ort(p, d, f, l, i)
            continue
        t = d[np.isin(f, l["flaechen"])]
        if not len(t):
            raise Hinweis(f"Last {i} hat keine gültige Fläche.")
        if l["art"] == "druck":
            q = l["druck_bar"] * 0.1
            kraefte += flaechenlast(p, t, lambda x, n: -q * n)
            continue
        a = integral(p, t, lambda x, n: np.ones(len(x)))
        if l["art"] == "kraft":
            if l["richtung"] == "senkrecht":
                r = -integral(p, t, lambda x, n: n) / a
                if np.linalg.norm(r) < 0.05:
                    raise Hinweis(f"Last {i}: Die Fläche zeigt rundum, „senkrecht“ hebt sich auf. Wähle eine feste Richtung.")
            else:
                r = np.array(l["richtung"], float)
            q = l["kraft_N"] / a * r / np.linalg.norm(r)
            kraefte += flaechenlast(p, t, lambda x, n: np.broadcast_to(q, x.shape))
        else:  # Moment: Schub, der linear mit dem Abstand vom Flächenschwerpunkt wächst
            m = np.array(l["achse"], float)
            m *= l["moment_Nm"] * 1000 / np.linalg.norm(m)
            c = integral(p, t, lambda x, n: x) / a
            j = integral(p, t, lambda x, n: np.einsum("ij,ij->i", x - c, x - c)[:, None, None] * np.eye(3)
                         - np.einsum("ij,ik->ijk", x - c, x - c))
            w = np.linalg.solve(j, m)
            kraefte += flaechenlast(p, t, lambda x, n: np.cross(w, x - c))
    return kraefte, gewicht


def lager_setzen(p, d, f, lager, flaechen):
    """Gesperrte Richtungen je Knoten: Knoten -> Matrix mit orthonormalen Zeilen."""
    zeilen = {}
    ecken = [(0, 0), (1, 0), (0, 1), (.5, 0), (.5, .5), (0, .5)]
    for i, l in enumerate(lager, 1):
        if not np.isin(f, l["flaechen"]).any():
            raise Hinweis(f"Lager {i} hat keine gültige Fläche.")
        for nr in l["flaechen"]:
            t = d[f == nr]
            knoten = np.unique(t)
            if l["art"] == "fest":
                for k in knoten:
                    zeilen.setdefault(k, []).extend(np.eye(3))
                continue
            n = np.zeros_like(p)
            for j, (r, s) in enumerate(ecken):
                np.add.at(n, t[:, j], normalen_an(p, t, r, s))
            achse = flaechen[nr].get("achse")
            if l["art"] == "bohrung" and achse is None:
                raise Hinweis(f"Lager {i}: „Bolzen“ geht nur an runden Flächen.")
            for k in knoten:
                zeilen.setdefault(k, []).append(n[k] / np.linalg.norm(n[k]))
                if l["art"] == "bohrung" and l.get("axial", True):
                    zeilen[k].append(np.array(achse))
    sperre = {}
    for k, z in zeilen.items():
        _, s, vt = np.linalg.svd(np.array(z), full_matrices=False)
        sperre[k] = vt[s > 0.05 * s[0]]
    return sperre


def beweglichkeit(p, sperre):
    """Starrkörperbewegungen, die die Lager nicht verhindern, in Worten."""
    c, l = p.mean(0), np.ptp(p, axis=0).max()
    m = np.vstack([np.hstack([z, np.cross(np.tile((p[k] - c) / l, (len(z), 1)), z)]) for k, z in sperre.items()]) \
        if sperre else np.zeros((1, 6))
    _, s, vt = np.linalg.svd(m.T @ m)
    frei = vt[s < 1e-5 * max(s[0], 1e-30)] if s[0] > 0 else np.eye(6)
    if not len(frei):
        return []
    namen = [f"verschieben in {x}" for x in "XYZ"] + [f"drehen um {x}" for x in "XYZ"]
    anteil = np.linalg.norm(frei, axis=0)
    return [namen[i] for i in range(6) if anteil[i] > 0.3] or ["in einer schrägen Richtung bewegen"]


# ---------------------------------------------------------------- CalculiX

def stoffe_je_tet(fall, koerper):
    """Werkstoffe der Rechnung und Index je Tetraeder. Ohne Zuordnung gilt der Werkstoff der Konstruktion."""
    stoffe, index = [fall["werkstoff"]], np.zeros(len(koerper), np.int64)
    for k, w in (fall.get("koerper_werkstoffe") or {}).items():
        if w not in stoffe:
            stoffe.append(w)
        index[koerper == int(k)] = stoffe.index(w)
    return stoffe, index


FLAECHEN_TET = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))  # Seiten S1 bis S4 eines Tetraeders in CalculiX


def fugen_oeffnen(p, tet, d, f, kontakte, koerper_flaechen):
    """Fugen mit Kontakt auftrennen: Der zweite Körper bekommt eigene Knoten auf der Fuge. Liefert p, tet, d und die Kontaktpaare."""
    innen, innen_f, koerper = ZULETZT["innen"], ZULETZT["innen_flaeche"], ZULETZT["koerper"]
    tet, d, paare = tet.copy(), d.copy(), []
    for k in kontakte:
        a, b = map(int, k["paar"].split("-"))
        tri = innen[np.isin(innen_f, k["flaechen"])]
        if not len(tri):
            continue
        knoten = np.unique(tri)
        karte = np.full(len(p) + len(knoten), -1)
        karte[knoten] = np.arange(len(p), len(p) + len(knoten))
        p = np.vstack([p, p[knoten]])
        um = lambda x: np.where(karte[x] >= 0, karte[x], x)
        tet[koerper == b] = um(tet[koerper == b])
        aussen_b = np.isin(f, koerper_flaechen.get(b, []))
        d[aussen_b] = um(d[aussen_b])
        paare.append({"a": a, "b": b, "seite_a": tri, "seite_b": um(tri), "mu": k["mu"], "knoten": np.r_[knoten, karte[knoten]]})
    return p, tet, d, paare


def schrauben_schneiden(p, tet, d, f, schrauben, koerper_flaechen):
    """Schaft jeder vorgespannten Schraube in der Mitte trennen. Alle Knoten zwischen den Hälften werden verdoppelt;
    Gleichungen koppeln sie mit einem gemeinsamen Versatz entlang der Achse, an dem die Vorspannkraft angreift.
    Weil jeder gemeinsame Knoten getrennt wird, überbrückt kein Element den Schnitt."""
    koerper, tet, d, aus = ZULETZT["koerper"], tet.copy(), d.copy(), []
    for s in schrauben:
        achse, mitte = np.array(s["achse"], float) / np.linalg.norm(s["achse"]), np.array(s["mitte"], float)
        im = koerper == s["koerper"]
        lage = (p[tet[:, :4]].mean(1) - mitte) @ achse
        a, b = im & (lage < 0), im & (lage >= 0)
        gemeinsam = np.intersect1d(np.unique(tet[a]), np.unique(tet[b]))
        if not a.any() or not b.any() or not len(gemeinsam):
            raise Hinweis("Die Schraube ließ sich in der Mitte des Schafts nicht trennen. Prüfe, ob der richtige Körper gewählt ist.")
        karte = np.full(len(p) + len(gemeinsam), -1)
        karte[gemeinsam] = np.arange(len(p), len(p) + len(gemeinsam))
        p = np.vstack([p, p[gemeinsam]])
        um = lambda x: np.where(karte[x] >= 0, karte[x], x)
        tet[b] = um(tet[b])
        oben = np.isin(f, koerper_flaechen.get(s["koerper"], [])) & ((p[d[:, :3]].mean(1) - mitte) @ achse >= 0)
        d[oben] = um(d[oben])
        aus.append({"a": gemeinsam, "b": karte[gemeinsam], "achse": achse, "kraft": s["kraft"], "knoten": np.r_[gemeinsam, karte[gemeinsam]]})
    return p, tet, d, aus


def tet_seiten(tet, auswahl, dreiecke):
    """Element und Seite (1 bis 4), auf denen die Dreiecke liegen; nur Tetraeder aus auswahl."""
    nummern = np.nonzero(auswahl)[0]
    schluessel = {}
    for s, (i, j, k) in enumerate(FLAECHEN_TET, 1):
        for e, ecken in zip(nummern, np.sort(tet[nummern][:, [i, j, k]], axis=1)):
            schluessel[tuple(ecken)] = (e, s)
    aus = [schluessel.get(tuple(x)) for x in np.sort(dreiecke[:, :3], axis=1)]
    if any(x is None for x in aus):
        raise Hinweis("Die Fuge zwischen zwei Körpern ließ sich nicht zuordnen. Rechne die Fuge als fest verbunden.")
    return aus


def zeilen_schreiben(datei, muster, *spalten):
    datei.writelines(muster % z for z in zip(*[s.tolist() for s in spalten]))


def eingabe_schreiben(pfad, p, tet, w, sperre, kraefte, gewicht, moden=0, stoffe=None, kontakte=(), schrauben=()):
    """stoffe: (Liste der Werkstoffe, Index je Tetraeder). kontakte: Paare aus fugen_oeffnen()."""
    roh = tet
    tet = tet[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]] + 1  # Gmsh und CalculiX zählen die letzten zwei Knoten anders
    fest, gleichungen = [], []
    for k, z in sperre.items():
        z = z.copy()  # Gauß-Jordan mit Spaltentausch: je Zeile eine abhängige Richtung
        stufen = []
        for i in range(len(z)):
            j = int(np.argmax(np.abs(z[i])))
            z[i] /= z[i, j]
            for m in range(len(z)):
                if m != i:
                    z[m] -= z[m, j] * z[i]
            stufen.append(j)
        for i, j in enumerate(stufen):
            rest = [(m, z[i, m]) for m in range(3) if m != j and abs(z[i, m]) > 1e-9]
            if rest:
                gleichungen.append((k, [(j, 1.0)] + rest))
            else:
                fest.append((k, j))
    with open(pfad, "w") as o:
        o.write("*NODE,NSET=ALLE\n")
        zeilen_schreiben(o, "%d,%.9g,%.9g,%.9g\n", np.arange(1, len(p) + 1), *p.T)
        for i, s in enumerate(schrauben):  # Hilfsknoten: sein erster Freiheitsgrad ist der Versatz im Schnitt
            o.write(f"*NODE\n{len(p) + 1 + i},0,0,0\n")
            for ka, kb in zip(s["a"] + 1, s["b"] + 1):
                for j in range(3):
                    if abs(s["achse"][j]) > 1e-9:
                        o.write(f"*EQUATION\n3\n{kb},{j + 1},1,{ka},{j + 1},-1,{len(p) + 1 + i},1,{-s['achse'][j]:.9g}\n")
                    else:
                        o.write(f"*EQUATION\n2\n{kb},{j + 1},1,{ka},{j + 1},-1\n")
        o.write("*ELEMENT,TYPE=C3D10,ELSET=TEIL\n")
        zeilen_schreiben(o, "%d" + ",%d" * 10 + "\n", np.arange(1, len(tet) + 1), *tet.T)
        for k, glieder in gleichungen:
            o.write(f"*EQUATION\n{len(glieder)}\n" + ",".join(f"{k + 1},{j + 1},{c:.9g}" for j, c in glieder) + "\n")
        o.write(f"*BOUNDARY\n" + "".join(f"{k + 1},{j + 1}\n" for k, j in fest) if fest else "")
        liste, index = stoffe or ([w], np.zeros(len(tet), np.int64))
        for i, s in enumerate(liste):
            o.write(f"*MATERIAL,NAME=W{i}\n*ELASTIC\n{s['E']},{s['nu']}\n*DENSITY\n{s['dichte'] * 1e-9}\n")
            nummern = np.nonzero(index == i)[0] + 1
            if len(nummern):
                o.write(f"*ELSET,ELSET=K{i}\n" + "".join(",".join(map(str, nummern[j:j + 12].tolist())) + "\n" for j in range(0, len(nummern), 12)))
                o.write(f"*SOLID SECTION,ELSET=K{i},MATERIAL=W{i}\n")
        for j, k in enumerate(kontakte):
            for name, koerper, seite in (("A", k["a"], k["seite_a"]), ("B", k["b"], k["seite_b"])):
                o.write(f"*SURFACE,NAME={name}{j},TYPE=ELEMENT\n" + "".join(f"{e + 1},S{s}\n" for e, s in tet_seiten(roh, ZULETZT["koerper"] == koerper, seite)))
            e_min = min(s["E"] for s in liste)
            steif = 10 * e_min / k["h"]
            o.write(f"*SURFACE INTERACTION,NAME=I{j}\n*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR\n{steif:.6g},{1e-4 * e_min:.6g}\n"
                    f"*FRICTION\n{k['mu']},{steif / 10:.6g}\n*CONTACT PAIR,INTERACTION=I{j},TYPE=SURFACE TO SURFACE\nB{j},A{j}\n")
        schritt = "*STEP" + (",INC=300\n" if kontakte else "\n") + (f"*FREQUENCY,SOLVER=SPOOLES\n{moden}\n" if moden else
                  "*STATIC,SOLVER=SPOOLES\n0.25,1.0,1e-6,0.25\n" if kontakte else "*STATIC,SOLVER=SPOOLES\n")
        if schrauben:  # erst vorspannen, dann die Schnittlänge festhalten und die Lasten aufbringen
            o.write(schritt + "*CLOAD\n" + "".join(f"{len(p) + 1 + i},1,{-s['kraft']:.9g}\n" for i, s in enumerate(schrauben)) + "*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")
            o.write(schritt + "*BOUNDARY,FIXED\n" + "".join(f"{len(p) + 1 + i},1\n" for i in range(len(schrauben))) + "*CLOAD,OP=NEW\n")
        else:
            o.write(schritt)
        k, j = np.nonzero(kraefte)
        if len(k):
            o.write("*CLOAD\n")
            zeilen_schreiben(o, "%d,%d,%.9g\n", k + 1, j + 1, kraefte[k, j])
        for r in gewicht:
            g = np.linalg.norm(r)
            if g:
                o.write("*DLOAD\nTEIL,GRAV,%.9g,%.9g,%.9g,%.9g\n" % (9810 * g, *(r / g)))
        o.write("*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")


def frd_lesen(pfad, n, anzahl=1, letzte=False):
    roh = Path(pfad).read_bytes()
    beginn = max(roh.rfind(b" -4  DISP"), 0) if letzte else 0  # mit Kontakt: nur das Ende der Laststeigerung
    def block(name, spalten, ab=0):
        ort = roh.find(b" -4  " + name, ab)
        if ort < 0:
            raise Hinweis("CalculiX hat kein Ergebnis geliefert.")
        anfang = roh.index(b"\n -1", ort) + 1
        breite = roh.index(b"\n", anfang) + 1 - anfang
        ende = roh.index(b"\n -3", anfang) + 1
        z = np.frombuffer(roh[anfang:ende], "S1").reshape(-1, breite)
        nr = np.ascontiguousarray(z[:, 3:13]).view("S10").ravel().astype(np.int64) - 1
        w = np.ascontiguousarray(z[:, 13:13 + 12 * spalten]).view("S12").astype(float)
        feld = np.zeros((n, spalten))
        feld[nr] = w
        return feld, ende
    aus, ab = [], beginn
    for _ in range(anzahl):  # je Schwingform ein Paar, in der Statik genau eines
        u, ab = block(b"DISP", 3, ab)
        s, ab = block(b"STRESS", 6, ab)
        aus.append((u, s))
    return aus


def loesen(ordner, name, p, tet, w, sperre, kraefte, gewicht, moden=0, stoffe=None, kontakte=(), schrauben=()):
    """Statik: (Verschiebung, Spannung). Mit moden: (Eigenfrequenzen in Hz, Liste solcher Paare)."""
    eingabe_schreiben(ordner / f"{name}.inp", p, tet, w, sperre, kraefte, gewicht, moden, stoffe, kontakte, schrauben)
    # Nur ein Kern: Mit mehreren liefert SPOOLES 2.2 gelegentlich falsche Werte ohne Fehlermeldung.
    lauf = subprocess.run(["ccx", "-i", name], cwd=ordner, capture_output=True, text=True, errors="replace",
                          env=os.environ | {"OMP_NUM_THREADS": "1"})
    fehler = re.findall(r"\*ERROR[^\n]*(?:\n[^\n*]+)?", lauf.stdout)
    if fehler or lauf.returncode:
        if any("jacobian" in x.lower() for x in fehler):
            raise ArithmeticError("jacobian")
        if lauf.returncode in (-9, 137) or "malloc" in lauf.stdout.lower():
            raise Hinweis("Der Arbeitsspeicher reicht für dieses Netz nicht. Wähle eine gröbere Stufe.")
        if kontakte and ("increment size smaller" in lauf.stdout.lower() or "too many cutbacks" in lauf.stdout.lower()):
            raise Hinweis("Die Kontaktrechnung findet kein Gleichgewicht. Meist hält etwas nur über einen Kontakt ohne Reibung oder klafft ganz auf. "
                          "Setze die Fuge auf fest verbunden oder ergänze ein Lager.")
        raise Hinweis("CalculiX ist abgebrochen: " + " ".join((fehler or [lauf.stdout[-300:]])[0].split()))
    if moden:
        zeilen = re.findall(r"^\s+\d+\s+(\S+E\S+)\s+\S+E\S+\s+(\S+E\S+)\s+\S+E\S+\s*$", (ordner / f"{name}.dat").read_text(), re.M)[:moden]
        if len(zeilen) < moden or float(zeilen[0][0]) <= 0:
            raise Hinweis("Die Eigenfrequenzen ließen sich nicht bestimmen. Prüfe die Lager oder rechne weniger Schwingformen.")
        ergebnis = np.array([float(z[1]) for z in zeilen]), frd_lesen(ordner / f"{name}.frd", len(p), moden)
    else:
        u, s = frd_lesen(ordner / f"{name}.frd", len(p) + len(schrauben), letzte=bool(kontakte or schrauben))[0]
        ergebnis = u[:len(p)], s[:len(p)]
    for datei in ordner.glob(f"{name}.*"):
        datei.unlink()
    if moden:
        return ergebnis
    if not np.isfinite(ergebnis[0]).all() or np.abs(ergebnis[0]).max() > 1e6:
        raise Hinweis("Das Teil ist nicht ausreichend gehalten.")
    return ergebnis


def innere_kraefte(p, tet, w, u, stoffe=None):
    """Knotenkräfte, die aus den Verschiebungen folgen, Volumen- und Massenanteil je Knoten. Unabhängig von CalculiX."""
    liste, index = stoffe or ([w], np.zeros(len(tet), np.int64))
    e_, nu, rho = (np.array([s[k] for s in liste])[index] for k in ("E", "nu", "dichte"))
    g, m = (e_ / 2 / (1 + nu))[:, None, None], (e_ * nu / (1 + nu) / (1 - 2 * nu))[:, None, None]
    kraft, volumen, masse = np.zeros_like(p), np.zeros(len(p)), np.zeros(len(p))
    kanten = np.array([(0, 1), (1, 2), (2, 0), (3, 0), (2, 3), (1, 3)])
    nach_rst = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    for i in range(4):
        l = np.full(4, 0.1381966011250105)
        l[i] = 0.5854101966249685
        form = np.r_[l * (2 * l - 1), 4 * l[kanten[:, 0]] * l[kanten[:, 1]]]
        ab = np.zeros((10, 4))
        ab[range(4), range(4)] = 4 * l - 1
        ab[range(4, 10), kanten[:, 0]] = 4 * l[kanten[:, 1]]
        ab[range(4, 10), kanten[:, 1]] = 4 * l[kanten[:, 0]]
        ab = ab @ nach_rst
        jac = np.einsum("ia,eij->eaj", ab, p[tet])
        dv = np.linalg.det(jac) / 24
        grad = np.einsum("eja,ia->eij", np.linalg.inv(jac), ab)
        h = np.einsum("eij,eik->ejk", grad, u[tet])
        spannung = g * (h + h.transpose(0, 2, 1)) + m * np.trace(h, axis1=1, axis2=2)[:, None, None] * np.eye(3)
        np.add.at(kraft, tet, np.einsum("eij,ejk,e->eik", grad, spannung, dv))
        np.add.at(volumen, tet, form * dv[:, None])
        np.add.at(masse, tet, form * (dv * rho)[:, None])
    return kraft, volumen, masse


def gleichgewicht(p, tet, w, u, sperre, kraefte, gewicht, stoffe=None, kontakt=()):
    """Prüft an jedem Knoten innere gegen äußere Kraft. Liefert die Auflagerkraft je gehaltenem Knoten.

    kontakt: Knoten auf Kontaktfugen. Dort wirkt die Kontaktkraft; sie zählt nur in der Summe, die beide Seiten ausgleichen müssen.
    """
    innen, _, masse = innere_kraefte(p, tet, w, u, stoffe)
    aussen = kraefte + sum((masse[:, None] * 1e-9 * 9810 * r for r in gewicht), np.zeros(3))
    rest = innen - aussen
    auflager = {}
    for k, z in sperre.items():
        auflager[k] = z.T @ (z @ rest[k])
        rest[k] -= auflager[k]
    bezug, bezug_arbeit = np.linalg.norm(aussen, axis=1).sum(), np.abs((aussen * u).sum(1)).sum()
    if len(kontakt):  # dazu die Kräfte in den Fugen; mit Vorspannung kann außen ganz ohne Last sein
        bezug += 0.5 * np.linalg.norm(rest[kontakt], axis=1).sum()
        bezug_arbeit += 0.5 * np.abs((rest[kontakt] * u[kontakt]).sum(1)).sum()
        if np.linalg.norm(rest[kontakt].sum(0)) > 0.02 * bezug + 1e-6:
            raise Hinweis("Die Kontrolle des Kräftegleichgewichts an den Kontaktfugen ist fehlgeschlagen. Wähle eine feinere Stufe oder setze die Fuge auf fest verbunden.")
        rest[kontakt] = 0
    # CalculiX schreibt sechs Stellen; so viel Unruhe ergibt allein das Runden
    runden = np.abs(innere_kraefte(p, tet, w, u * 5e-6 * np.random.default_rng(0).choice([-1, 1], u.shape), stoffe)[0]).max()
    # Knotenweise für örtliche Fehler; die Arbeit der Restkräfte für gleichmäßige, die sich auf viele Knoten verteilen
    arbeit = abs((rest * u).sum()) / max(bezug_arbeit, 1e-30)
    if np.abs(rest).max() > 5 * runden + 1e-3 * bezug or arbeit > 0.01:
        raise Hinweis("Die Kontrolle des Kräftegleichgewichts ist fehlgeschlagen, das Ergebnis wäre falsch. "
                      "Starte die Rechnung noch einmal oder wähle eine andere Stufe.")
    return auflager


# ---------------------------------------------------------------- Auswertung

def bewerten(s, w):
    """Maßgebende Spannung, Hauptspannung mit dem größten Betrag und Ausnutzung des Werkstoffs (1 = Grenze)."""
    xx, yy, zz, xy, yz, zx = s.T
    mises = np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy**2 + yz**2 + zx**2))
    haupt = np.linalg.eigvalsh(np.stack([xx, xy, zx, xy, yy, yz, zx, yz, zz], 1).reshape(-1, 3, 3))
    groesste = np.where(haupt[:, 2] >= -haupt[:, 0], haupt[:, 2], haupt[:, 0])
    if w.get("sproede"):
        zug, druck = np.maximum(haupt[:, 2], 0) / w["Rm"], np.maximum(-haupt[:, 0], 0) / w["Rd"]
        return np.where(zug >= druck, haupt[:, 2], -haupt[:, 0]), groesste, np.maximum(zug, druck)
    return mises, groesste, mises / w["Re"]


def bewerten_je_stoff(s, stoffe, knoten):
    """Wie bewerten(), aber jeder Knoten mit dem Werkstoff seiner Körper; an Fugen zählt der höher ausgelastete."""
    sigma, haupt, aus = np.zeros(len(s)), np.zeros(len(s)), np.full(len(s), -1.0)
    for w, k in zip(stoffe, knoten):
        if not len(k):
            continue
        a, b, c = bewerten(s[k], w)
        mehr = c > aus[k]
        sigma[k[mehr]], haupt[k[mehr]], aus[k[mehr]] = a[mehr], b[mehr], c[mehr]
    return sigma, haupt, np.maximum(aus, 0)


def scharfe_kanten(p, d, f, gelagert):
    """CAD-Kanten, an denen die Spannung rechnerisch unendlich werden kann: {(Fläche, Fläche): Knoten}."""
    seiten = [(0, 1, 3, 2, (.5, 0)), (1, 2, 4, 0, (.5, .5)), (2, 0, 5, 1, (0, .5))]
    mitte = np.concatenate([d[:, m] for _, _, m, _, _ in seiten])
    rand = np.vstack([d[:, [a, b]] for a, b, *_ in seiten])
    gegen = np.concatenate([d[:, c] for *_, c, _ in seiten])
    n = np.vstack([normalen_an(p, d, *rs) for *_, rs in seiten])
    n /= np.linalg.norm(n, axis=1)[:, None]
    ff = np.tile(f, 3)
    folge = np.argsort(mitte, kind="stable")
    a, b = folge[::2], folge[1::2]
    if len(folge) % 2 or not (mitte[a] == mitte[b]).all():
        return {}
    grenze = ff[a] != ff[b]
    a, b = a[grenze], b[grenze]
    winkel = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", n[a], n[b]), -1, 1)))
    innen = np.einsum("ij,ij->i", n[a], p[gegen[b]] - p[mitte[b]]) > 0
    lagerrand = np.isin(ff[a], gelagert) != np.isin(ff[b], gelagert)
    kanten = {}
    for i in np.nonzero((winkel > 15) & innen | lagerrand)[0]:
        paar = tuple(sorted((int(ff[a[i]]), int(ff[b[i]]))))
        eintrag = kanten.setdefault(paar, {"lager": bool(lagerrand[i]), "knoten": set()})
        eintrag["knoten"].update([int(mitte[a[i]]), *rand[a[i]].tolist()])
    return kanten


def kugelmaximum(baum, werte, punkte, radius):
    return np.array([werte[i].max() if len(i) else 0.0 for i in baum.query_ball_point(punkte, radius)])


def wert_am_ort(p, d, werte, ort):
    """Wert auf der Oberfläche am nächstgelegenen Punkt, im 6-Knoten-Dreieck interpoliert."""
    e = p[d[:, :3]]
    nah = np.argsort(np.linalg.norm(e.mean(1) - ort, axis=1))[:12]
    bester = (np.inf, 0.0)
    for i in nah:
        a, b, c = e[i]
        rs = np.linalg.lstsq(np.c_[b - a, c - a], ort - a, rcond=None)[0].clip(0, 1)
        rs /= max(1, rs.sum())
        form = form6(*rs)[0]
        bester = min(bester, (float(np.linalg.norm(form @ p[d[i]] - ort)), float(form @ werte[d[i]])))
    return bester[1]


def deutsch(x, stellen=3):
    return f"{x:.{stellen}g}".replace(".", ",")


def wandstaerke(p, d, k, normalen):
    """Materialstärke senkrecht unter Knoten k und der Punkt auf der Gegenseite. Bei Kanten zählt die dünnere Richtung."""
    e, beste = p[d[:, :3]], (np.inf, None)
    for n in normalen:
        start, u, v = p[k] - 1e-4 * n, e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]
        q = np.cross(-n, v)
        det = np.einsum("ij,ij->i", u, q)
        with np.errstate(divide="ignore", invalid="ignore"):
            s = start - e[:, 0]
            a = np.einsum("ij,ij->i", s, q) / det
            r = np.cross(s, u)
            b = r @ -n / det
            t = np.einsum("ij,ij->i", v, r) / det + 1e-4  # Startpunkt lag knapp unter der Oberfläche
            treffer = (np.abs(det) > 1e-12) & (a >= -1e-6) & (b >= -1e-6) & (a + b <= 1 + 1e-6) & (t > 1e-2)
        if treffer.any() and t[treffer].min() < beste[0]:
            beste = (float(t[treffer].min()), p[k] - n * t[treffer].min())
    return beste


def vorschlag(stelle, ausnutzung, fall, radius, dicke=None, dicke_min=None):
    """Ursache und konkreter Vorschlag. Faustregeln, bewusst einfach gehalten."""
    soll, w = fall["soll"], fall["werkstoff"]
    noetig = ausnutzung * soll
    if noetig <= 1:
        return "Kein Handlungsbedarf, die Soll-Sicherheit ist erreicht."
    saetze = []
    if stelle in ("innenradius", "ausrundung"):
        saetze.append(f"Radius vergrößern, zum Beispiel von R{deutsch(radius)} auf R{deutsch(2 * radius)}." if radius else "Radius vergrößern.")
    elif stelle == "innenecke":
        saetze.append("Innenecke ausrunden, so groß wie es der Bauraum zulässt.")
    elif stelle == "bohrung":
        saetze.append("Mehr Material um die Bohrung lassen oder sie aus dem hoch belasteten Bereich rücken.")
    elif stelle == "lager":
        saetze.append("Übergang zur Befestigung verstärken, etwa mit einer Rippe.")
    else:
        saetze.append("Rippe in Kraftrichtung setzen.")
    saetze.append(f"Oder hier dicker bauen: mindestens rund {deutsch(np.ceil(dicke_min * 2) / 2)} statt {deutsch(dicke)} mm." if dicke_min else
                  f"Oder rund {np.ceil((noetig ** 0.5 - 1) * 20) * 5:.0f} % dicker bauen.")
    besser = [a for a in fall.get("alternativen", []) if a["Re"] >= noetig * w.get("Re", 1e9)]
    if besser and not w.get("sproede"):
        a = min(besser, key=lambda a: a["Re"])
        saetze.append(f"Oder festerer Werkstoff: {a['name']} (Streckgrenze {a['Re']:.0f} MPa).")
    return " ".join(saetze)


URSACHE = {"innenradius": "Kerbwirkung am Innenradius", "ausrundung": "Kerbwirkung an der Ausrundung",
           "bohrung": "Kerbwirkung an der Bohrung", "innenecke": "Scharfe Innenecke", "lager": "Übergang zur Befestigung",
           "last": "Krafteinleitung", "frei": "Hohe Biegung oder dünner Querschnitt"}


def auswerten(fall, flaechen, fein, grob, dicke, bewertung=None):
    p, _, d, f, u, s = fein
    pg, _, dg, _, ug, sg = grob
    w, soll = fall["werkstoff"], fall["soll"]
    bewertung = bewertung or (lambda x: bewerten(x, w))
    sigma, haupt, aus = bewertung(s)
    aus_g = bewertung(sg)[2]
    ob, ob_g = np.unique(d), np.unique(dg)
    baum, baum_g = cKDTree(p[ob]), cKDTree(pg[ob_g])
    kante = np.linalg.norm(p[d[:, 0]] - p[d[:, 1]], axis=1)
    h = np.zeros(len(p))  # örtliche Elementgröße
    for i in range(6):
        np.maximum.at(h, d[:, i], kante)
    gelagert = sorted({x for l in fall["lager"] for x in l["flaechen"]})
    belastet = {x for l in fall["lasten"] if l["art"] in ("kraft", "moment") for x in l["flaechen"] if l.get("wo") != "punkt"}
    druckstellen = [(np.array(l["ort"], float), l["fleck"] / 2) for l in fall["lasten"] if l.get("wo") == "punkt"]
    kanten = scharfe_kanten(p, d, f, gelagert)

    # Kanten, deren Spannung mit feinerem Netz weiter steigt, aus der Bewertung nehmen
    zone, spitzen_kanten = np.zeros(len(p), bool), []
    for paar, k in kanten.items():
        kn = np.array(sorted(k["knoten"]))
        wf = kugelmaximum(baum, aus[ob], p[kn], 0.5 * h[kn])
        wg = kugelmaximum(baum_g, aus_g[ob_g], p[kn], GROB * h[kn])
        if wf.max() > STEIGT * wg.max():
            abstand, i = cKDTree(p[kn]).query(p[ob])
            # fester Abstand wie bei der Strukturspannung an Schweißnähten (0,4 x Dicke), mindestens zwei Elemente
            zone[ob[abstand < np.maximum(2 * h[kn][i], 0.4 * dicke)]] = True
            j = int(np.argmax(wf))
            spitzen_kanten.append({"wert": wf[j], "anstieg": wf.max() / max(wg.max(), 1e-30), "ort": p[kn[j]], "lager": k["lager"]})

    diag = np.linalg.norm(np.ptp(p, axis=0))
    gut = ob[~zone[ob]]
    if not len(gut):
        raise Hinweis("Das Teil ist zu klein im Verhältnis zum Netz. Wähle eine feinere Stufe.")
    masse_max = aus[gut].max()
    gut_g = ob_g[~zone[ob[baum.query(pg[ob_g])[1]]]]
    baum_gut = cKDTree(pg[gut_g])

    flaechen_von = {}
    def flaechen_an(k):
        if not flaechen_von:
            for t, nr in zip(d, f):
                for x in t:
                    flaechen_von.setdefault(int(x), set()).add(int(nr))
        return flaechen_von[int(k)]
    innenecken = [x for k in kanten.values() if not k["lager"] for x in k["knoten"]]
    lagerrand = [x for k in kanten.values() if k["lager"] for x in k["knoten"]]
    def nah(k, menge):
        return bool(menge) and np.linalg.norm(p[menge] - p[k], axis=1).min() < 4 * h[k]

    stellen, frei = [], np.ones(len(gut), bool)
    for k_lokal in np.argsort(-aus[gut]):
        k = gut[k_lokal]
        if aus[k] < 0.35 * masse_max or masse_max <= 0:
            break
        if not frei[k_lokal]:
            continue
        nachbarn = np.array(ob[baum.query_ball_point(p[k], 2.5 * h[k])])
        nachbarn = nachbarn[~zone[nachbarn]]
        if aus[nachbarn].max() > aus[k] * 1.0001:
            continue  # nur Ausläufer einer anderen Stelle
        frei &= np.linalg.norm(p[gut] - p[k], axis=1) > 0.12 * diag
        an = [flaechen[x] for x in flaechen_an(k)]
        radius, art = None, "frei"
        rund = [x for x in an if x["art"] in ("bohrung", "innenradius")]
        if rund:
            art, radius = rund[0]["art"], rund[0]["radius"]
        elif any(x.get("cad") == "Torus" for x in an):
            art = "ausrundung"
        elif nah(k, innenecken):
            art = "innenecke"
        elif nah(k, lagerrand):
            art = "lager"
        elif {x["nr"] for x in an} & belastet or any(np.linalg.norm(p[k] - o) < 1.5 * r for o, r in druckstellen):
            art = "last"
        for x in an:  # ein Radius oder eine Bohrung zählt als eine Stelle
            if x["art"] in ("bohrung", "innenradius") or x.get("cad") == "Torus":
                frei &= ~np.isin(gut, d[f == x["nr"]])
        ursache = URSACHE[art] + (f" (Ø {deutsch(2 * radius, 4)})" if art == "bohrung" else f" (R{deutsch(radius)})" if radius else "")
        seite = "Zug" if haupt[k] >= 0 else "Druck"
        gleich = next((x for x in stellen if (x["ursache"], x["seite"]) == (ursache, seite) and aus[k] * soll > 0.85 * x["auslastung"]), None)
        if gleich:
            gleich["orte"].append(p[k].tolist())
            continue
        if len(stellen) == 5:
            continue
        # örtlicher Höchstwert gegen örtlichen Höchstwert, Spitzen auch im groben Netz ausgenommen
        vergleich = max(wert_am_ort(pg, dg, aus_g, p[k]), kugelmaximum(baum_gut, aus_g[gut_g], p[[k]], GROB * h[k])[0])
        hier = (d == k).any(1)
        n = normalen_an(p, d[hier], 1 / 3, 1 / 3)
        n = np.array([m / np.linalg.norm(m) for m in (n[f[hier] == x].sum(0) for x in np.unique(f[hier]))])
        # an Bohrungen entscheidet der Randabstand, dort wäre eine „Stärke“ irreführend
        staerke, gegen = (None, None) if art == "bohrung" else wandstaerke(p, d, k, n)
        noetig = None
        if gegen is not None:  # Biegung: Gegenseite hat umgekehrtes Vorzeichen, Spannung fällt mit Dicke²; sonst mit Dicke
            biegung = haupt[ob[baum.query(gegen)[1]]] * haupt[k] < 0
            noetig = float(staerke * (aus[k] * soll) ** (0.5 if biegung else 1))
        stellen.append({
            "dicke": staerke if gegen is not None else None, "dicke_min": noetig,
            "orte": [p[k].tolist()], "spannung": float(sigma[k]), "auslastung": float(aus[k] * soll),
            "sicherheit": float(1 / aus[k]), "seite": seite, "ursache": ursache,
            "vorschlag": vorschlag(art, aus[k], fall, radius, staerke, noetig),
            "abweichung": float(abs(aus[k] - vergleich) / aus[k])})

    spitzen = []
    for x in sorted(spitzen_kanten, key=lambda x: -x["wert"]):
        if len(spitzen) < 3 and x["wert"] > 0.6 * masse_max and \
                all(np.linalg.norm(x["ort"] - y["o"]) > 0.12 * diag for y in spitzen):
            spitzen.append({"o": x["ort"], "ort": x["ort"].tolist(), "anstieg": float(x["anstieg"] - 1), "ecke": not x["lager"], "text":
                            "Rand der Befestigung. In echt gibt die Befestigung etwas nach." if x["lager"] else
                            "Scharfe Innenecke. Ein echter Radius senkt die Spannung, runde sie aus und rechne neu."})
    for x in spitzen:
        del x["o"]

    weg, weg_g = np.linalg.norm(u, axis=1), np.linalg.norm(ug, axis=1)
    k = int(np.argmax(weg))
    kopf = {"sicherheit": float(1 / masse_max) if masse_max > 0 else None, "spannung": float(sigma[gut][np.argmax(aus[gut])]),
            "auslastung": float(masse_max * soll), "verformung": float(weg[k]), "verformung_xyz": u[k].tolist(),
            "verformung_ort": p[k].tolist(), "abweichung_verformung": float(abs(weg[k] - weg_g.max()) / max(weg[k], 1e-30)),
            "abweichung_spannung": stellen[0]["abweichung"] if stellen else 0.0,
            "stellen": stellen, "spitzen": spitzen, "knoten": len(p), "knoten_grob": len(pg), "elemente": len(fein[1]),
            "groesse": "Hauptspannung" if w.get("sproede") else "Vergleichsspannung"}
    ecken, index, _ = trennen(f, d[:, [0, 3, 5]], d[:, [3, 1, 4]], d[:, [5, 4, 2]], d[:, [3, 4, 5]])
    felder = dict(ecken=p[ecken], index=index, weg=u[ecken], auslastung=aus[ecken] * soll, spannung=sigma[ecken],
                  zone=zone[ecken].astype(np.float32))
    # Volumennetz für die Schnittansicht, nur Eckknoten: zeigt die Spannung im Inneren
    eck, tet = np.unique(fein[1][:, :4], return_inverse=True)
    felder |= dict(knoten=p[eck], tet=tet.reshape(-1, 4), kweg=u[eck], kauslastung=aus[eck] * soll, kspannung=sigma[eck], kzone=zone[eck].astype(np.float32))
    return kopf, felder


def beide_netze(ordner, fall, loese):
    """Teil öffnen, grob und fein vernetzen und loese(Name, Text, Anteil, p, tet, d, f, sperre) für jedes Netz aufrufen.

    Liefert (Teil: volumen, flaechen, dicke), [(p, tet, d, f, *Ergebnis), ...] mit dem groben Netz zuerst.
    """
    if not fall["lager"]:
        raise Hinweis("Es fehlt ein Lager. Lege fest, wo das Teil gehalten wird.")
    start()
    anzeige = json.loads((ordner / "anzeige.json").read_text())
    if netz := anzeige.get("netz", False):
        v, a = anzeige["volumen"], anzeige["oberflaeche"]
    else:
        modell_oeffnen(ordner)
        v, a = masse()
    h = netzweite(v, a, fall["feinheit"])
    flaechen = {x["nr"]: x | ({} if netz else {"cad": gmsh.model.getType(2, x["nr"])}) for x in anzeige["flaechen"]}
    druckstellen = [(l["ort"], l["fleck"] / 2) for l in fall["lasten"] if l.get("wo") == "punkt"]
    netze = []
    for i, (name, faktor, kreis, text) in enumerate((("grob", GROB, 14, "Grobes Netz"), ("fein", 1, JE_KREIS, "Feines Netz"))):
        for gerade in (False, True):  # klappt das gekrümmte Netz nicht, mit geraden Kanten wiederholen
            melde(ordner, f"{text} wird erzeugt", 0.03 + 0.3 * i)
            p, tet, d, f = netz_vernetzen(ordner, h * faktor) if netz else vernetzen(h * faktor, kreis, gerade=gerade, stellen=druckstellen)
            ZULETZT["stoffe"] = stoffe_je_tet(fall, ZULETZT["koerper"])
            ZULETZT["kontakte"] = []
            if fall.get("kontakte"):
                p, tet, d, ZULETZT["kontakte"] = fugen_oeffnen(p, tet, d, f, fall["kontakte"], {k["nr"]: k["flaechen"] for k in anzeige.get("koerper_liste", [])})
                kante = float(np.linalg.norm(p[tet[:, 0]] - p[tet[:, 1]], axis=1).mean())
                for k in ZULETZT["kontakte"]:
                    k["h"] = kante
            ZULETZT["schrauben"] = []
            if fall.get("schrauben"):
                p, tet, d, ZULETZT["schrauben"] = schrauben_schneiden(p, tet, d, f, fall["schrauben"], {k["nr"]: k["flaechen"] for k in anzeige.get("koerper_liste", [])})
            sperre = lager_setzen(p, d, f, fall["lager"], flaechen)
            frei = beweglichkeit(p, sperre)
            if frei:
                raise Hinweis("Das Teil ist nicht ganz festgehalten. Es kann sich noch " + ", ".join(frei) +
                              ". Ergänze ein Lager.")
            text2 = f"{text}: {len(p):,} Knoten werden gerechnet".replace(",", ".")
            melde(ordner, text2, 0.12 + 0.36 * i)
            try:
                netze.append((p, tet, d, f, *loese(name, text2, 0.12 + 0.36 * i, p, tet, d, f, sperre)))
                break
            except ArithmeticError:
                if gerade:
                    raise Hinweis("Das Netz enthält verzerrte Elemente. Wähle eine feinere Stufe oder vereinfache das Teil.")
    gmsh.finalize()
    return {"volumen": v, "flaechen": flaechen, "dicke": 2 * v / a}, netze


def rechnen(ordner, fall):
    """Ganze Rechnung mit zwei Netzen. Schreibt ergebnis.json/.bin und gibt den Kopf zurück."""
    ordner, w = Path(ordner), fall["werkstoff"]
    if not fall["lasten"]:
        raise Hinweis("Es fehlt eine Last.")

    def loese(name, text, anteil, p, tet, d, f, sperre):
        kraefte, gewicht = lasten_setzen(p, d, f, fall["lasten"])
        stoffe, kontakte, schrauben = ZULETZT["stoffe"], ZULETZT["kontakte"], ZULETZT["schrauben"]
        if kontakte or schrauben:
            melde(ordner, f"{text}, " + ("mit Kontakt" if kontakte else "mit Vorspannung"), anteil)
        u, s = loesen(ordner, name, p, tet, w, sperre, kraefte, gewicht, stoffe=stoffe, kontakte=kontakte, schrauben=schrauben)
        an_fugen = np.concatenate([k["knoten"] for k in kontakte + schrauben]) if kontakte or schrauben else ()
        masse = innere_kraefte(p, tet, w, np.zeros_like(p), stoffe)[2].sum()
        knoten = [np.unique(tet[stoffe[1] == i]) for i in range(len(stoffe[0]))]
        return u, s, gleichgewicht(p, tet, w, u, sperre, kraefte, gewicht, stoffe, an_fugen), kraefte, gewicht, masse, knoten

    teil, netze = beide_netze(ordner, fall, loese)
    melde(ordner, "Ergebnis wird ausgewertet", 0.93)
    v, dicke = teil["volumen"], teil["dicke"]
    stoffe = ZULETZT["stoffe"][0]
    je_netz = {len(n[0]): n[10] for n in netze}  # Knoten je Werkstoff, das Netz erkennt man an der Knotenzahl
    bewertung = (lambda s: bewerten_je_stoff(s, stoffe, je_netz[len(s)])) if len(stoffe) > 1 else None
    kopf, felder = auswerten(fall, teil["flaechen"], netze[1][:6], netze[0][:6], dicke, bewertung)
    _, _, d, f, _, _, auflager, kraefte, gewicht, masse, _ = netze[1]
    summe = kraefte.sum(0) + sum((g * masse * 1e-9 * 9810 for g in gewicht), np.zeros(3))
    je_lager, rest = [], dict(auflager)
    for l in fall["lager"]:
        knoten = [k for k in np.unique(d[np.isin(f, l["flaechen"])]) if k in rest]
        je_lager.append(sum((rest.pop(k) for k in knoten), np.zeros(3)).tolist())
    kopf |= {"auflager": je_lager, "lastsumme": summe.tolist(), "masse_kg": masse * 1e-6, "kontakt": bool(ZULETZT["kontakte"]), "vorspannung": bool(ZULETZT["schrauben"]),
             "grosse_verformung": kopf["verformung"] > dicke / 2, "fall": fall}
    speichern(ordner / "ergebnis", kopf, **felder)
    return kopf


if __name__ == "__main__":
    auftrag, ordner = sys.argv[1], Path(sys.argv[2])
    try:
        if auftrag == "laden":
            laden(next(ordner.glob("original.*")), ordner)
        elif auftrag == "ansicht":
            ansicht_nachholen(ordner)
        else:
            rechnen(ordner, json.loads((ordner / "fall.json").read_text()))
    except Hinweis as e:
        (ordner / "fehler.txt").write_text(str(e))
        sys.exit(2)
    except MemoryError:
        (ordner / "fehler.txt").write_text("Der Arbeitsspeicher reicht nicht. Wähle eine gröbere Stufe.")
        sys.exit(2)
