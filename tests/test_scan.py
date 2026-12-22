"""Scans und Zeichnungen: künstlich verschlechterte Teile mit bekanntem Soll."""
import io
import json
import math
import sys
from pathlib import Path

import gmsh
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import beispiele  # noqa: E402
import kern  # noqa: E402
import kontur  # noqa: E402
import scan  # noqa: E402
import test_statik as T  # noqa: E402
from test_statik import gmsh_leer  # noqa: E402,F401
from test_web import c, neu, warte  # noqa: E402,F401

GERADE = np.eye(3).tolist()


def netz(zeichnen, h):
    """CAD-Teil als Dreiecksnetz."""
    kern.start()
    zeichnen(gmsh.model.occ)
    gmsh.model.occ.synchronize()
    p, _, d, _ = kern.vernetzen(h, 30, 1)
    gmsh.finalize()
    b, n = np.unique(d, return_inverse=True)
    return p[b], n.reshape(-1, 3)


def verrauscht(v, f, sigma):
    n, e = np.zeros_like(v), scan.normalen(v, f)[0]
    for i in range(3):
        np.add.at(n, f[:, i], e)
    return v + n / np.linalg.norm(n, axis=1)[:, None] * np.random.default_rng(1).normal(0, sigma, len(v))[:, None]


def als_datei(v, f, art="stl"):
    import trimesh
    return trimesh.Trimesh(v, f, process=False).export(file_type=art)


def bauen(ordner, v, f, art="stl", **auftrag):
    (ordner / f"original.{art}").write_bytes(d if isinstance(d := als_datei(v, f, art), bytes) else d.encode())
    scan.laden(ordner)
    (ordner / "vorbereitung.json").write_text(json.dumps({"faktor": 1, "drehung": GERADE, "glaetten": 0, "genau": False} | auftrag))
    scan.koerper(ordner)
    return json.loads((ordner / "scan.json").read_text()), json.loads((ordner / "anzeige.json").read_text())


def ebene(k, *n):
    return [max((x for x in k["flaechen"] if x["art"] == "ebene" and np.dot(x["normale"], n) > 0.95), key=lambda x: x["flaeche"])["nr"]]


def runde(k, art, r, rel=0.04):
    return [x["nr"] for x in k["flaechen"] if x["art"] == art and x["radius"] == pytest.approx(r, rel=rel)]


@pytest.mark.parametrize("art", ["stl", "obj", "ply", "3mf"])
def test_cad_netz_rechnet_wie_cad(tmp_path, art):
    v, f = netz(T.balken, 6)
    _, k = bauen(tmp_path, v, f, art, genau=True)
    assert k["volumen"] == pytest.approx(40000, rel=1e-3) and len(k["flaechen"]) == 6 and not k["grob"]
    if art != "stl":
        return
    e = T.rechne(tmp_path, [{"art": "fest", "flaechen": ebene(k, -1, 0, 0)}], [{"art": "kraft", "flaechen": ebene(k, 1, 0, 0), "richtung": [0, 0, -1], "kraft_N": 500}])
    assert e["verformung"] == pytest.approx(0.9598, rel=0.02) and np.allclose(e["auflager"], [[0, 0, 500]], atol=1)


@pytest.fixture(scope="module")
def winkelnetz():
    return netz(beispiele.haltewinkel, 2)


