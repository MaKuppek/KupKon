"""Dynamik gegen bekannte Lösungen."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import dynamik as D  # noqa: E402
import kern  # noqa: E402
import test_statik as T  # noqa: E402
from test_statik import gmsh_leer, kragarm, suche  # noqa: E402,F401

STAHL = T.STAHL | {"Rm": 360}
I_HOCH, I_FLACH, RHO = 10 * 20**3 / 12, 20 * 10**3 / 12, 7.85e-9


def biegefrequenz(i, k=1.8751):
    return k**2 / (2 * math.pi * 200**2) * math.sqrt(210000 * i / (RHO * 200))


def rechne(ordner, f, verlauf="wechselnd", kraft=200, last=None, **e):
    e = {"moden": 6, "drehzahl": 0, "zaehne": 0, "betrieb": "langsam", "frequenz": 0, "daempfung": 2, "abstand": 20, "rz": 1, "soll": 1.5, "wechselfest": None, "art": "periodisch", "stoss_ms": 1} | e
    lasten = [last or {"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": kraft, "verlauf": verlauf}]
    fall = {"werkstoff": STAHL, "gruppe": "stahl", "soll": 1.5, "feinheit": "schnell", "lager": T.einspannung(f), "lasten": lasten, "dynamik": e}
    k = D.rechnen(ordner, fall)
    roh, felder = (ordner / "dynamik.bin").read_bytes(), json.loads((ordner / "dynamik.json").read_text())["felder"]
    k["f"] = {n: np.frombuffer(roh, np.uint32 if t == "u" else np.float32, z, o) for n, (o, z, t) in felder.items()}
    return k


def test_eigenfrequenzen_kragarm(kragarm):
    """Erste Biegung in beiden Richtungen, zweite Biegung flach, Torsion über St. Venant."""
    ordner, f = kragarm
    k = rechne(ordner, f, betrieb="langsam", drehzahl=biegefrequenz(I_FLACH) * 60 * 1.1, zaehne=4)
    hz = k["hz"]
    assert hz[0] == pytest.approx(biegefrequenz(I_FLACH), rel=0.02) and hz[1] == pytest.approx(biegefrequenz(I_HOCH), rel=0.02)
    assert hz[2] == pytest.approx(biegefrequenz(I_FLACH, 4.6941), rel=0.03)
    drill = math.sqrt(210000 / 2.6 * 0.229 * 20 * 10**3 / (RHO * (I_HOCH + I_FLACH))) / 800
    assert min(abs(x / drill - 1) for x in hz) < 0.03
    assert k["abweichung_hz"] < 0.02
    r = k["resonanz"]
    assert [x["name"].split()[0] for x in r] == ["Drehzahl", "Zahneingriff,"] or len(r) == 3
    assert r[0]["form"] == 1 and r[0]["abstand"] == pytest.approx(0.09, abs=0.02) and r[0]["auslastung"] > 1
    formen = k["f"]["form0"].reshape(-1, 3)
    assert np.abs(formen[:, 1]).max() == pytest.approx(1, abs=0.01) and np.abs(formen[:, 2]).max() < 0.1  # schwingt quer


def test_langsam_ist_statik_und_dauerfestigkeit(kragarm):
    """Wechselbiegung: Ausschlag an der Einspannung gegen 0,45 Rm. Schwellend: halber Ausschlag plus Mittelspannung."""
    ordner, f = kragarm
    k = rechne(ordner, f)
    a = k["antwort"]
    stat = T.rechne(ordner, T.einspannung(f), [{"art": "kraft", "flaechen": suche(f, normale=[1, 0, 0]), "richtung": [0, 0, -1], "kraft_N": 200}], werkstoff=STAHL)
    assert a["weg"] == pytest.approx(stat["verformung"], rel=1e-3) and a["faktor"] == pytest.approx(1)
    assert a["spitze"]["spannung"] == pytest.approx(stat["spannung"], rel=0.01)
    assert a["dauer"]["grenze"] == pytest.approx(0.45 * 360) and a["dauer"]["spannung"] == pytest.approx(stat["spannung"], rel=0.01)
    assert a["dauer"]["lastwechsel"] is None
    empf = 0.35 * 0.36 - 0.1
    s = rechne(ordner, f, "schwellend", kraft=400)["antwort"]
    assert s["spitze"]["spannung"] == pytest.approx(2 * stat["spannung"], rel=0.01)
    assert s["dauer"]["spannung"] == pytest.approx(stat["spannung"] * (1 + empf), rel=0.02)
    viel = rechne(ordner, f, kraft=2000)["antwort"]["dauer"]
    assert viel["lastwechsel"] == pytest.approx(1e6 * viel["sicherheit"] ** 5, rel=1e-6) and viel["lastwechsel"] < 1e6


def test_erzwungene_schwingung(kragarm):
    """Überhöhung 1/(1-r²) unterhalb der Resonanz, rund 1/(2D) in der Resonanz. Die Basis wird wiederverwendet."""
    ordner, f = kragarm
    f1 = biegefrequenz(I_HOCH)
    a = rechne(ordner, f, betrieb="frei", frequenz=f1 / 2)
    stempel = (ordner / "basis.npz").stat().st_mtime_ns
    anteil = 12 / 1.8751**4 * 1  # Anteil der ersten Form an der Durchbiegung unter Endlast: 0,971
    assert a["antwort"]["faktor"] == pytest.approx(1 + anteil * (4 / 3 - 1), rel=0.01)
    hz = a["hz"][1]
    r = rechne(ordner, f, betrieb="frei", frequenz=hz, daempfung=2)
    assert r["antwort"]["faktor"] == pytest.approx(anteil * 25, rel=0.02)
    assert r["antwort"]["dauer"]["auslastung"] > 15 * a["antwort"]["dauer"]["auslastung"]
    assert max(r["antwort"]["kurve"]) == pytest.approx(r["antwort"]["weg"], rel=0.01)
    assert (ordner / "basis.npz").stat().st_mtime_ns == stempel
    with pytest.raises(kern.Hinweis, match="fehlt die Drehzahl"):
        rechne(ordner, f, betrieb="zahn")


def test_stoss(kragarm):
    """Langer Stoß wirkt statisch, kurzer wird gedämpft, passender überhöht (Einmassenschwinger mit Halbsinus: bis 1,77)."""
    ordner, f = kragarm
    t1 = 1000 / biegefrequenz(I_HOCH)
    lang, mitte, kurz = (rechne(ordner, f, art="stoss", stoss_ms=x * t1, daempfung=0.1)["antwort"] for x in (20, 0.8, 0.05))
    assert lang["faktor"] == pytest.approx(1, abs=0.05)
    assert mitte["faktor"] == pytest.approx(1.77, abs=0.07)
    assert kurz["faktor"] == pytest.approx(2 * math.pi * 0.05 * 2 / math.pi, rel=0.1)  # Impuls
    assert "dauer" not in mitte and mitte["spitze"]["spannung"] > 1.4 * lang["spitze"]["spannung"]


def test_einmassenschwinger_zeitverlauf():
    """Zeitschritte gegen die geschlossene Lösung ohne Dämpfung."""
    n = {"hz": np.array([10.0]), "b": np.array([1.0])}
    t, s, q = D.halbsinus(n, 0.08, 1e-9)
    w, o = 20 * math.pi, math.pi / 0.08
    i = t <= 0.08
    soll = (np.sin(o * t) - o / w * np.sin(w * t)) / (w**2 - o**2)
    assert np.allclose(q[i, 0], soll[i], atol=2e-3 * np.abs(soll).max())


def test_beschleunigung_wie_eigengewicht(kragarm):
    """Beschleunigt das Teil mit 3 g nach oben, biegt es sich wie unter dreifachem Gewicht."""
    ordner, f = kragarm
    g = T.rechne(ordner, T.einspannung(f), [{"art": "gewicht", "richtung": [0, 0, -1]}])
    a = T.rechne(ordner, T.einspannung(f), [{"art": "traegheit", "richtung": [0, 0, 1], "beschl_g": 3}])
    assert a["verformung"] == pytest.approx(3 * g["verformung"], rel=1e-3) and a["lastsumme"][2] == pytest.approx(3 * g["lastsumme"][2])
    k = rechne(ordner, f, last={"art": "traegheit", "richtung": [0, 0, 1], "beschl_g": 3, "verlauf": "wechselnd"})
    assert k["antwort"]["weg"] == pytest.approx(a["verformung"], rel=1e-3)


def test_haigh_und_rauheit():
    m = 0.2
    assert D.ersatzausschlag(np.array([100.0]), np.array([0.0]), m)[0] == 100
    x = D.ersatzausschlag(np.full(4, 100.0), np.array([100, 100.0001, 300, 300.0001]), m)
    assert x[0] == pytest.approx(120) and x[0] == pytest.approx(x[1], rel=1e-4) and x[2] == pytest.approx(x[3], rel=1e-4) and x[2] == pytest.approx(135)
    assert D.ersatzausschlag(np.array([100.0]), np.array([-500.0]), m)[0] == 80
    g, r, e = D.wechselfestigkeit({"Rm": 1000}, "stahl", 100)
    assert r == pytest.approx(1 - 0.22 * 2 * math.log10(5)) and g == pytest.approx(450 * r) and e == pytest.approx(0.25)
    assert D.wechselfestigkeit({"Rm": 1000}, "stahl", 1, 400)[0] == 400


def test_falsche_schwingform_faellt_auf(kragarm, monkeypatch):
    ordner, f = kragarm
    echt = kern.loesen
    def gestoert(*a, **k):
        e = echt(*a, **k)
        return (e[0] * 1.05, e[1]) if k.get("moden") else e
    monkeypatch.setattr(kern, "loesen", gestoert)
    with pytest.raises(kern.Hinweis, match="Kontrolle der Eigenfrequenzen"):
        rechne(ordner, f)
