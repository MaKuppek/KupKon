"""Scan- und Netzdateien (STL, OBJ, PLY, 3MF) zu einem geschlossenen, rechenbaren Körper machen.

Aufruf als eigener Prozess: python scan.py laden|koerper ORDNER. Dateien im Ordner:
  roh.npz       eingelesenes Netz in Dateieinheiten
  koerper.npz   repariertes Netz in mm, ausgerichtet; daraus entstehen alle Rechennetze
  referenz.npz  gleichmäßiges Netz mit Flächennummern für Anzeige, Auswahl und Pinsel
"""
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import kern
from kern import Hinweis, deutsch, melde

MAX_DREIECKE = 5_000_000
ARBEIT = 200_000  # so viele Dreiecke genügen für jede Form, mehr kostet nur Zeit


# ---------------------------------------------------------------- Netzwerkzeuge

def normalen(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) / 2
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-30)[:, None], a


def volumen(v, f):
    return float(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6)


def kanten(f):
    """Alle gerichteten Kanten, ihr Dreieck und die Nummer der ungerichteten Kante."""
    e = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    s = np.sort(e, axis=1).astype(np.int64)
    _, nr, anzahl = np.unique(s[:, 0] * (int(f.max()) + 1) + s[:, 1], return_inverse=True, return_counts=True)
    return e, np.tile(np.arange(len(f)), 3), nr, anzahl


def nachbarn(f):
    """Dreieckspaare mit gemeinsamer Kante."""
    _, dr, nr, anzahl = kanten(f)
    folge = np.argsort(nr, kind="stable")
    folge = folge[anzahl[nr[folge]] == 2]
    return dr[folge[::2]], dr[folge[1::2]]


def zusammenhang(anzahl, a, b):
    return connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(anzahl, anzahl)), directed=False)


def raender(v, f):
    """Offene Ränder: Liste von (Umfang, Ebenheitsfehler, Fläche)."""
    e, _, nr, anzahl = kanten(f)
    offen = e[anzahl[nr] == 1]
    if not len(offen):
        return []
    ecken, idx = np.unique(offen, return_inverse=True)
    idx = idx.reshape(-1, 2)
    _, marke = zusammenhang(len(ecken), idx[:, 0], idx[:, 1])
    aus = []
    for m in range(marke.max() + 1):
        k = offen[marke[idx[:, 0]] == m]
        p, q = v[k[:, 0]], v[k[:, 1]]
        c = p.mean(0)
        flaeche = np.linalg.norm(np.cross(p - c, q - c).sum(0)) / 2
        s = np.linalg.svd(p - c, full_matrices=False)[2][2]
        aus.append((float(np.linalg.norm(q - p, axis=1).sum()), float(np.abs((p - c) @ s).max()), float(flaeche)))
    return sorted(aus, reverse=True)


