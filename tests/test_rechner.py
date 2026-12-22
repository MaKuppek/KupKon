"""Formelmaschine und Vorlagen gegen von Hand bzw. aus Tabellen bekannte Werte."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import formel as F  # noqa: E402
from vorlagen import V, VORLAGEN  # noqa: E402

K = {"Re": 235, "Rm": 360, "E": 210000, "nu": 0.3, "soll": 1.5}


def r(id, auswahl={}, kontext=K, **werte):
    e = F.rechnen(VORLAGEN[id], werte, auswahl, kontext)
    assert not e["fehler"], e["fehler"]
    return {s["id"]: s["wert"] for s in e["schritte"]} | {"aus": e["auslastung"], "fehlt": e["fehlt"]}


@pytest.mark.parametrize("v", V, ids=lambda v: v["id"])
def test_vorlage_vollstaendig(v):
    """Jede Vorlage rechnet in jeder Auswahl mit stimmigen Einheiten."""
    import itertools
    listen = [[(a["id"], o) for o in a["optionen"]] for a in v.get("auswahl", [])]
    for wahl in itertools.product(*listen):
        e = F.rechnen(v, {"R_F": 1800} if v["id"] == "druckfeder" else {}, dict(wahl), K)
        assert e["fehler"] is None and not e["fehlt"], (wahl, e["fehler"], e["fehlt"])
        assert all(s["wert"] is not None and "<math " in s["eingesetzt"] for s in e["schritte"])
        assert all(n["auslastung"] is not None for n in e["nachweise"])
    assert v["quelle"] and v["text"] and v["skizze"]


def nah(x, y, rel=0.005):
    assert x == pytest.approx(y, rel=rel)


def test_traeger_und_staebe():
    e = r("traeger", F=500, L=200, b=10, h=20)  # gleiches Teil wie im FEM-Test
    nah(e["sigma"], 150), nah(e["f"], 0.95238)
    nah(r("traeger", {"lastfall": "Zwei Stützen, Last verteilt", "quer": "Rundstab"}, F=1000, L=1000, d=30)["f"], 5 * 1000 * 1e9 / (384 * 210000 * 39760.8))
    a, b = r("traeger", {"lastfall": "Zwei Stützen, Last mittig"}, F=2000, L=600), r("traeger_frei", F=2000, L=600, a=300)
    nah(a["f"], b["f"]), nah(a["sigma"], b["sigma"])
    nah(r("zugstab", {"quer": "Rohr"}, F=20000, D=40, s=4)["sigma"], 44.21)
    nah(r("zugstab", {"quer": "Vierkantrohr"}, B=40, H=60, s=4)["A"], 736)
    nah(r("lochstab")["sigma_max"], 157)


def test_knicken():
    nah(r("knicken", {"fall": "Beidseitig gelenkig", "quer": "Rundstab"}, L=1000, d=20)["F_K"], 1e3 * math.pi**2 * 210 * 7853.98 / 1e6)
    e = r("knicken", {"fall": "Beidseitig gelenkig", "quer": "Rundstab"}, L=100, d=20)
    assert e["lam"] == pytest.approx(20) and 230 < e["sigma_K"] < 235
    g = e["lam_g"]  # Übergang ohne Sprung
    nah(math.pi**2 * 210000 / g**2, 235 / 2)


def test_wellen():
    e = r("torsion")
    nah(e["tau"], 63.66), nah(e["phi"], 0.6774)
    nah(r("welle")["sigma_v"], math.sqrt(56.588**2 + 3 * 37.726**2))
    nah(r("leistung")["T"], 36.22)
    e = r("passfeder")
    assert (e["b"], e["h"], e["t_1"]) == pytest.approx((8, 7, 4))
    nah(e["p"], 2 * 150000 / (30 * 3 * 32))
    assert r("passfeder", d=22)["b"] == pytest.approx(6) and r("passfeder", d=22.1)["b"] == pytest.approx(8)
    e = r("pressverband")  # Vollwelle, gleicher Werkstoff: p = U·E·(1-Q²)/(2·d)
    nah(e["p"], 0.03 * 210000 * 0.75 / 80), nah(e["T_R"], math.pi / 2 * 1600 * 40 * .12 * e["p"] / 1000)
    nah(r("lager")["L_h"], 9.75**3 * 1e6 / (60 * 1500))
    e = r("spindel")
    nah(e["phi"], 4.046), nah(e["T"], 1e4 * 9 * math.tan(math.radians(4.046) + math.atan(.12 / math.cos(math.pi / 12))) / 1000)


@pytest.mark.parametrize("m,k,fm,ma", [("M8", "8.8", 18.6, 24.6), ("M10", "10.9", 43.4, 71), ("M12", "8.8", 43.0, 84), ("M12", "12.9", 74.0, 144), ("M16", "10.9", 118.8, 302), ("M20", "8.8", 130, 415)])
def test_schraube_wie_tabelle(m, k, fm, ma):
    e = r("schraube", {"gewinde": m, "klasse": k})
    nah(e["F_M"], fm, 0.015), nah(e["M_A"], ma, 0.03)


def test_klaffende_verbindung_ist_nie_erfuellt():
    e = F.rechnen(VORLAGEN["schraube"], {"F_A": 8000}, {"gewinde": "M5"}, K)
    klemm = e["nachweise"][0]
    assert klemm["istwert"][0] < 0 and klemm["auslastung"] > 1
    assert e["auswahl"]["gewinde"] == "M5" and F.rechnen(VORLAGEN["schraube"], {}, {}, K)["auswahl"]["gewinde"] == "M12"


def test_verbindungen():
    for m, a in (("M6", 20.1), ("M10", 58.0), ("M12", 84.3), ("M16", 157), ("M24", 353), ("M36", 817)):
        nah(r("schraube", {"gewinde": m})["A_s"], a)
    e = r("schraube_quer", {"gewinde": "M12"})
    nah(e["F_vR"], 0.6 * 800 * 84.27 / 1250), nah(e["F_bR"], 2.5 * 30 / 39 * 360 * 12 * 10 / 1250)
    nah(r("kehlnaht")["f_vw"], 207.8), nah(r("kehlnaht")["tau_w"], 40000 / (2 * 4 * 72))
    nah(r("schraubengruppe")["F_Q"], 500000 / (8 * 90))
    nah(r("bolzen")["sigma_b"], 10000 * 40 / 8 * 32 / (math.pi * 4096))
    assert r("einschraubtiefe", {"gewinde": "M12"}, m=12)["aus"] > r("einschraubtiefe", {"gewinde": "M12"}, m=24)["aus"]


def test_platten_und_druck():
    nah(r("kreisplatte")["f"], 0.25391, 0.001), nah(r("kreisplatte")["sigma"], 93.75)
    nah(r("kreisplatte", {"rand": "Aufliegend"})["f"] / r("kreisplatte")["f"], 5.3 / 1.3)
    nah(r("rechteckplatte", {"rand": "Aufliegend"}, a=200)["sigma"], .2874 * .1 * 1600)
    nah(r("rohr", D=160, s=30)["sigma_v"], math.sqrt(3) * 10 * 6400 / (6400 - 2500))
    nah(r("blindflansch")["F_p"], 4 * math.pi / 4 * 138**2 / 1000)
    e = r("pruefenergie")
    nah(e["W_G"], 41e5 * .01 / .4 * (1 - 41 ** (-.4 / 1.4)) / 1000), nah(e["W_W"], (4e6) ** 2 * .01 / (2 * 2.1e9) / 1000)


def test_zerspanung_und_stoss():
    e = r("drehen", {"stoff": "C45"}, kappa=90)
    nah(e["F_c"], 3 * 0.3 * 2220 * 0.3**-0.14 * 1.5), nah(e["n"], 150000 / (math.pi * 60)), nah(e["P_c"], e["F_c"] * 2.5 / 1000)
    e = r("fraesen", {"stoff": "C45"}, a_e=20)  # volle Nut: 180 Grad, zwei von vier Schneiden im Eingriff
    hm = 2 / math.pi * 0.08
    nah(e["phi_s"], 180), nah(e["z_e"], 2), nah(e["F_ges"], 2 * 10 * hm * 2220 * hm**-0.14 * 1.5)
    e = r("bohren", {"stoff": "S235JR"}, sigma=180, K=1)
    nah(e["F_c"], 6 * 0.1 * 1780 * 0.1**-0.17), nah(e["M"], e["F_c"] * 6 / 1000)
    nah(r("drehen", {"stoff": "Eigene Werte"}, k_11=1000, m_c=0, kappa=90, K=1)["F_c"], 900)
    e = r("fall", m=10, h=0, c=1e4)
    nah(e["x"], 2)  # plötzlich aufgelegt: doppeltes Gewicht
    e = r("aufprall")
    nah(e["F_max"], 0.5 * math.sqrt(20 * 5e6)), nah(e["W"], 0.5 * 5000 * e["s"] ** 2 / 1000), nah(e["t_s"], 1000 * math.pi * math.sqrt(20 / 5e6))


def test_vorrichtungen_und_allgemeines():
    nah(r("spannkraft")["F_erf"], 10000)
    e = r("pratze")
    nah(e["F_W"], 8181.8), nah(e["sigma"], 8181.8 * 50 / (27 * 625 / 6))
    assert r("druckfeder")["fehlt"] == {"R_F": "Zugfestigkeit des Drahts"}
    nah(r("druckfeder", R_F=1800)["R"], 81500 * 16 / (8 * 4096 * 8)), nah(r("druckfeder", R_F=1800)["tau"], 509.3)
    nah(r("anschlag")["F"], 500 * 9.81 / (2 * math.cos(math.pi / 4)) / 1000)
    nah(r("vergleich")["sigma_v"], math.sqrt(17500))
    er = 210000 / 1.82
    nah(r("hertz")["p_H"], (6 * 500 * er**2 / (math.pi**3 * 400)) ** (1 / 3)), nah(r("hertz", {"form": "Zylinder"})["p_H"], math.sqrt(500 * er / (math.pi * 400)))
    nah(r("waerme")["sigma"], 151.2), nah(r("waerme")["Delta_L"], 0.72)


def test_fehlende_werte_werden_genannt():
    e = F.rechnen(VORLAGEN["traeger"], {}, {}, {"Rm": 500, "soll": 1.5})
    assert set(e["fehlt"]) == {"Re", "E"} and e["auslastung"] is None
    assert next(s for s in e["schritte"] if s["id"] == "sigma")["wert"] == pytest.approx(37.5)  # ohne Werkstoff schon möglich


def test_loesen():
    v = VORLAGEN["kreisplatte"]
    l = F.loesen(v, {"p": 10}, {}, K, "t", "auslastung", 1)
    nah(l["wert"], math.sqrt(.75 * 1 * 1e4 / (235 / 1.5)), 1e-6)
    assert l["richtung"] == "mindestens" and l["genormt"] == 8 and l["auslastung"] < 1
    assert F.loesen(v, {}, {}, K, "p", "auslastung", 1)["richtung"] == "höchstens"
    nah(F.loesen(v, {}, {}, K, "t", "sigma", 60)["wert"], math.sqrt(.75 * .2 * 1e4 / 60), 1e-6)
    assert F.loesen(VORLAGEN["kehlnaht"], {"F": 200000}, {}, K, "n", "auslastung", 1)["genormt"] == 4
    with pytest.raises(F.Formelfehler, match="unabhängig"):
        F.loesen(VORLAGEN["anschlag"], {"F_zul": 1e9, "beta": 10}, {}, K, "n", "auslastung", 1)
    with pytest.raises(F.Formelfehler, match="fehlt noch: Streckgrenze"):
        F.loesen(v, {}, {}, {"E": 1, "nu": .3, "soll": 1}, "t", "auslastung", 1)


def test_mindestmass():
    m = F.mindestmass(VORLAGEN["halteblech"], {"f_zul": 5}, {}, K)  # t = Wurzel(6·F·l·S/(b·Re))
    nah(m["wert"], math.sqrt(6 * 500 * 80 * 1.5 / (60 * 235)), 1e-6)
    assert m["genormt"] == 6 and m["art"] == "dicke"
    nah(r("halteblech")["f"], 500 * 80**3 / (3 * 210000 * 60 * 512 / 12))
    s = F.mindestmass(VORLAGEN["schraube"], {}, {}, K)
    kleiner = list(VORLAGEN["schraube"]["auswahl"][0]["optionen"])
    assert s["option"] == "M10" or r("schraube", {"gewinde": kleiner[kleiner.index(s["option"]) - 1]})["aus"] > 1
    assert F.mindestmass(VORLAGEN["leistung"], {}, {}, K) is None
    with pytest.raises(F.Formelfehler, match="Streckgrenze"):
        F.mindestmass(VORLAGEN["halteblech"], {}, {}, {"E": 210000, "soll": 1.5})


@pytest.mark.parametrize("v", [v for v in V if v.get("haupt")], ids=lambda v: v["id"])
def test_mindestmass_reicht_und_ist_knapp(v):
    """Das Mindestmaß erfüllt alle Nachweise, zwei Prozent weniger nicht mehr."""
    m = F.mindestmass(v, {}, {}, K)
    if m["art"] == "auswahl":
        assert F.rechnen(v, {}, {m["id"]: m["option"]}, K)["auslastung"] <= 1
        return
    assert F.rechnen(v, {m["id"]: m["wert"] * 1.0001}, {}, K)["auslastung"] <= 1.001
    assert F.rechnen(v, {m["id"]: m["wert"] * 0.98}, {}, K)["auslastung"] > 1
    assert m["genormt"] >= m["wert"] * 0.999 and m["auslastung"] <= 1.0001


@pytest.mark.parametrize("text", ["__import__('os')", "(1).real", "[1]", "x if 1 else 2", "lambda: 1", "max(*a)", "a.b", "'a'*9", "open(1)", "f(1)", "1 +", "a = 2", "(" * 300, "9" * 700, "wenn(1;2)"])
def test_boese_formeln(text):
    with pytest.raises(F.Formelfehler):
        F.baum(text)


def test_wurzel_ist_immer_sichtbar():
    assert "<mo>√</mo>" in F.bild("wurzel(a+b)") and "msqrt" not in F.bild("wurzel(a+b)")


def test_einheiten():
    env = {"F": (1000.0, F.einheit("N")[1]), "l": (0.1, F.einheit("mm")[1])}
    with pytest.raises(F.Formelfehler, match="addieren"):
        F.wert("F+l", env, "N")
    with pytest.raises(F.Formelfehler, match="ergibt Nm, angegeben ist N"):
        F.wert("F*l", env, "N")
    nah(F.wert("F/l^2", env, "MPa")[0], 1e5)
    with pytest.raises(F.Formelfehler, match="kein Ergebnis"):
        F.wert("9^9^9^9", {}, "")
    with pytest.raises(F.Formelfehler, match="null"):
        F.wert("1/(2-2)", {}, "")
    assert F.zahl(12345.678) == "12\u202f346" and F.zahl(0.12345) == "0,1235"
