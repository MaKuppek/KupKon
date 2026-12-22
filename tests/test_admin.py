"""Administration: Änderungsprotokoll und Umzug der Datenbank auf den Namen KupKon."""
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).parent))
import ablage  # noqa: E402
from test_web import c, dazu, neu, warte  # noqa: E402,F401

APP = Path(__file__).parents[1] / "app"


@pytest.fixture(autouse=True)
def eigener_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(ablage, "ORDNER", tmp_path / "ablage")
    (tmp_path / "ablage").mkdir()


def eintraege(c, **filter):
    return [e for e in c.get("/api/protokoll").json()["eintraege"] if all(e[k] == v for k, v in filter.items())]


def test_konstruktion_und_rechnung(c):
    nr = neu(c, "Protokolltest")
    assert eintraege(c, teil=nr, art="konstruktion", aktion="angelegt")[0]["name"] == "Protokolltest"
    c.put(f"/api/teile/{nr}/name", json={"name": "Protokolltest 2"})
    e = eintraege(c, teil=nr, art="konstruktion", aktion="geaendert")
    assert len(e) == 1 and e[0]["inhalt"] == "umbenannt, vorher: Protokolltest" and e[0]["teilname"] == "Protokolltest 2"
    c.put(f"/api/teile/{nr}/name", json={"name": "Protokolltest 2"})  # gleich geblieben: kein Eintrag
    assert len(eintraege(c, teil=nr, aktion="geaendert")) == 1

    id = dazu(c, nr, "zugstab", F=1000)
    assert eintraege(c, ziel=f"{nr}/{id}", aktion="angelegt")[0]["inhalt"] == "Zug oder Druck"
    for f in (2000, 3000, 4000):  # viele kleine Änderungen werden ein Eintrag
        c.put(f"/api/teile/{nr}/rechnungen/{id}", json={"name": "zugstab", "werte": {"F": f}})
    c.put(f"/api/teile/{nr}/rechnungen/{id}", json={"name": "zugstab", "werte": {"F": 4000}})  # ohne Änderung
    e = eintraege(c, ziel=f"{nr}/{id}", aktion="geaendert")
    assert len(e) == 1 and e[0]["anzahl"] == 3

    blatt = c.post(f"/api/teile/{nr}/rechnungen/{id}/alsblatt").json()["id"]
    assert eintraege(c, ziel=f"{nr}/{blatt}")[0]["inhalt"] == "Rechenblatt aus zugstab"
    c.delete(f"/api/teile/{nr}/rechnungen/{id}")
    assert eintraege(c, ziel=f"{nr}/{id}", aktion="geloescht")[0]["name"] == "zugstab"

    c.delete(f"/api/teile/{nr}")
    e = eintraege(c, teil=nr)
    assert e[0]["aktion"] == "geloescht" and e[0]["art"] == "konstruktion" and e[0]["inhalt"] == "mit 1 Berechnung"
    assert all(not x["vorhanden"] and x["teilname"] is None for x in e)  # Name bleibt am Eintrag, die Konstruktion ist weg