def test_handyscan_mit_rauschen_und_loechern(tmp_path, winkelnetz):
    """In Metern, 0,15 mm Rauschen, drei Löcher, ein loses Stück: Verformung und Spannung nahe an der CAD-Rechnung."""
    import trimesh
    v, f = winkelnetz
    v = verrauscht(v, f, 0.15)
    mitten, weg = v[f].mean(1), np.zeros(len(f), bool)
    for m in ([40, 30, 12], [0, 45, 60], [70, 5, 0]):
        weg |= np.linalg.norm(mitten - m, axis=1) < 5
    kugel = trimesh.creation.icosphere(2, 8)
    s, k = bauen(tmp_path, np.vstack([v, kugel.vertices + [150, 0, 0]]) / 1000, np.vstack([f[~weg], kugel.faces + len(v)]), faktor=1000)
    assert s["einheit"] == "m" and s["stuecke"] == 2 and s["raender"] == 3
    assert "3 Löcher geschlossen" in k["bericht"][1] and "loses Stück" in k["bericht"][0] and k["grob"]
    assert k["volumen"] == pytest.approx(124331, rel=0.01)
    klein, gross = runde(k, "bohrung", 5.5), runde(k, "bohrung", 8)
    assert len(klein) == 2 and len(gross) == 1
    assert all(x["radius"] < 150 for x in k["flaechen"] if "radius" in x)
    e = T.rechne(tmp_path, [{"art": "fest", "flaechen": klein}, {"art": "gleitend", "flaechen": ebene(k, 0, 0, -1)}],
                 [{"art": "kraft", "flaechen": gross, "richtung": [-1, 0, 0], "kraft_N": 2500}], feinheit="normal")
    assert e["verformung"] == pytest.approx(0.219, rel=0.03) and e["spannung"] == pytest.approx(128.6, rel=0.15)


def test_scan_vom_tisch_wird_unten_geschlossen(tmp_path, winkelnetz):
    v, f = winkelnetz
    _, k = bauen(tmp_path, v, f[v[f].mean(1)[:, 2] > 0.6], glaetten=1)
    assert k["volumen"] == pytest.approx(124331, rel=0.02) and "Auflage" in k["bericht"][0]


def test_halber_scan_wird_abgewiesen(tmp_path, winkelnetz):
    v, f = winkelnetz
    with pytest.raises(kern.Hinweis, match="fehlt eine ganze Seite"):
        bauen(tmp_path, v, f[scan.normalen(v, f)[0] @ [1, -1, 0.3] > 0])


