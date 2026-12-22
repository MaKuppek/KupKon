"""Legt in einer laufenden Testinstanz Prüfdaten an: DFMEA mit Rechnungen, eine Baugruppe, ein Modell aus zwei Körpern.

docker run -d --name kb-t8121 -p 127.0.0.1:8121:8106 -e DATEN=/tmp/d --tmpfs /ablage:uid=1000 -v $PWD/werkzeuge:/w:ro kb-test uvicorn main:app --host 0.0.0.0 --port 8106
docker exec kb-t8121 python /w/testdaten.py
"""
import json
import time
import urllib.request
import uuid

URL = "http://localhost:8106/api/"


def api(weg, art="GET", k=None, roh=None, typ="application/json"):
    r = urllib.request.Request(URL + weg, method=art, data=roh if roh is not None else json.dumps(k).encode() if k is not None else None, headers={"Content-Type": typ})
    return json.loads(urllib.request.urlopen(r).read())


def warte(nr):
    while api(f"teile/{nr}/stand")["laeuft"]:
        time.sleep(0.3)


def hochladen(name, daten):
    grenze = uuid.uuid4().hex
    roh = (f"--{grenze}\r\nContent-Disposition: form-data; name=\"datei\"; filename=\"{name}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + daten + f"\r\n--{grenze}--\r\n".encode()
    return api("teile", "POST", roh=roh, typ=f"multipart/form-data; boundary={grenze}")["id"]


nr = api("beispiele/haltewinkel-scharf", "POST")["id"]
api(f"teile/{nr}/name", "PUT", {"name": "DFMEA-Probe"})
api(f"teile/{nr}/rechnen", "POST", api(f"teile/{nr}")["fall"] | {"feinheit": "schnell"})
warte(nr)
for v, w in (("schraube", {}), ("halteblech", {"F": 5000, "f_zul": 5}), ("knicken", {})):
    api(f"teile/{nr}/rechnungen", "POST", {"vorlage": v, "daten": {"name": v, "werte": w}})
d = api(f"teile/{nr}/dfmea")
api(f"teile/{nr}/dfmea", "PUT", {"kopf": {"funktion": "Sensor halten", "team": "Konstruktion"}, "zeilen": {d["zeilen"][0]["schluessel"]: {"B": 7, "massnahme": "Rippe setzen", "wer": "MK"}},
                                  "eigene": [{"schluessel": "eigen:lack1", "element": "Lack", "fehlerart": "Korrosion", "B": 4, "A": 5, "E": 7}],
                                  "eigene_merkmale": [{"schluessel": "eigen:merk1", "merkmal": "Bohrung Ø 10 H7", "wert": "10 mm", "grenze": "H7", "klasse": "SC"}]})
zweit = api("konstruktionen", "POST", {"name": "Zweites Teil"})["id"]
api(f"teile/{zweit}/rechnungen", "POST", {"vorlage": "zugstab", "daten": {"name": "Zugstab", "werte": {"F": 1000}}})
bg = api("baugruppen", "POST", {"name": "Probe-Baugruppe", "glieder": [{"teil": nr, "anzahl": 2}, {"teil": zweit, "anzahl": 1}]})["id"]
api(f"teile/{bg}/rechnungen", "POST", {"vorlage": "schraube", "daten": {"name": "Verschraubung", "werte": {}}})

import gmsh  # noqa: E402
gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.model.occ.addBox(0, 0, 0, 100, 20, 10)
gmsh.model.occ.addBox(0, 0, 10, 100, 20, 10)
gmsh.model.occ.addCylinder(50, 10, 20, 0, 0, 30, 4)
gmsh.model.occ.synchronize()
gmsh.write("/tmp/drei.step")
gmsh.finalize()
k = hochladen("drei.step", open("/tmp/drei.step", "rb").read())
api(f"teile/{k}/name", "PUT", {"name": "Zwei Körper"})
f = api(f"teile/{k}")["fall"]
api(f"teile/{k}/fall", "PUT", f | {"koerper": {"2": "EN AW-6082 T651"}, "fugen": {"1-2": {"art": "kontakt", "mu": 0.2}}, "schrauben": {"3": 5000}})
print("fertig", nr, bg, k)
