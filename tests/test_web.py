"""Webserver: Abläufe und Abwehr unzulässiger Eingaben."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))


@pytest.fixture(scope="module")
def c(tmp_path_factory):
    import os
    os.environ["DATEN"] = str(tmp_path_factory.mktemp("daten"))
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app, base_url="http://localhost:8106")


def warte(c, nr):
    while (s := c.get(f"/api/teile/{nr}/stand").json())["laeuft"]:
        time.sleep(0.1)
    return s


def test_ablauf(c):
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    t = c.get(f"/api/teile/{nr}").json()
    fall = t["fall"] | {"feinheit": "schnell"}
    assert len(fall["lager"][0]["flaechen"]) == 2
    assert c.post(f"/api/teile/{nr}/rechnen", json=fall).status_code == 200
    assert c.post(f"/api/teile/{nr}/rechnen", json=fall).status_code == 409
    assert warte(c, nr)["fehler"] is None
    e = c.get(f"/api/teile/{nr}").json()["ergebnis"]
    assert e["sicherheit"] > 0 and e["fall"]["eingabe"] == fall
    assert len(c.get(f"/api/teile/{nr}/ergebnis.bin").content) > 1000
    u = c.get(f"/api/teile/{nr}").json()["urteil"]
    assert u["stand"] == "passt" and "Schraube" in u["luecken"][0]
    dazu(c, nr, "schraube")
    assert c.get(f"/api/teile/{nr}").json()["urteil"]["luecken"] == []
    # ohne Lager: verständliche Meldung, kein Absturz
    c.post(f"/api/teile/{nr}/rechnen", json=fall | {"lager": []})
    assert "fehlt ein Lager" in warte(c, nr)["fehler"]
    # abbrechen
    c.post(f"/api/teile/{nr}/rechnen", json=fall | {"feinheit": "fein"})
    time.sleep(1)
    c.post(f"/api/teile/{nr}/abbrechen")
    assert warte(c, nr) == {"laeuft": False, "abgebrochen": True, "eintrag": None, "fehler": None}  # Abbruch kommt nicht in die Historie
    assert c.delete(f"/api/teile/{nr}").status_code == 200 and c.get(f"/api/teile/{nr}").status_code == 404


@pytest.mark.parametrize("name,inhalt,code,text", [
    ("teil.ipt", b"x", 415, "Inventor"), ("teil.step", b"kein step", 415, "passt nicht"),
    ("../../x.step", b"ISO-10303-21;\nMuell", 422, ""), ("teil.exe", b"MZ", 415, "STEP"), ("scan.usdz", b"PK", 415, "STL oder OBJ"), ("bild.jpg", b"kein Bild" * 9, 415, "passt nicht"), ("zeichnung.dxf", b"0\nMuell\n" * 9, 422, "DXF")])
def test_upload_abgewiesen(c, name, inhalt, code, text):
    vorher = c.get("/api/start").json()["teile"]
    a = c.post("/api/teile", files={"datei": (name, inhalt)})
    assert a.status_code == code and text in a.json()["detail"]
    assert c.get("/api/start").json()["teile"] == vorher


def test_fremde_seiten_gesperrt(c):
    assert c.get("/api/start", headers={"host": "boese.example"}).status_code == 403
    assert c.post("/api/beispiele/haltewinkel", headers={"origin": "http://boese.example"}).status_code == 403
    assert c.get("/api/teile/..%2f..%2fetc").status_code == 404


def neu(c, name="Test"):
    return c.post("/api/konstruktionen", json={"name": name}).json()["id"]


def dazu(c, nr, vorlage, **werte):
    return c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": vorlage, "daten": {"name": vorlage, "werte": werte}}).json()["id"]


def test_urteil(c):
    nr = neu(c)
    lies = lambda: c.get(f"/api/teile/{nr}").json()
    assert lies()["urteil"]["stand"] == "leer" and lies()["anzeige"] is None
    a = dazu(c, nr, "zugstab", F=1000)
    assert lies()["urteil"]["stand"] == "passt"
    dazu(c, nr, "druckfeder")  # Zugfestigkeit des Drahts fehlt
    u = lies()["urteil"]
    assert u["stand"] == "offen" and u["punkte"][1]["offen"] == ["Es fehlt: Zugfestigkeit des Drahts"]
    r = c.put(f"/api/teile/{nr}/rechnungen/{a}", json={"name": "Stab", "werte": {"F": 1e6}}).json()
    assert r["urteil"]["stand"] == "nicht" and r["urteil"]["massgebend"]["name"] == "Stab"
    assert c.post(f"/api/teile/{nr}/rechnen", json=lies()["fall"]).status_code == 422
    l = c.post(f"/api/teile/{nr}/rechnungen/{a}/loesen", json={"groesse": "F"}).json()
    assert l["richtung"] == "höchstens" and l["wert"] == pytest.approx(800 * 235 / 1.5)


def test_mindeststaerke_zieht_streckgrenze_nach(c):
    nr = neu(c)
    a = dazu(c, nr, "halteblech", F=5000, f_zul=5)
    m = c.get(f"/api/teile/{nr}/rechnungen/{a}/mindest").json()
    soll = lambda re: (6 * 5000 * 80 * 1.5 / (60 * re)) ** 0.5
    assert soll(235) > 15 and m["mindest"]["wert"] == pytest.approx(soll(225)) and m["mindest"]["genormt"] == 20
    assert "225 MPa" in m["hinweis"]


def test_kraftort_wird_geprueft(c):
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    fall = c.get(f"/api/teile/{nr}").json()["fall"]
    last = {"art": "kraft", "kraft_N": 100, "wo": "punkt", "ort": [6, 30, 100], "fleck": 6}
    assert c.put(f"/api/teile/{nr}/fall", json=fall | {"lasten": [last]}).status_code == 200
    assert c.put(f"/api/teile/{nr}/fall", json=fall | {"lasten": [last | {"wo": "abseits", "richtung": "senkrecht"}]}).status_code == 422
    c.post(f"/api/teile/{nr}/rechnen", json=fall | {"feinheit": "schnell", "lasten": [last]})
    assert warte(c, nr)["fehler"] is None
    assert c.get(f"/api/teile/{nr}").json()["ergebnis"]["lastsumme"] == pytest.approx([0, 0, -100], abs=1e-3)


def test_werkstoff_aus_tcm_nennt_luecken(c):
    w = {x["name"]: x for x in c.get("/api/start").json()["werkstoffe"]}
    n = "1.4404 X2CrNiMo17-12-2"
    assert w["P265GH"]["fehlt"] == [] and not w["P265GH"].get("richtwert")
    n = "1.7131 16MnCr5"  # Einsatzstahl: Festigkeit bleibt bewusst leer
    assert w[n]["fehlt"] == ["Re", "Rm"] and "Einsatz" in w[n]["hinweis"]
    nr = neu(c)
    fall = c.get(f"/api/teile/{nr}").json()["fall"] | {"werkstoff": n}
    c.put(f"/api/teile/{nr}/fall", json=fall)
    dazu(c, nr, "zugstab")
    assert "Streckgrenze" in c.get(f"/api/teile/{nr}").json()["urteil"]["punkte"][0]["offen"][0]
    c.put("/api/werkstoffe", json={"name": n, "E": 200000, "nu": .3, "dichte": 8, "Re": 200, "Rm": 500})
    assert c.get(f"/api/teile/{nr}").json()["rechnungen"][0]["auslastung"] > 0
    assert sum(x["name"] == n for x in c.get("/api/start").json()["werkstoffe"]) == 1


def test_richtwerte_sind_stimmig_und_gekennzeichnet(c):
    alle = c.get("/api/start").json()["werkstoffe"]
    tcm = [w for w in alle if w.get("tcm") or w.get("norm")]  # Normliste immer, TCM-Liste nur lokal
    voll = [w for w in tcm if not w["fehlt"] and not w.get("geaendert")]
    assert len(voll) >= (210 if any(w.get("tcm") for w in tcm) else 55) and all(w["richtwert"] and "ungeprüft" in w["quelle"] for w in voll)
    assert all(w.get("hinweis") for w in tcm if w["fehlt"])
    for w in voll:
        stufen = w.get("stufen") or [[1e9, w.get("Re", 0), w["Rm"]]]
        assert 0.05 < w["nu"] < 0.5 and 0.8 < w["dichte"] < 20 and w["E"] >= 10 * max(s[2] for s in stufen), w["name"]
        assert [s[0] for s in stufen] == sorted(s[0] for s in stufen) and [s[1] for s in stufen] == sorted((s[1] for s in stufen), reverse=True), w["name"]
        assert all((0.15 * s[2] < s[1] <= s[2]) or w["sproede"] for s in stufen), (w["name"], stufen)


def test_richtwert_bleibt_offen_bis_bestaetigt(c):
    nr, n = neu(c), "1.4462 X2CrNiMoN22-5-3 (Duplex)"
    fall = c.get(f"/api/teile/{nr}").json()["fall"]
    c.put(f"/api/teile/{nr}/fall", json=fall | {"werkstoff": n})
    dazu(c, nr, "zugstab")
    u = lambda: c.get(f"/api/teile/{nr}").json()["urteil"]
    assert u()["stand"] == "passt" and "ungeprüfte Richtwerte" in u()["luecken"][0]
    w = next(w for w in c.get("/api/start").json()["werkstoffe"] if w["name"] == n)
    c.put("/api/werkstoffe", json={k: w[k] for k in ("name", "E", "nu", "dichte", "Re", "Rm")} | {"quelle": "Zeugnis"})
    assert u()["luecken"] == []


def test_werkstoff_bearbeiten_und_zuruecksetzen(c):
    holen = lambda n: next((w for w in c.get("/api/start").json()["werkstoffe"] if w["name"] == n), None)
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    stand = lambda: c.get(f"/api/teile/{nr}").json()["urteil"]["punkte"][0]
    c.post(f"/api/teile/{nr}/rechnen", json=c.get(f"/api/teile/{nr}").json()["fall"] | {"feinheit": "schnell"})
    assert warte(c, nr)["fehler"] is None and stand()["stand"] == "passt"
    alt = holen("S235JR")
    neu_ = {k: alt[k] for k in ("name", "E", "nu", "dichte", "stufen")} | {"quelle": "Zeugnis 4711"}
    c.put("/api/werkstoffe", json=neu_)
    assert holen("S235JR")["geaendert"] and stand()["stand"] == "passt"  # nur die Quelle ist neu
    c.put("/api/werkstoffe", json=neu_ | {"stufen": [[100, 300, 400]]})
    assert stand()["stand"] == "offen" and "neu berechnen" in stand()["offen"][0]
    a = dazu(c, nr, "zugstab")
    assert c.get(f"/api/teile/{nr}").json()["rechnungen"][0]["eingaben"][-3]["wert"] == 300
    c.delete("/api/werkstoffe/S235JR")
    assert holen("S235JR") == alt and stand()["stand"] == "passt"
    # eigener mit Lücken: erlaubt, aber als unvollständig geführt; in Benutzung nicht löschbar
    c.put("/api/werkstoffe", json={"name": "Mein/Stahl 1", "Re": 500, "Rm": 700})
    assert holen("Mein/Stahl 1")["fehlt"] == ["E", "nu", "dichte"] and holen("Mein/Stahl 1")["eigen"]
    fall = c.get(f"/api/teile/{nr}").json()["fall"]
    c.put(f"/api/teile/{nr}/fall", json=fall | {"werkstoff": "Mein/Stahl 1"})
    assert c.delete("/api/werkstoffe/Mein/Stahl 1").status_code == 409
    c.put(f"/api/teile/{nr}/fall", json=fall)
    assert c.delete("/api/werkstoffe/Mein/Stahl 1").status_code == 200 and holen("Mein/Stahl 1") is None
    for falsch, text in (({"Re": 800}, "höher"), ({"E": 210}, "in MPa"), ({"stufen": [[16, 300, 400], [16, 200, 400]]}, "nur einmal"), ({"stufen": [[16, 0, 400]]}, "fehlt etwas")):
        r = c.put("/api/werkstoffe", json={"name": "x", "Re": 500, "Rm": 700} | falsch)
        assert r.status_code == 422 and text in r.json()["detail"][0]["msg"]


def test_dynamik_ablauf(c):
    nr = c.post("/api/beispiele/haltewinkel").json()["id"]
    lies = lambda: c.get(f"/api/teile/{nr}").json()
    fall = lies()["fall"] | {"feinheit": "schnell"}
    c.post(f"/api/teile/{nr}/rechnen", json=fall)
    assert warte(c, nr)["fehler"] is None and lies()["urteil"]["stand"] == "passt" and lies()["gruppe"] == "Stahl"
    fall["lasten"][0]["verlauf"] = "wechselnd"
    c.put(f"/api/teile/{nr}/fall", json=fall)
    p = {x["name"]: x for x in lies()["urteil"]["punkte"]}
    assert p["Statik am Modell"]["stand"] == "passt" and p["Dynamik"]["stand"] == "offen"  # Verlauf ändert die Statik nicht
    fall["dynamik"] |= {"drehzahl": 1000, "zaehne": 4, "moden": 4}
    assert c.post(f"/api/teile/{nr}/dynamik", json=fall).status_code == 200
    assert warte(c, nr)["fehler"] is None
    t = lies()
    assert len(t["dynamik"]["hz"]) == 4 and len(c.get(f"/api/teile/{nr}/dynamik.bin").content) > 10000
    p = {x["name"]: x for x in t["urteil"]["punkte"]}
    assert p["Dauerfestigkeit"]["stand"] == "nicht" and t["urteil"]["stand"] == "nicht"
    assert p["Resonanz: Drehzahl (Unwucht)"]["auslastung"] < 1 and "Schwingung: höchste Spannung" in p
    fall["dynamik"]["art"] = "stoss"
    c.post(f"/api/teile/{nr}/dynamik", json=fall)
    assert warte(c, nr)["fehler"] is None and lies()["dynamik"]["antwort"]["faktor"] > 0.5
    assert c.post(f"/api/teile/{nr}/dynamik", json=fall | {"dynamik": {"daempfung": 0}}).status_code == 422


def test_ermuedungsgruppen(c):
    import main
    g = {w["name"].split()[0]: main.ermuedungsgruppe(w) for w in main.alle_werkstoffe()}
    soll = {"S235JR": "stahl", "42CrMo4+QT": "stahl", "1.4301": "nichtrostend", "1.4404": "nichtrostend", "1.4408": "stahlguss", "1.0619": "stahlguss", "1.7131": "stahl", "EN-GJL-250": "gjl", "EN-GJS-500-7": "gjs",
            "EN-GJMB-450-6": "gjm", "3.3535": "alu", "EN": "aluguss", "3.7165": None, "2.4856": None, "N06625": None, "PA6": None, "2.0401": None}
    da = {k: v for k, v in soll.items() if k in g}  # 1.4408, EN-GJMB, 2.4856, N06625 gibt es nur mit der lokalen Werkstoffliste
    assert len(da) >= 12 and {k: g[k] for k in da} == da


def test_eigene_formel(c):
    v = {"name": "Hebel", "eingaben": [{"id": "F", "name": "Kraft", "einheit": "N", "wert": 100}, {"id": "l", "name": "Hebelarm", "einheit": "mm", "wert": 200}, {"id": "M_zul", "name": "Erlaubt", "einheit": "Nm", "wert": 25}],
         "schritte": [{"id": "M", "name": "Moment", "einheit": "Nm", "formel": "F*l"}], "nachweise": [{"name": "Moment", "ist": "M", "grenze": "M_zul"}]}
    id = c.put("/api/eigene/neu", json=v).json()["id"]
    nr = neu(c)
    dazu(c, nr, id)
    assert c.get(f"/api/teile/{nr}").json()["rechnungen"][0]["auslastung"] == pytest.approx(0.8)
    assert c.delete(f"/api/eigene/{id}").status_code == 409
    for formel, text in (("F*x", "weder Eingabe"), ("F+l", "addieren"), ("F", "angegeben ist Nm"), ("__import__('os')", "gibt es nicht")):
        a = c.put("/api/eigene/neu", json=v | {"schritte": [v["schritte"][0] | {"formel": formel}]})
        assert a.status_code == 422 and text in a.json()["detail"], a.json()
    assert c.put("/api/eigene/neu", json=v | {"bild": "data:text/html;base64,AAAA"}).status_code == 422


@pytest.mark.parametrize("vorlage,auswahl,werte,formel,fem,rel", [
    ("traeger", {"lastfall": "Beidseitig eingespannt, Last verteilt", "quer": "Vierkantrohr"}, {"F": 8000, "L": 1000}, "f", "verformung", .12),
    ("traeger", {"lastfall": "Kragarm, Last verteilt", "quer": "Rohr"}, {"F": 500, "L": 500}, "f", "verformung", .03),
    ("rechteckplatte", {"rand": "Eingespannt"}, {}, "f", "verformung", .03),
    ("torsion", {}, {"d_i": 10}, "tau", None, .03),
    ("zugstab", {"quer": "Rechteck"}, {}, "Delta_L", "verformung", .03),
    ("blindflansch", {"gewinde": "M16"}, {}, None, None, 0)])
def test_kontrollmodell(c, vorlage, auswahl, werte, formel, fem, rel):
    """Formel und FEM am selben Teil müssen zusammenpassen."""
    nr = neu(c)
    a = c.post(f"/api/teile/{nr}/rechnungen", json={"vorlage": vorlage, "daten": {"name": "x", "werte": werte, "auswahl": auswahl}}).json()["id"]
    m = c.post(f"/api/teile/{nr}/rechnungen/{a}/modell")
    assert m.status_code == 200 and m.json()["id"] == nr, m.text
    t = c.get(f"/api/teile/{nr}").json()
    c.post(f"/api/teile/{nr}/rechnen", json=t["fall"] | {"feinheit": "normal" if vorlage == "rechteckplatte" else "schnell"})
    assert warte(c, nr)["fehler"] is None
    t = c.get(f"/api/teile/{nr}").json()
    r = {s["id"]: s["wert"] for s in t["rechnungen"][0]["schritte"]}
    if fem:
        assert t["ergebnis"][fem] == pytest.approx(r[formel], rel=rel)
    elif vorlage == "torsion":
        assert t["ergebnis"]["spannung"] == pytest.approx(r["tau"] * 3**.5, rel=.08)
    else:  # Flansch: die Formel muss in der Plattenmitte auf der sicheren Seite liegen
        mitte = next(s for s in t["ergebnis"]["stellen"] if max(abs(x) for x in s["orte"][0][:2]) < 25)
        assert .3 * r["sigma"] < mitte["spannung"] < r["sigma"]
    assert len(t["urteil"]["punkte"]) == 2