def test_ausrichten_und_kaputte_dateien(tmp_path, winkelnetz):
    v, f = winkelnetz
    _, k = bauen(tmp_path, v, f, genau=True, drehung=[[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    assert np.ptp(k["kasten"], axis=0) == pytest.approx([90, 100, 60], abs=0.2) and k["kasten"][0][2] == pytest.approx(0, abs=1e-6)
    for inhalt in (b"solid leer\nendsolid leer\n" * 3, b"\0" * 200):
        (tmp_path / "original.stl").write_bytes(inhalt)
        with pytest.raises(kern.Hinweis):
            scan.laden(tmp_path)


# ---------------------------------------------------------------- Zeichnungen

def dxf_platte():
    """Platte 100 x 60 mit R10-Ecken, Bohrung 20 und Langloch als Polylinie. Dazu Mittellinie, Maß, Text und ein offener Strich."""
    import ezdxf
    doc = ezdxf.new(setup=True)
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    for a, b in (((10, 0), (90, 0)), ((100, 50), (100, 10)), ((90, 60), (10, 60)), ((0, 10), (0, 50))):
        m.add_line(a, b)
    for x, y, w in ((90, 10, 270), (90, 50, 0), (10, 50, 90), (10, 10, 180)):
        m.add_arc((x, y), 10, w, w + 90)
    m.add_circle((30, 30), 10)
    m.add_lwpolyline([(60, 25, 0), (75, 25, 1), (75, 35, 0), (60, 35, 1)], format="xyb", close=True)
    m.add_line((-10, 30), (110, 30), dxfattribs={"linetype": "CENTER"})
    m.add_line((200, 0), (220, 5))
    m.add_text("Platte")
    m.add_linear_dim(base=(0, -20), p1=(0, 0), p2=(100, 0)).render()
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode()


INHALT = 6000 - (4 - math.pi) * 100 - math.pi * 100 - (150 + math.pi * 25)


def test_dxf(tmp_path):
    (tmp_path / "original.dxf").write_bytes(dxf_platte())
    kontur.laden(tmp_path)
    z = json.loads((tmp_path / "zeichnung.json").read_text())
    assert z["einheit"] == "mm" and z["offen"] == 1 and z["uebersprungen"] == 1
    assert sorted(s["tiefe"] for s in z["schleifen"]) == [0, 1, 1]
    (tmp_path / "kontur.json").write_text(json.dumps({"schleifen": z["schleifen"], "faktor": 1, "art": "platte", "dicke": 8, "achse": "x", "abstand": 0, "grob": False}))
    kontur.koerper(tmp_path)
    k = json.loads((tmp_path / "anzeige.json").read_text())
    assert k["volumen"] == pytest.approx(INHALT * 8, rel=1e-4) and not k["grob"]
    assert len(runde(k, "bohrung", 10, 1e-3)) == 1 and len(runde(k, "aussenradius", 10, 1e-3)) == 4


@pytest.mark.parametrize("achse,abstand,soll", [("x", 0, math.pi * (20**2 * 30 + 10**2 * 50)), ("x", 5, math.pi * (25**2 * 30 + 15**2 * 50 - 25 * 80)), ("y", 0, None)])
def test_drehteil(tmp_path, achse, abstand, soll):
    """Abgesetzte Welle aus der halben Kontur, einmal mit Bohrung."""
    ecken = [[0, 0], [80, 0], [80, 10], [30, 10], [30, 20], [0, 20]]
    s = {"typ": "zug", "start": ecken[0], "teile": [{"t": "l", "p": p} for p in ecken[1:] + ecken[:1]]}
    (tmp_path / "kontur.json").write_text(json.dumps({"schleifen": [s], "faktor": 1, "art": "dreh", "dicke": 1, "achse": achse, "abstand": abstand, "grob": True}))
    kontur.koerper(tmp_path)
    k = json.loads((tmp_path / "anzeige.json").read_text())
    assert k["volumen"] == pytest.approx(soll or math.pi * (80**2 * 10 + 30**2 * 10), rel=1e-4) and k["grob"]


def test_aussenmass_mit_rundung(tmp_path):
    """Wulst aus einem Halbkreis: Durchmesser 100, nicht die Hülle der Stützpunkte."""
    s = {"typ": "zug", "start": [0, 0], "teile": [{"t": "l", "p": [100, 0]}, {"t": "l", "p": [100, 30]}, {"t": "b", "m": [90, 40], "p": [80, 30]}, {"t": "l", "p": [0, 30]}, {"t": "l", "p": [0, 0]}]}
    (tmp_path / "kontur.json").write_text(json.dumps({"schleifen": [s], "faktor": 1, "art": "dreh", "dicke": 1, "achse": "x", "abstand": 10, "grob": False, "quelle": "leer"}))
    kontur.koerper(tmp_path)
    k = json.loads((tmp_path / "anzeige.json").read_text())
    assert np.ptp(k["kasten"], axis=0) == pytest.approx([100, 100, 100], abs=0.6) and "selbst gezeichnet" in k["bericht"][0]


def test_kreuzende_kontur(tmp_path):
    ecken = [[0, 0], [50, 50], [50, 0], [0, 40]]
    s = {"typ": "zug", "start": ecken[0], "teile": [{"t": "l", "p": p} for p in ecken[1:] + ecken[:1]]}
    (tmp_path / "kontur.json").write_text(json.dumps({"schleifen": [s], "faktor": 1, "art": "platte", "dicke": 5, "achse": "x", "abstand": 0, "grob": True}))
    with pytest.raises(kern.Hinweis):
        kontur.koerper(tmp_path)


def schraegfoto():
    """Blatt A4 quer mit Marken bei (50, 50) und (250, 150) mm, perspektivisch verzerrt fotografiert."""
    from PIL import Image, ImageDraw
    blatt = Image.new("RGB", (1188, 840), "white")
    d = ImageDraw.Draw(blatt)
    for x, y in ((50, 50), (250, 150)):
        d.ellipse([4 * x - 12, 4 * y - 12, 4 * x + 12, 4 * y + 12], fill="black")
    ecken = [(300, 250), (1500, 180), (1650, 1150), (200, 1000)]
    m = np.linalg.inv(kontur.abbildung([(0, 0), (1188, 0), (1188, 840), (0, 840)], ecken)).ravel()
    foto = blatt.transform((1900, 1400), Image.Transform.PERSPECTIVE, tuple(m / m[8]), Image.Resampling.BICUBIC, fillcolor=(90, 70, 60))
    s = io.BytesIO()
    foto.save(s, "JPEG", quality=95)
    return s.getvalue(), ecken


def test_foto_entzerren(tmp_path):
    from PIL import Image
    daten, ecken = schraegfoto()
    (tmp_path / "original.jpg").write_bytes(daten)
    kontur.laden(tmp_path)
    (tmp_path / "entzerren.json").write_text(json.dumps({"punkte": ecken[::-1], "breite": 297, "hoehe": 210}))  # andere Drehrichtung und Startecke
    with pytest.raises(AssertionError):  # Startecke unten links: das Blatt liegt dann gedreht
        assert marken(tmp_path, Image) == pytest.approx(math.hypot(200, 100), abs=0.5)
    kontur.laden(tmp_path)
    (tmp_path / "entzerren.json").write_text(json.dumps({"punkte": ecken, "breite": 297, "hoehe": 210}))
    assert marken(tmp_path, Image) == pytest.approx(math.hypot(200, 100), abs=0.5)
    (tmp_path / "entzerren.json").write_text(json.dumps({"punkte": [ecken[0], ecken[2], ecken[1], ecken[3]], "breite": 297, "hoehe": 210}))
    with pytest.raises(kern.Hinweis, match="kein Viereck"):
        kontur.entzerren(tmp_path)


def marken(ordner, Image):
    """Abstand der beiden schwarzen Marken im entzerrten Bild in mm."""
    from scipy.ndimage import center_of_mass, label
    kontur.entzerren(ordner)
    z = json.loads((ordner / "zeichnung.json").read_text())
    b = np.asarray(Image.open(ordner / "bild.jpg").convert("L")) < 45
    feld, n = label(b)
    gross = [i for i in range(1, n + 1) if (feld == i).sum() * z["mm_je_px"] ** 2 > 15]
    p = np.array(center_of_mass(b, feld, gross)) * z["mm_je_px"]
    return float(np.hypot(*(p[0] - p[1])))


# ---------------------------------------------------------------- Abläufe über den Server

def test_web_scan_mit_pinsel(c, winkelnetz):
    v, f = winkelnetz
    nr = c.post("/api/teile", files={"datei": ("Scan vom Handy.stl", als_datei(v / 1000, f))}).json()["id"]
    t = c.get(f"/api/teile/{nr}").json()
    assert t["anzeige"] is None and t["vorstufe"]["art"] == "scan" and t["vorstufe"]["kopf"]["einheit"] == "m"
    assert len(c.get(f"/api/teile/{nr}/scan.bin").content) > 1000
    assert c.post(f"/api/teile/{nr}/scan", json={"faktor": 1000, "drehung": [[1, 0, 0], [0, 2, 0], [0, 0, 1]]}).status_code == 422
    assert c.post(f"/api/teile/{nr}/scan", json={"faktor": 1000}).status_code == 200
    t = c.get(f"/api/teile/{nr}").json()
    assert t["fall"]["dicke"] == pytest.approx(60, abs=1) and "Grobeinschätzung" in t["urteil"]["luecken"][0]
    vorher = len(t["anzeige"]["flaechen"])
    r = c.post(f"/api/teile/{nr}/pinsel", json={"dreiecke": list(range(200))}).json()
    assert r["nr"] == vorher + 1 and r["nr"] in {x["nr"] for x in r["anzeige"]["flaechen"]}
    assert c.post(f"/api/teile/{nr}/pinsel", json={"dreiecke": [10**7]}).status_code == 422
    lasten = [{"art": "kraft", "flaechen": [r["nr"]], "richtung": [0, 0, -1], "kraft_N": 100}]
    fall = t["fall"] | {"feinheit": "schnell", "lager": [{"art": "fest", "flaechen": ebene(t["anzeige"], 0, 0, -1)}], "lasten": lasten}
    c.post(f"/api/teile/{nr}/rechnen", json=fall)
    assert warte(c, nr)["fehler"] is None
    e = c.get(f"/api/teile/{nr}").json()["ergebnis"]
    assert e["lastsumme"] == pytest.approx([0, 0, -100], abs=0.01)
    # neu vorbereiten leert Lager und Ergebnis; misslingt es, bleibt das alte Modell
    assert c.post(f"/api/teile/{nr}/scan", json={"faktor": 500}).status_code == 200
    t = c.get(f"/api/teile/{nr}").json()
    assert t["ergebnis"] is None and t["fall"]["lager"] == [] and t["anzeige"]["volumen"] == pytest.approx(124331 / 8, rel=0.01)
    import main
    (main.TEILE / nr / "roh.npz").write_bytes(b"kaputt")
    assert c.post(f"/api/teile/{nr}/scan", json={"faktor": 1}).status_code == 422
    assert c.get(f"/api/teile/{nr}").json()["anzeige"]["volumen"] == t["anzeige"]["volumen"]


def test_web_zeichnung(c):
    nr = c.post("/api/teile", files={"datei": ("platte.dxf", dxf_platte())}).json()["id"]
    z = c.get(f"/api/teile/{nr}").json()["vorstufe"]["kopf"]
    felder = ("typ", "x", "y", "r", "start", "teile")
    s = [{k: v for k, v in x.items() if k in felder} for x in z["schleifen"]]
    assert c.post(f"/api/teile/{nr}/kontur", json={"schleifen": s, "dicke": 5}).status_code == 200
    t = c.get(f"/api/teile/{nr}").json()
    assert t["anzeige"]["volumen"] == pytest.approx(INHALT * 5, rel=1e-4) and not any("Grob" in x for x in t["urteil"]["luecken"])
    # Foto: laden, entzerren, zurück zum Original
    daten, ecken = schraegfoto()
    nr = c.post("/api/teile", files={"datei": ("IMG_1.JPG", daten)}).json()["id"]
    assert c.get(f"/api/teile/{nr}/bild.jpg").content[:2] == b"\xff\xd8"
    assert c.post(f"/api/teile/{nr}/entzerren", json={"punkte": ecken, "breite": 297, "hoehe": 210}).json()["kopf"]["entzerrt"]
    assert "entzerrt" not in c.post(f"/api/teile/{nr}/seite", json={}).json()["kopf"]
    kreis = [{"typ": "kreis", "x": 0, "y": 0, "r": 20}]
    c.post(f"/api/teile/{nr}/kontur", json={"schleifen": kreis, "dicke": 5})
    assert "Grob" in c.get(f"/api/teile/{nr}").json()["urteil"]["luecken"][0]
    # ohne Vorlage
    nr = c.post("/api/zeichnung").json()["id"]
    assert c.post(f"/api/teile/{nr}/kontur", json={"schleifen": kreis, "dicke": 5}).status_code == 200
    assert c.post(f"/api/teile/{nr}/kontur", json={"schleifen": []}).status_code == 422


def test_pdf_und_heic(tmp_path):
    from PIL import Image
    import pillow_heif
    Image.new("RGB", (1240, 1754), "white").save(tmp_path / "original.pdf", resolution=150)  # A4 bei 150 dpi
    bild, k = kontur.bild_lesen(tmp_path / "original.pdf")
    assert k["seiten"] == 1 and bild.height * k["mm_je_px"] == pytest.approx(297, abs=1)
    pillow_heif.register_heif_opener()
    Image.new("RGB", (640, 480), "red").save(tmp_path / "foto.heic")
    assert kontur.bild_lesen(tmp_path / "foto.heic")[0].size == (640, 480)