def test_zusammenfassen_nur_kurz_hintereinander(c):
    import main
    nr = neu(c, "Zeitfenster")
    main.protokoll("geaendert", "konstruktion", "Zeitfenster", nr, nr, "Notiz")
    main.db("UPDATE protokoll SET zeit=? WHERE ziel=? AND aktion='geaendert'", (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(timespec="seconds"), nr)
    main.protokoll("geaendert", "konstruktion", "Zeitfenster", nr, nr, "Notiz")
    main.protokoll("geaendert", "konstruktion", "Zeitfenster", nr, nr, "Anderes")
    assert [(e["inhalt"], e["anzahl"]) for e in eintraege(c, teil=nr, aktion="geaendert")] == [("Anderes", 1), ("Notiz", 1), ("Notiz", 1)]


def test_werkstoff_formel_stand_bericht(c):
    w = {"name": "Protokollstahl", "E": 210000, "nu": 0.3, "dichte": 7.85, "Re": 300, "Rm": 500}
    c.put("/api/werkstoffe", json=w)
    c.put("/api/werkstoffe", json=w | {"Re": 310})
    c.delete("/api/werkstoffe/Protokollstahl")
    assert [e["aktion"] for e in eintraege(c, ziel="Protokollstahl")] == ["geloescht", "geaendert", "angelegt"]
    mitgeliefert = c.get("/api/start").json()["werkstoffe"][0]
    vorher = max((e["id"] for e in eintraege(c)), default=0)  # andere Testdateien teilen die Datenbank
    c.put("/api/werkstoffe", json={k: mitgeliefert.get(k) for k in w} | {"Re": 999})
    c.delete(f"/api/werkstoffe/{mitgeliefert['name']}")
    assert [(e["aktion"], e["inhalt"]) for e in eintraege(c, ziel=mitgeliefert["name"]) if e["id"] > vorher] == [("geaendert", "auf mitgelieferte Werte zurückgesetzt"), ("geaendert", "Kennwerte")]

    f = {"name": "Protokollformel", "eingaben": [{"id": "a", "name": "a", "einheit": "mm", "wert": 2}], "schritte": [{"id": "b", "name": "b", "formel": "a*2", "einheit": "mm"}], "nachweise": []}
    id = c.put("/api/eigene/neu", json=f).json()["id"]
    c.put(f"/api/eigene/{id}", json=f | {"name": "Protokollformel 2"})
    c.delete(f"/api/eigene/{id}")
    assert [e["aktion"] for e in eintraege(c, art="formel") if e["name"].startswith("Protokollformel")] == ["geloescht", "geaendert", "angelegt"]

    nr = neu(c, "Mit Stand")
    h = c.post(f"/api/teile/{nr}/historie", json={"notiz": "vor dem Umbau"}).json()["id"]
    c.put(f"/api/historie/{h}", json={"notiz": "anders"})
    c.post(f"/api/historie/{h}/wiederherstellen")
    c.delete(f"/api/historie/{h}")
    assert [(e["art"], e["aktion"]) for e in eintraege(c, teil=nr)][:4] == [("stand", "geloescht"), ("konstruktion", "wiederhergestellt"), ("stand", "geaendert"), ("stand", "angelegt")]
    r = c.post(f"/api/teile/{nr}/bericht", json={"titel": "Protokollbericht"})
    assert r.status_code == 200, r.text
    b = eintraege(c, teil=nr, art="bericht")[0]
    assert b["name"] == "Bericht Protokollbericht.pdf" and b["inhalt"].endswith("Bericht Protokollbericht.pdf")
    z = c.get("/api/protokoll").json()["zahlen"]
    assert z["konstruktionen"] >= 1 and z["speicher"] > 0 and z["protokoll"] >= 10


def test_umzug_und_bestand(tmp_path):
    """Alte Datenbank kraefte.db wird kupkon.db, vorhandene Konstruktionen und Berichte stehen danach im Protokoll."""
    with sqlite3.connect(tmp_path / "kraefte.db") as v:
        v.execute("CREATE TABLE teile(id TEXT PRIMARY KEY, name TEXT NOT NULL, fall TEXT NOT NULL, angelegt TEXT DEFAULT CURRENT_TIMESTAMP)")
        v.execute("CREATE TABLE historie(id INTEGER PRIMARY KEY, teil TEXT NOT NULL, zeit TEXT NOT NULL, art TEXT NOT NULL, notiz TEXT NOT NULL DEFAULT '', ordner TEXT, daten TEXT NOT NULL)")
        v.execute("INSERT INTO teile VALUES('a' , 'Alte Platte', '{}', '2026-12-20 19:47:00')")
        v.execute("INSERT INTO historie(teil,zeit,art,ordner,daten) VALUES('a','2026-12-20T20:00:00+00:00','bericht','Alte Platte/x/Bericht A.pdf',?)", (json.dumps({"name": "Alte Platte"}),))
        v.execute("INSERT INTO historie(teil,zeit,art,daten) VALUES('a','2026-12-20T20:05:00+00:00','statik',?)", (json.dumps({"name": "Alte Platte"}),))
    v.close()
    for _ in range(2):  # zweiter Start: nichts doppelt
        subprocess.run([sys.executable, "-c", "import main"], cwd=APP, env={"DATEN": str(tmp_path), "PATH": "/usr/bin:/bin"}, check=True, capture_output=True)
    assert not (tmp_path / "kraefte.db").exists() and (tmp_path / "kupkon.db").exists()
    with sqlite3.connect(tmp_path / "kupkon.db") as v:
        z = v.execute("SELECT zeit, aktion, art, name, inhalt FROM protokoll ORDER BY id").fetchall()
        assert v.execute("SELECT name FROM teile").fetchall() == [("Alte Platte",)]
    v.close()
    assert z == [("2026-12-20T19:47:00+00:00", "angelegt", "konstruktion", "Alte Platte", "vor Beginn des Protokolls"),
                 ("2026-12-20T20:00:00+00:00", "angelegt", "bericht", "Bericht A.pdf", "vor Beginn des Protokolls")]