def aufraeumen(v, f):
    """Doppelte Punkte zusammenlegen, entartete und doppelte Dreiecke entfernen."""
    fein = max(np.ptp(v, axis=0).max() * 1e-6, 1e-12)
    _, erste, neu = np.unique(np.round(v / fein).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    v, f = v[erste], neu.reshape(-1)[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    _, i = np.unique(np.sort(f, axis=1), axis=0, return_index=True)
    f = f[np.sort(i)]
    benutzt, g = np.unique(f, return_inverse=True)
    return v[benutzt], g.reshape(-1, 3)


def meshlab(v, f):
    import pymeshlab
    m = pymeshlab.MeshSet(verbose=False)
    m.add_mesh(pymeshlab.Mesh(v, f))
    return m


def ergebnis(m):
    n = m.current_mesh()
    return n.vertex_matrix(), n.face_matrix().astype(np.int64)


def verkleinern(v, f, ziel):
    if len(f) <= ziel:
        return v, f
    m = meshlab(v, f)
    m.meshing_decimation_quadric_edge_collapse(targetfacenum=ziel, preservenormal=True, preserveboundary=True, planarquadric=True)
    return ergebnis(m)


def reparieren(v, f):
    """Geschlossene Oberfläche ohne Überschneidungen, nach außen gerichtet."""
    import pymeshfix
    m = pymeshfix.MeshFix(v, f)
    m.repair()
    v, f = np.asarray(m.points, float), np.asarray(m.faces, np.int64)
    if not len(f) or kanten(f)[3].max() != 2 or (kanten(f)[3] != 2).any():
        raise Hinweis("Der Scan lässt sich nicht zu einem geschlossenen Körper schließen. Scanne das Teil noch einmal rundum oder repariere das Netz in der Scan-App.")
    return (v, f) if volumen(v, f) > 0 else (v, f[:, ::-1])


def gleichmaessig(v, f, h):
    """Neu vernetzen mit Kantenlänge h; scharfe Kanten bleiben, an Rundungen wird es feiner."""
    import pymeshlab
    m = meshlab(v, f)
    m.meshing_isotropic_explicit_remeshing(iterations=6, adaptive=True, targetlen=pymeshlab.PureValue(h), featuredeg=35, checksurfdist=False)
    return ergebnis(m)


# ---------------------------------------------------------------- Einlesen

def laden(ordner):
    import trimesh
    quelle = next(ordner.glob("original.*"))
    melde(ordner, "Scan wird gelesen", 0.1)
    if quelle.suffix == ".3mf":
        with zipfile.ZipFile(quelle) as z:
            if sum(i.file_size for i in z.infolist()) > 800e6:
                raise Hinweis("Die 3MF-Datei ist entpackt zu groß.")
    try:
        netz = trimesh.load(quelle, force="mesh", process=False, skip_materials=True) if quelle.suffix == ".obj" else trimesh.load(quelle, force="mesh", process=False)
        v, f = np.asarray(netz.vertices, float), np.asarray(netz.faces, np.int64)
    except Exception as e:
        raise Hinweis(f"Die Datei lässt sich nicht lesen ({type(e).__name__}). Exportiere sie in der Scan-App neu, am besten als STL oder OBJ.")
    if len(f) < 4 or not np.isfinite(v).all():
        raise Hinweis("Die Datei enthält keine Oberfläche aus Dreiecken. Eine reine Punktwolke musst du in der Scan-App erst in ein Netz (Mesh) umwandeln.")
    if len(f) > MAX_DREIECKE:
        raise Hinweis(f"Der Scan hat {len(f) / 1e6:.1f} Millionen Dreiecke, erlaubt sind {MAX_DREIECKE // 10**6}. Exportiere ihn gröber.".replace(".", ",", 1))
    anzahl = len(f)
    v, f = aufraeumen(v, f)
    v, f = verkleinern(v, f, ARBEIT)
    v, f = aufraeumen(v, f)
    np.savez_compressed(ordner / "roh.npz", v=v, f=f)
    a, b = nachbarn(f)
    teile, marke = zusammenhang(len(f), a, b)
    groesse = np.bincount(marke, normalen(v, f)[1])
    rand = raender(v, f[marke == groesse.argmax()])
    gr = float(np.ptp(v, axis=0).max())
    kopf = {"kasten": [v.min(0).tolist(), v.max(0).tolist()], "dreiecke": anzahl, "stuecke": int((groesse > 0.001 * groesse.max()).sum()), "raender": len(rand),
            "groesster_rand": rand[0][0] if rand else 0, "einheit": "m" if gr < 3 else "mm"}  # Handy-Scans kommen fast immer in Metern
    kern.speichern(ordner / "scan", kopf, ecken=v, index=f)


# ---------------------------------------------------------------- Körper bauen

def glatte_normalen(v, f, runden):
    """Normalen über Nachbarn mitteln, aber nicht über Kanten hinweg. Nimmt dem Scan das Rauschen, nicht die Form."""
    n, a = normalen(v, f)
    x, y = nachbarn(f)
    for _ in range(runden):
        w = np.clip((np.einsum("ij,ij->i", n[x], n[y]) - 0.8) / 0.2, 0, 1)[:, None]  # ab 37 Grad zählt es als Kante
        s = n * a[:, None]
        np.add.at(s, x, w * n[y] * a[y, None])
        np.add.at(s, y, w * n[x] * a[x, None])
        n = s / np.maximum(np.linalg.norm(s, axis=1), 1e-30)[:, None]
    return n


def gekruemmt(c, n, a, m, grenze):
    """Ändert sich die Richtung über die Fläche hinweg gleichmäßig? Dann ist sie ein Streifen einer Rundung, keine Ebene."""
    u = np.linalg.svd(m[None])[2][1:]
    w = np.sqrt(a)[:, None]
    xy = (c - np.average(c, 0, a)) @ u.T
    steigung = np.linalg.lstsq(w * xy, w * (n @ u.T), rcond=None)[0]
    breite = 2 * np.linalg.norm(np.linalg.cholesky(np.cov(xy.T, aweights=a) + 1e-12 * np.eye(2)).T @ steigung, 2)
    return breite > grenze


def abschnitte(v, f, genau, mindest=0.004):
    """Oberfläche in Flächen teilen: erst Ebenen wachsen lassen, der Rest zerfällt an Kanten in gewölbte Flächen."""
    n, (_, a) = glatte_normalen(v, f, 1 if genau else 10), normalen(v, f)
    c, (x, y), diag = v[f].mean(1), nachbarn(f), np.linalg.norm(np.ptp(v, axis=0))
    winkel, dicke = np.radians(3 if genau else 9), (0.001 if genau else 0.006) * diag
    nachbar = [[] for _ in f]
    for i, j in zip(x.tolist(), y.tolist()):
        nachbar[i].append(j)
        nachbar[j].append(i)
    unruhe = np.zeros(len(f))
    schritt = np.arccos(np.clip(np.einsum("ij,ij->i", n[x], n[y]), -1, 1))
    np.maximum.at(unruhe, x, schritt)
    np.maximum.at(unruhe, y, schritt)
    marke, nummer, versucht = np.full(len(f), -1), 0, np.zeros(len(f), bool)

    def wachsen(start, m, ort):
        drin, stapel = {start}, [start]
        while stapel:
            for k in nachbar[stapel.pop()]:
                if k not in drin and marke[k] < 0 and n[k] @ m > np.cos(winkel) and abs((c[k] - ort) @ m) < dicke:
                    drin.add(k)
                    stapel.append(k)
        return np.fromiter(drin, int)

    for s in np.argsort(unruhe):
        if marke[s] >= 0 or versucht[s] or unruhe[s] > winkel:
            continue
        r = wachsen(s, n[s], c[s])
        versucht[r] = True
        if a[r].sum() < mindest * a.sum():
            continue
        m = (n[r] * a[r, None]).sum(0)
        m /= np.linalg.norm(m)
        r2 = wachsen(s, m, np.average(c[r], 0, a[r])) if n[s] @ m > np.cos(winkel) else r
        if a[r2].sum() < mindest * a.sum() or gekruemmt(c[r2], n[r2], a[r2], m, winkel * 0.7):
            continue
        marke[r2] = nummer
        nummer += 1
    # Saum an den Rändern der Ebenen mitnehmen
    for _ in range(0 if genau else 4):
        for i, j in ((x, y), (y, x)):
            wahl = np.nonzero((marke[i] < 0) & (marke[j] >= 0))[0]
            if len(wahl):
                ziel = marke[j[wahl]]
                mitten = np.array([np.average(c[marke == k], 0, a[marke == k]) for k in range(nummer)])
                richt = np.array([(n[marke == k] * a[marke == k, None]).sum(0) for k in range(nummer)])
                richt /= np.linalg.norm(richt, axis=1)[:, None]
                ok = (np.abs(np.einsum("ij,ij->i", c[i[wahl]] - mitten[ziel], richt[ziel])) < dicke) & (np.einsum("ij,ij->i", n[i[wahl]], richt[ziel]) > 0.85)
                marke[i[wahl][ok]] = ziel[ok]
    rest = marke < 0
    glatt = rest[x] & rest[y] & (schritt < np.radians(25 if genau else 35))
    _, teile = zusammenhang(len(f), x[glatt], y[glatt])
    marke[rest] = nummer + teile[rest]
    marke = np.unique(marke, return_inverse=True)[1]
    for _ in range(60):  # winzige Schnipsel an den Nachbarn mit der ähnlichsten Richtung geben
        groesse = np.bincount(marke, a)
        klein = groesse < mindest * a.sum()
        g = marke[x] != marke[y]
        von, nach, naehe = np.r_[marke[x][g], marke[y][g]], np.r_[marke[y][g], marke[x][g]], np.tile(np.einsum("ij,ij->i", n[x][g], n[y][g]), 2)
        wahl = klein[von] & (groesse[nach] > groesse[von])
        if not wahl.any():
            break
        von, nach, naehe = von[wahl], nach[wahl], naehe[wahl]
        folge = np.lexsort((-naehe, von))
        erste = folge[np.unique(von[folge], return_index=True)[1]]
        ziel = np.arange(len(groesse))
        ziel[von[erste]] = nach[erste]
        marke = np.unique(ziel[marke], return_inverse=True)[1]
    return marke + 1


def koerper(ordner):
    """Skalieren, ausrichten, schließen, glätten, in Flächen teilen. Auftrag steht in vorbereitung.json."""
    auftrag = json.loads((ordner / "vorbereitung.json").read_text())
    d = np.load(ordner / "roh.npz")
    v, f, bericht = d["v"] * auftrag["faktor"], d["f"], []
    v = v @ np.array(auftrag["drehung"], float).T
    melde(ordner, "Löcher werden geschlossen", 0.15)
    a, b = nachbarn(f)
    anzahl, marke = zusammenhang(len(f), a, b)
    if anzahl > 1:
        groesse = np.bincount(marke, normalen(v, f)[1])
        weg = int((groesse > 1e-5 * groesse.max()).sum()) - 1
        f = f[marke == groesse.argmax()]
        if weg:
            bericht.append(f"{weg} lose{'s Stück' if weg == 1 else ' Stücke'} entfernt, etwa Tisch oder Hintergrund")
        v, f = aufraeumen(v, f)
    diag, flaeche = float(np.linalg.norm(np.ptp(v, axis=0))), normalen(v, f)[1].sum()
    rand = raender(v, f)
    if rand:
        _, uneben, offen = rand[0]
        if offen > 0.12 * flaeche and uneben > 0.04 * diag:
            raise Hinweis("Dem Scan fehlt eine ganze Seite, der Rand ist dort nicht eben. Scanne auch die Rückseite und setze die Scans in der App zusammen.")
        bericht.append(f"{len(rand)} {'Loch' if len(rand) == 1 else 'Löcher'} geschlossen" + (f", das größte eben über {deutsch(offen / 100)} cm² (vermutlich die Auflage)" if offen > 0.05 * flaeche else ""))
    v, f = reparieren(v, f)
    if auftrag.get("glaetten"):
        import pymeshlab
        melde(ordner, "Oberfläche wird geglättet", 0.35)
        fein = float(np.median(np.linalg.norm(v[f[:, 0]] - v[f[:, 1]], axis=1)))
        v, f = gleichmaessig(v, f, max(fein, diag / 150))
        m = meshlab(v, f)
        m.apply_coord_taubin_smoothing(stepsmoothnum=int(auftrag["glaetten"]) * 12)
        v, f = reparieren(*ergebnis(m))
        bericht.append("Oberfläche geglättet")
    v = v - [*((v.min(0) + v.max(0)) / 2)[:2], v[:, 2].min()]  # steht auf Z = 0, mittig in X und Y
    v, f = verkleinern(v, f, ARBEIT)
    v, f = reparieren(v, f)
    inhalt = volumen(v, f)
    if inhalt < 1e-5 * diag**3:
        raise Hinweis("Der Scan hat kein Volumen, vermutlich wurde nur eine Seite erfasst.")
    np.savez_compressed(ordner / "koerper.npz", v=v, f=f)
    melde(ordner, "Flächen werden erkannt", 0.6)
    h = max(diag / 90, (normalen(v, f)[1].sum() / 30_000 * 2.3) ** 0.5)
    rv, rf = reparieren(*gleichmaessig(v, f, h))
    marke = abschnitte(rv, rf, bool(auftrag.get("genau")))
    np.savez_compressed(ordner / "referenz.npz", v=rv, f=rf, marke=marke)
    kopf = {"volumen": inhalt, "grob": not auftrag.get("genau"), "herkunft": "scan", "bericht": bericht}
    anzeigen(ordner, kopf)
    melde(ordner, "Volumen wird geprüft", 0.8)
    kern.start()
    kern.netz_vernetzen(ordner, diag / 12)  # schlägt das fehl, soll es jetzt auffallen und nicht erst beim Rechnen


def anzeigen(ordner, kopf):
    """Anzeigedaten aus dem Referenznetz; nach jedem Pinselstrich neu."""
    d = np.load(ordner / "referenz.npz")
    v, f, marke = d["v"], d["f"], d["marke"]
    x, y = nachbarn(f)
    e, dr, nr, _ = kanten(f)
    anders = np.zeros(nr.max() + 1, bool)
    folge = np.argsort(nr, kind="stable")
    anders[nr[folge[::2]]] = marke[dr[folge[::2]]] != marke[dr[folge[1::2]]]
    linien = v[e[folge[::2]][anders[nr[folge[::2]]]]]
    richtung = glatte_normalen(v, f, 1 if not kopf["grob"] else 10)
    flaechen = [kern.flaeche_beschreiben(n, v, f[marke == n], netz=richtung[marke == n]) for n in np.unique(marke)]
    ecken, index, fd = kern.trennen(marke, f)
    kopf = kopf | {"oberflaeche": float(normalen(v, f)[1].sum()), "kasten": [v.min(0).tolist(), v.max(0).tolist()], "koerper": 1, "flaechen": flaechen, "netz": True}
    kern.speichern(ordner / "anzeige", kopf, ecken=v[ecken], index=index, flaeche=fd, kanten=linien)
    return kopf


def pinseln(ordner, dreiecke):
    """Angemalte Dreiecke zu einer neuen Fläche machen. Liefert ihre Nummer."""
    d = np.load(ordner / "referenz.npz")
    marke = d["marke"].copy()
    neu = int(marke.max()) + 1
    marke[dreiecke] = neu
    np.savez_compressed(ordner / "referenz.npz", v=d["v"], f=d["f"], marke=marke)
    kopf = json.loads((ordner / "anzeige.json").read_text())
    anzeigen(ordner, {k: kopf[k] for k in ("volumen", "grob", "herkunft", "bericht")})
    return neu


if __name__ == "__main__":
    auftrag, ordner = sys.argv[1], Path(sys.argv[2])
    try:
        {"laden": laden, "koerper": koerper}[auftrag](ordner)
    except Hinweis as e:
        (ordner / "fehler.txt").write_text(str(e))
        sys.exit(2)
