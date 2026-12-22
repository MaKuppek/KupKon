"""Webserver: Teile verwalten, Rechnungen starten und abbrechen. Die Rechnung selbst steht in kern.py."""
import base64
import io
import json
import logging
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

import ablage
import blatt
import dfmea
import i18n
import beispiele
import bericht
import dynamik
import formel
import kern
import richtwerte
import scan
from vorlagen import V, VORLAGEN

HIER = Path(__file__).parent
DATEN = Path(os.environ.get("DATEN", "/daten"))
TEILE = DATEN / "teile"
MAX_DATEI = 100 * 1024 * 1024
ZEIT_LADEN, ZEIT_RECHNEN = 180, 1200
ZEIT_CAD = 1800  # eine große STEP-Baugruppe wird Teil für Teil vorbereitet
GRUNDLAGEN = json.loads((HIER / "werkstoffe.json").read_text())
KENNWERTE = {"Re": "Streckgrenze", "Rm": "Zugfestigkeit", "E": "E-Modul", "nu": "Querkontraktion", "dichte": "Dichte"}


def fehlende(w):
    """Was für die volle Rechnung noch fehlt. Re und Rm stehen bei Werten je Dicke in den Stufen."""
    noetig = [k for k in KENNWERTE if not (w.get("stufen") and k in ("Re", "Rm")) and not (k == "Re" and w.get("sproede"))]
    return [k for k in noetig if w.get(k) is None or (w[k] == 0 and k != "nu")]


def tcm_werkstoffe():
    """Mitgelieferte Normwerkstoffe (normwerkstoffe.json) und, falls vorhanden, die lokale Liste aus TCM (tcm_werkstoffe.json,
    nicht im öffentlichen Repo). Lücken mit gekennzeichneten Richtwerten gefüllt. Was sich nicht seriös füllen lässt, bleibt leer."""
    schon, aus = {n for w in GRUNDLAGEN for n in w["nummern"]}, []
    liste = {t["nummer"]: t | {"herkunft": "norm"} for t in json.loads((HIER / "normwerkstoffe.json").read_text())}
    if (tcm := HIER / "tcm_werkstoffe.json").exists():
        liste |= {t["nummer"]: t | {"herkunft": "tcm"} for t in json.loads(tcm.read_text())}
    for t in sorted(liste.values(), key=lambda t: t["nummer"]):
        n, iso, rm, zustand = t["nummer"], t["iso"], t["Rm"], t["zustand"]
        if n in schon:
            continue
        sproede = n.startswith("EN-GJL") or n in ("HG", "Hartmetall")
        w = {"name": f"{n} {t['kurz']}" if t["kurz"] and t["kurz"] != n else n, "tcm": t["herkunft"] == "tcm", "norm": t["herkunft"] == "norm", "sproede": sproede}
        fest = richtwerte.FESTIGKEIT.get(n)
        if isinstance(fest, list):
            w["stufen"] = [list(s) for s in fest]
        elif isinstance(fest, tuple):
            w["Re"], w["Rm"], zustand = fest
        elif fest and rm:
            w |= {"Re": fest, "Rm": rm}
        elif rm:
            w["Rm"] = rm
        if e := richtwerte.elastisch(n):
            w |= dict(zip(("E", "nu", "dichte"), e))
        if n in richtwerte.DRUCKFEST:
            w["Rd"] = richtwerte.DRUCKFEST[n]
        if n in richtwerte.KUNSTSTOFF:
            w["hinweis"] = "Kunststoff kriecht unter Dauerlast und wird bei Wärme weich. Die Werte gelten nur kurzzeitig bei Raumtemperatur, rechne mit deutlich höherer Sicherheit."
        elif fehlende(w):
            w["hinweis"] = richtwerte.grund(n, iso)
        w |= {"richtwert": not fehlende(w), "quelle": "Richtwerte nach üblichen Normtabellen, ungeprüft" + (f"; Zustand {zustand}" if zustand else "") + ((("; Zugfestigkeit aus TCM" if t["herkunft"] == "tcm" else "; Zugfestigkeit nach Norm") if rm and not isinstance(fest, (list, tuple)) else ""))}
        aus.append(w)
    return aus


TCM = tcm_werkstoffe()




EXPORT = {
    "ipt": "Inventor: Datei › Exportieren › CAD-Format, Dateityp STEP.", "iam": "Inventor: Datei › Exportieren › CAD-Format, Dateityp STEP.",
    "f3d": "Fusion: Datei › Exportieren, Typ STEP.", "prt": "Creo: Datei › Speichern unter › Kopie speichern, Typ STEP.",
    "asm": "Creo: Datei › Speichern unter › Kopie speichern, Typ STEP.",
    "dwg": "AutoCAD: Zeichnung über „Speichern unter“ als DXF speichern, 3D-Körper über den Befehl EXPORT als IGES.",
    "usdz": "Scan-App: statt USDZ als STL oder OBJ exportieren.", "glb": "Scan-App: statt GLB als STL oder OBJ exportieren."}
NETZE, ZEICHNUNGEN = ("stl", "obj", "ply", "3mf"), ("dxf", "pdf", "jpg", "jpeg", "png", "webp", "heic", "heif")

TEILE.mkdir(parents=True, exist_ok=True)
DB = DATEN / "kupkon.db"
if not DB.exists() and (DATEN / "kraefte.db").exists():  # Name vor KupKon
    (DATEN / "kraefte.db").rename(DB)


def db(sql, *werte):
    with sqlite3.connect(DB, timeout=10) as v:
        v.row_factory = sqlite3.Row
        zeilen = v.execute(sql, werte).fetchall()
    v.close()
    return zeilen


db("CREATE TABLE IF NOT EXISTS teile(id TEXT PRIMARY KEY, name TEXT NOT NULL, fall TEXT NOT NULL, angelegt TEXT DEFAULT CURRENT_TIMESTAMP)")
db("CREATE TABLE IF NOT EXISTS werkstoffe(name TEXT PRIMARY KEY, daten TEXT NOT NULL)")
db("CREATE TABLE IF NOT EXISTS rechnungen(id INTEGER PRIMARY KEY, teil TEXT NOT NULL, vorlage TEXT NOT NULL, daten TEXT NOT NULL)")
db("CREATE TABLE IF NOT EXISTS historie(id INTEGER PRIMARY KEY, teil TEXT NOT NULL, zeit TEXT NOT NULL, art TEXT NOT NULL, notiz TEXT NOT NULL DEFAULT '', ordner TEXT, daten TEXT NOT NULL)")
db("CREATE TABLE IF NOT EXISTS eigene(id TEXT PRIMARY KEY, daten TEXT NOT NULL)")
for spalte in ("art TEXT NOT NULL DEFAULT 'teil'", "glieder TEXT NOT NULL DEFAULT '[]'", "teil_von TEXT NOT NULL DEFAULT ''"):  # Baugruppen, nur hinzugefügt
    if spalte.split()[0] not in {z["name"] for z in db("PRAGMA table_info(teile)")}:
        db(f"ALTER TABLE teile ADD COLUMN {spalte}")
db("CREATE TABLE IF NOT EXISTS dfmea(teil TEXT PRIMARY KEY, daten TEXT NOT NULL)")
db("CREATE TABLE IF NOT EXISTS protokoll(id INTEGER PRIMARY KEY, zeit TEXT NOT NULL, aktion TEXT NOT NULL, art TEXT NOT NULL, name TEXT NOT NULL, teil TEXT, ziel TEXT, inhalt TEXT NOT NULL DEFAULT '', anzahl INTEGER NOT NULL DEFAULT 1)")
ZUSAMMEN = timedelta(minutes=15)
if not db("SELECT 1 FROM protokoll LIMIT 1"):  # Bestand von vor dem Protokoll einmal übernehmen
    for z in db("SELECT id, name, angelegt FROM teile"):
        db("INSERT INTO protokoll(zeit,aktion,art,name,teil,ziel,inhalt) VALUES(?,?,?,?,?,?,?)", z["angelegt"].replace(" ", "T") + "+00:00", "angelegt", "konstruktion", z["name"], z["id"], z["id"], "vor Beginn des Protokolls")
    for z in db("SELECT id, teil, zeit, art, ordner, daten FROM historie WHERE art IN ('stand', 'bericht') ORDER BY id"):
        db("INSERT INTO protokoll(zeit,aktion,art,name,teil,ziel,inhalt) VALUES(?,?,?,?,?,?,?)", z["zeit"], "angelegt", z["art"],
           Path(z["ordner"]).name if z["ordner"] else json.loads(z["daten"])["name"], z["teil"], f"h{z['id']}", "vor Beginn des Protokolls")


def protokoll(aktion, art, name, teil=None, ziel=None, inhalt=""):
    """Wer was angelegt, geändert oder gelöscht hat. Viele kleine Änderungen am selben Ding in kurzer Zeit werden ein Eintrag."""
    jetzt = datetime.now(timezone.utc)
    with sqlite3.connect(DB, timeout=10) as v:
        z = v.execute("SELECT id, zeit, aktion, inhalt FROM protokoll WHERE art=? AND ziel IS ? ORDER BY id DESC LIMIT 1", (art, ziel)).fetchone() if aktion == "geaendert" else None
        if z and z[2] == "geaendert" and z[3] == inhalt and jetzt - datetime.fromisoformat(z[1]) < ZUSAMMEN:
            v.execute("UPDATE protokoll SET zeit=?, name=?, anzahl=anzahl+1 WHERE id=?", (jetzt.isoformat(timespec="seconds"), name[:120], z[0]))
        else:
            v.execute("INSERT INTO protokoll(zeit,aktion,art,name,teil,ziel,inhalt) VALUES(?,?,?,?,?,?,?)", (jetzt.isoformat(timespec="seconds"), aktion, art, name[:120], teil, ziel, inhalt[:300]))
    v.close()

app = FastAPI(title="KupKon", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def nur_eigene_seite(anfrage: Request, weiter):
    """Fremde Webseiten im selben Browser dürfen die App weder steuern noch auslesen."""
    host = anfrage.headers.get("host", "")
    herkunft = anfrage.headers.get("origin")
    if host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost") or herkunft not in (None, f"http://{host}"):
        return JSONResponse({"detail": "Zugriff nur über localhost."}, 403)
    antwort = await weiter(anfrage)
    antwort.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'sha256-" + IMPORT_HASH +
                                                  "'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'")
    antwort.headers["X-Content-Type-Options"] = "nosniff"
    antwort.headers["Cache-Control"] = "no-cache"
    return antwort


def import_hash():
    import base64
    import hashlib
    text = re.search(r'<script type="importmap">(.*?)</script>', (HIER / "static/index.html").read_text(), re.S)[1]
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


IMPORT_HASH = import_hash()


# ---------------------------------------------------------------- Eingaben

Richtung = tuple[float, float, float]


class Werkstoff(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    """Lücken sind erlaubt, die App zeigt sie an. Unmögliche Werte nicht."""
    E: float | None = Field(None, gt=0, le=1e6, allow_inf_nan=False)
    nu: float | None = Field(None, ge=0, le=0.49, allow_inf_nan=False)
    dichte: float | None = Field(None, gt=0, le=30, allow_inf_nan=False)
    Re: float | None = Field(None, ge=0, le=5000, allow_inf_nan=False)
    Rm: float | None = Field(None, gt=0, le=5000, allow_inf_nan=False)
    Rd: float | None = Field(None, gt=0, le=20000, allow_inf_nan=False)
    stufen: list[tuple[float, float, float]] = Field([], max_length=20)  # bis Dicke, Re, Rm
    sproede: bool = False
    quelle: str = Field("", max_length=300)

    @model_validator(mode="after")
    def moeglich(self):
        for bis, re_, rm in self.stufen:
            if not (0 < bis <= 1e5 and 0 < rm <= 5000 and (0 < re_ <= 5000 or self.sproede)):
                raise ValueError("In den Werten je Dicke fehlt etwas.")
        if [s[0] for s in self.stufen] != sorted({s[0] for s in self.stufen}):
            raise ValueError("Jede Dicke darf nur einmal vorkommen.")
        for re_, rm in [(self.Re, self.Rm)] + [s[1:] for s in self.stufen]:
            if re_ and rm and re_ > rm:
                raise ValueError("Die Streckgrenze kann nicht höher sein als die Zugfestigkeit.")
            if self.E and rm and self.E < 10 * rm:
                raise ValueError("Der E-Modul ist zu klein. Trag ihn in MPa ein, Stahl hat 210.000.")
        return self


class Lager(BaseModel):
    art: Literal["fest", "gleitend", "bohrung"]
    flaechen: list[int] = Field(max_length=2000)
    axial: bool = True


class Last(BaseModel):
    art: Literal["kraft", "druck", "moment", "gewicht", "traegheit"]
    verlauf: Literal["ruhend", "schwellend", "wechselnd"] = "ruhend"
    beschl_g: float = Field(1, ge=-1e5, le=1e5, allow_inf_nan=False)
    flaechen: list[int] = Field([], max_length=2000)
    richtung: Literal["senkrecht"] | Richtung = (0, 0, -1)
    achse: Richtung = (0, 0, 1)
    kraft_N: float = Field(0, ge=-1e9, le=1e9, allow_inf_nan=False)
    wo: Literal["flaeche", "punkt", "abseits"] = "flaeche"
    ort: Richtung = (0, 0, 0)
    fleck: float = Field(10, gt=0, le=1e4)
    druck_bar: float = Field(0, ge=-1e5, le=1e5, allow_inf_nan=False)
    moment_Nm: float = Field(0, ge=-1e8, le=1e8, allow_inf_nan=False)

    @model_validator(mode="after")
    def richtung_da(self):
        for r in (self.richtung, self.achse):
            if r != "senkrecht" and not 1e-9 < sum(x * x for x in r) < 1e12:
                raise ValueError("Eine Richtung darf nicht 0/0/0 sein.")
        if not all(abs(x) < 1e6 for x in self.ort):
            raise ValueError("Die Koordinaten der Kraft sind ungültig.")
        if self.wo == "abseits" and self.richtung == "senkrecht":
            raise ValueError("Für eine Kraft abseits des Teils brauchst du eine feste Richtung.")
        return self


class Dynamik(BaseModel):
    """Einstellungen für Schwingung, Wechsellast und Stoß."""
    moden: int = Field(8, ge=1, le=20)
    drehzahl: float = Field(0, ge=0, le=1e6, allow_inf_nan=False)
    zaehne: int = Field(0, ge=0, le=1000)
    betrieb: Literal["langsam", "drehzahl", "zahn", "frei"] = "langsam"
    frequenz: float = Field(0, ge=0, le=1e6, allow_inf_nan=False)
    daempfung: float = Field(2, ge=0.05, le=50, allow_inf_nan=False)
    abstand: float = Field(20, ge=1, le=100, allow_inf_nan=False)
    rz: float = Field(25, ge=0.1, le=1000, allow_inf_nan=False)
    soll: float = Field(1.5, ge=1, le=20, allow_inf_nan=False)
    wechselfest: float | None = Field(None, gt=0, le=3000, allow_inf_nan=False)
    art: Literal["periodisch", "stoss"] = "periodisch"
    stoss_ms: float = Field(5, ge=0.001, le=10000, allow_inf_nan=False)


class Fuge(BaseModel):
    """Verbindung zweier Körper eines Baugruppenmodells."""
    art: Literal["fest", "kontakt"] = "fest"
    mu: float = Field(0.15, ge=0.05, le=0.8, allow_inf_nan=False)


class Fall(BaseModel):
    dynamik: Dynamik = Dynamik()
    koerper: dict[Annotated[str, Field(pattern=r"^\d{1,6}$")], Annotated[str, Field(min_length=1, max_length=120)]] = Field({}, max_length=500)  # Körper -> Werkstoff
    fugen: dict[Annotated[str, Field(pattern=r"^\d{1,6}-\d{1,6}$")], Fuge] = Field({}, max_length=500)
    schrauben: dict[Annotated[str, Field(pattern=r"^\d{1,6}$")], Annotated[float, Field(gt=0, le=1e7, allow_inf_nan=False)]] = Field({}, max_length=200)  # Körper -> Vorspannkraft in N
    werkstoff: str = Field("S235JR", max_length=120)
    verformung_max: float | None = Field(None, gt=0, le=1e4)
    dicke: float = Field(gt=0, le=1e5)
    soll: float = Field(1.5, ge=1, le=20)
    feinheit: Literal["schnell", "normal", "fein"] = "normal"
    lager: list[Lager] = Field([], max_length=50)
    lasten: list[Last] = Field([], max_length=50)


Zahl = Annotated[float, Field(allow_inf_nan=False)]
Text = Annotated[str, Field(max_length=2000)]
Kurz = Annotated[str, Field(min_length=1, max_length=80)]


class Rechnung(BaseModel):
    name: Kurz
    werte: dict[Kurz, Zahl | None] = Field({}, max_length=80)
    auswahl: dict[Kurz, Kurz] = Field({}, max_length=10)
    notiz: Text = ""
    blatt: str = Field("", max_length=20000)  # nur beim Rechenblatt: die getippten Zeilen


class Suche(BaseModel):
    groesse: Kurz
    ziel: Kurz = "auslastung"
    soll: Zahl = 1


class Eingabe(BaseModel):
    id: Kurz
    name: Kurz
    einheit: str = Field("", max_length=12)
    wert: Zahl | None = None
    aus: Literal["Re", "Rm", "E", "nu", "soll", None] = None


class Schritt(BaseModel):
    id: Kurz
    name: Kurz
    einheit: str = Field("", max_length=12)
    formel: str = Field(min_length=1, max_length=600)


class Nachweis(BaseModel):
    name: Kurz
    ist: Kurz
    grenze: Kurz
    min: bool = False


class EigeneVorlage(BaseModel):
    name: Kurz
    text: Text = ""
    quelle: str = Field("", max_length=200)
    skizze: str = Field("", max_length=30)
    bild: str = Field("", max_length=600_000, pattern=r"^(data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+)?$")
    eingaben: list[Eingabe] = Field(min_length=1, max_length=40)
    schritte: list[Schritt] = Field(min_length=1, max_length=60)
    nachweise: list[Nachweis] = Field([], max_length=20)


def alle_werkstoffe():
    """Mitgelieferte, eigene und TCM-Werkstoffe. Änderungen liegen nur in der Datenbank der App, das Original bleibt erhalten."""
    meine = {w["name"]: w for w in (json.loads(z["daten"]) for z in db("SELECT daten FROM werkstoffe ORDER BY name"))}
    original = {w["name"] for w in GRUNDLAGEN + TCM}
    def gueltig(w):
        return meine[w["name"]] | {"geaendert": True, "tcm": w.get("tcm", False)} if w["name"] in meine else w
    alle = [gueltig(w) for w in GRUNDLAGEN] + [w | {"eigen": True} for n, w in meine.items() if n not in original] + [gueltig(w) for w in TCM]
    return [w | {"fehlt": fehlende(w)} for w in alle]


def ermuedungsgruppe(w):
    """Werkstoffgruppe für die Dauerfestigkeit. None, wenn es keine belegten Beiwerte gibt."""
    n, q = w["name"], w.get("quelle", "")
    for anfang, g in (("EN-GJLA", None), ("EN-GJSA", None), ("EN-GJL", "gjl"), ("EN-GJS", "gjs"), ("EN-GJM", "gjm"), ("EN AC", "aluguss"), ("EN AW", "alu"), ("3.5", None), ("3.7", None), ("3.", "alu")):
        if n.startswith(anfang):
            return g
    if "Stahlguss" in q or re.search(r"\bG[SEPX]?[- ]?\w*\d", n.split(" ", 1)[-1]) and n.startswith("1."):
        return "stahlguss"
    if n.startswith("1.4"):
        return "nichtrostend"
    if w.get("sproede"):
        return "gjl"
    return "stahl" if n.startswith("1.") or (190000 <= (w.get("E") or 0) <= 220000 and not n.startswith(("2.", "N"))) else "alu" if 65000 <= (w.get("E") or 0) <= 75000 else None


def gleiche_werte(a, b):
    """Nur was in die Rechnung eingeht, nicht Quelle oder Herkunft."""
    return all((a.get(k) or 0) == (b.get(k) or 0) for k in (*KENNWERTE, "Rd", "sproede"))


def kennwerte(w, dicke):
    """Streckgrenze und Zugfestigkeit passend zur Dicke. None, wenn dafür nichts hinterlegt ist."""
    w = dict(w)
    if stufen := w.pop("stufen", None):
        passend = next((s for s in stufen if dicke <= s[0]), None)
        if not passend:
            return None
        w |= {"Re": passend[1], "Rm": passend[2]}
    if w.get("sproede") and not w.get("Rd"):
        w["Rd"] = w.get("Rm")  # ohne Angabe auf der sicheren Seite
    return w


# ---------------------------------------------------------------- Prozesse

class Lauf:
    """Ein Rechenprozess je Teil, höchstens eine Rechnung gleichzeitig."""
    aktiv: dict[str, "Lauf"] = {}
    schloss = threading.Lock()
    platz = threading.Semaphore(1)

    def __init__(self, teil, befehl, zeit, danach=None):
        self.teil, self.befehl, self.zeit, self.danach, self.eintrag = teil, befehl, zeit, danach, None
        self.prozess, self.abgebrochen = None, False
        self.fertig = threading.Event()
        with self.schloss:
            if (alt := self.aktiv.get(teil)) and not alt.fertig.is_set():
                raise HTTPException(409, "Für dieses Teil läuft schon eine Rechnung.")
            self.aktiv[teil] = self
        ordner = TEILE / teil
        (ordner / "fehler.txt").unlink(missing_ok=True)
        kern.melde(ordner, "Wartet auf freien Platz", 0)
        threading.Thread(target=self.arbeiten, args=(ordner,), daemon=True).start()

    def arbeiten(self, ordner):
        try:
            with self.platz:
                if self.abgebrochen:
                    return
                with open(ordner / "protokoll.txt", "w") as protokoll:
                    self.prozess = subprocess.Popen([sys.executable, *self.befehl], cwd=HIER, start_new_session=True,
                                                    stdout=protokoll, stderr=subprocess.STDOUT)
                try:
                    code = self.prozess.wait(self.zeit)
                except subprocess.TimeoutExpired:
                    self.toeten()
                    (ordner / "fehler.txt").write_text(f"Das Einlesen hat länger als {self.zeit // 60} Minuten gedauert und wurde abgebrochen. Die Datei ist zu groß oder zu verwickelt."
                                                       if self.befehl[1:2] == ["laden"] else f"Nach {self.zeit // 60} Minuten abgebrochen. Wähle eine gröbere Stufe.")
                    return
                if code and not self.abgebrochen and not (ordner / "fehler.txt").exists():
                    (ordner / "fehler.txt").write_text(
                        "Der Arbeitsspeicher reicht nicht. Wähle eine gröbere Stufe." if code == -signal.SIGKILL else
                        "Die Rechnung ist unerwartet abgebrochen. Einzelheiten stehen in protokoll.txt des Teils.")
                if not code and not self.abgebrochen and self.danach:
                    try:
                        self.eintrag = self.danach()
                    except Exception:  # die Historie darf ein fertiges Ergebnis nie verderben
                        logging.getLogger("uvicorn.error").exception("Historie")
        finally:
            for muster in ("grob.*", "fein.*"):
                for rest in ordner.glob(muster):
                    rest.unlink(missing_ok=True)
            self.fertig.set()

    def toeten(self):
        if self.prozess and self.prozess.poll() is None:
            os.killpg(self.prozess.pid, signal.SIGKILL)
            self.prozess.wait()

    def abbrechen(self):
        self.abgebrochen = True
        self.toeten()


def teil_holen(nr):
    if not re.fullmatch(r"[0-9a-f]{32}", nr) or not (z := db("SELECT * FROM teile WHERE id=?", nr)):
        raise HTTPException(404, "Das Teil gibt es nicht.")
    return z[0], TEILE / nr


def neuer_ordner(teil):
    """Neue Konstruktion oder eine vorhandene, die noch kein Modell hat."""
    if teil:
        ordner = teil_holen(teil)[1]
        if (ordner / "anzeige.json").exists():
            raise HTTPException(409, "Diese Konstruktion hat schon ein Modell.")
        return ordner
    ordner = TEILE / uuid.uuid4().hex
    ordner.mkdir()
    return ordner


def verwerfen(ordner):
    """Nach einem Fehler: Dateien weg. Eine Konstruktion, die es schon gab, bleibt leer bestehen."""
    shutil.rmtree(ordner)
    if db("SELECT 1 FROM teile WHERE id=?", ordner.name):
        ordner.mkdir()


EINLESEN = {}  # Ordner, der gerade hochgeladen und eingelesen wird; die Oberfläche fragt den Fortschritt ab


def ausfuehren(ordner, *befehl, zeit=ZEIT_LADEN):
    """Startet einen Vorbereitungsschritt und wartet darauf. Das dauert Sekunden, die Oberfläche zeigt so lange einen Ladering."""
    Lauf(ordner.name, [befehl[0], befehl[1], str(ordner)], zeit).fertig.wait()
    if (fehler := ordner / "fehler.txt").exists():
        raise HTTPException(422, fehler.read_text())


def teil_anlegen(name, ordner, befehl, zeit=ZEIT_LADEN):
    """Liest ein Teil ein und legt die Konstruktion an. Misslingt es, bleibt nichts zurück."""
    try:
        ausfuehren(ordner, *befehl, zeit=zeit)
    except HTTPException:
        verwerfen(ordner)
        raise
    if (ordner / "zerlegt.json").exists():
        return baugruppe_aus_datei(name, ordner)
    if not (ordner / "anzeige.json").exists():  # Scan oder Zeichnung: erst vorbereiten
        if not db("SELECT 1 FROM teile WHERE id=?", ordner.name):
            db("INSERT INTO teile(id,name,fall) VALUES(?,?,?)", ordner.name, name, Fall(dicke=16).model_dump_json())
        return {"id": ordner.name}
    return modell_uebernehmen(name, ordner)


def baugruppe_aus_datei(name, ordner):
    """Große STEP-Baugruppe: jedes vorbereitete Teil wird eine eigene Konstruktion, die Baugruppe bekommt die Stückliste."""
    z = json.loads((ordner / "zerlegt.json").read_text())
    glieder, fehler = [], []
    for t in z["teile"]:
        quelle = ordner / "teile" / t["ordner"]
        neu = TEILE / uuid.uuid4().hex
        if t.get("fehler") or not (quelle / "anzeige.json").exists():  # bleibt in der Stückliste, nur ohne Modell
            fehler.append({"name": t["name"], "anzahl": t["anzahl"], "fehler": t.get("fehler", "")})
            neu.mkdir()
            db("INSERT INTO teile(id,name,fall) VALUES(?,?,?)", neu.name, t["name"], Fall(dicke=16).model_dump_json())
        else:
            shutil.move(quelle, neu)
            modell_uebernehmen(t["name"], neu)
        db("UPDATE teile SET teil_von=? WHERE id=?", ordner.name, neu.name)
        t["teil"] = neu.name
        glieder.append({"teil": neu.name, "anzahl": t["anzahl"]})
    shutil.rmtree(ordner / "teile", ignore_errors=True)
    (ordner / "zerlegt.json").write_text(json.dumps(z, ensure_ascii=False))
    if (a := ordner / "ansicht.json").exists():  # Teile der Gesamtansicht mit ihrer Konstruktion verknüpfen
        k = json.loads(a.read_text())
        nach = {t["ordner"]: t.get("teil") for t in z["teile"]}
        k["teile"] = [x | {"teil": nach.get(x["ordner"])} for x in k["teile"]]
        a.write_text(json.dumps(k, ensure_ascii=False))
    if db("SELECT 1 FROM teile WHERE id=?", ordner.name):
        db("UPDATE teile SET art='baugruppe', glieder=? WHERE id=?", json.dumps(glieder), ordner.name)
    else:
        db("INSERT INTO teile(id,name,fall,art,glieder) VALUES(?,?,?,?,?)", ordner.name, name, Fall(dicke=16).model_dump_json(), "baugruppe", json.dumps(glieder))
    return {"id": ordner.name, "zerlegt": {"koerper": z["koerper"], "teile": len(glieder), "fehler": fehler}}


def modell_uebernehmen(name, ordner, behalten=("werkstoff", "soll", "dicke")):
    k = json.loads((ordner / "anzeige.json").read_text())
    dicke = min(b - a for a, b in zip(*k["kasten"]))
    fall = Fall(dicke=round(max(dicke, 0.01), 2)).model_dump()
    if (start := ordner / "start.json").exists():
        fall |= json.loads(start.read_text())
        fall = Fall(**fall).model_dump()
    if da := db("SELECT fall FROM teile WHERE id=?", ordner.name):
        alt = json.loads(da[0]["fall"])
        db("UPDATE teile SET fall=? WHERE id=?", json.dumps(fall | {k: alt[k] for k in behalten}), ordner.name)
    else:
        db("INSERT INTO teile(id,name,fall) VALUES(?,?,?)", ordner.name, name, json.dumps(fall))
    return {"id": ordner.name}


# ---------------------------------------------------------------- Schnittstelle

@app.get("/api/start")
def uebersicht():
    return {"teile": [{"id": z["id"], "name": z["name"], "art": z["art"], "stand": urteil(z["id"])["stand"], "eigene": z["eigene"]}
                      for z in db("SELECT id,name,art,(SELECT COUNT(*) FROM teile u WHERE u.teil_von=t.id) AS eigene FROM teile t "
                                  "WHERE teil_von='' OR teil_von NOT IN (SELECT id FROM teile) ORDER BY angelegt DESC, rowid DESC")],
            "werkstoffe": alle_werkstoffe(), "beispiele": {k: v[0] for k, v in beispiele.BEISPIELE.items()}, "vorlagen": V + eigene_vorlagen(), "einheiten": formel.EINHEITEN, "appimage": APPIMAGE}


@app.post("/api/teile")
def hochladen(datei: UploadFile = File(), teil: str | None = None):
    name = Path((datei.filename or "Teil").replace("\\", "/")).name
    endung = name.rsplit(".", 1)[-1].lower()
    art = {"stp": "step", "igs": "iges"}.get(endung, endung)
    if art not in ("step", "iges", *NETZE, *ZEICHNUNGEN):
        raise HTTPException(415, EXPORT.get(endung, "Dieses Format kenne ich nicht.") + " Geeignet sind STEP, IGES, STL, OBJ, PLY, 3MF, DXF, PDF, JPG, PNG und HEIC.")
    ordner = neuer_ordner(teil)
    for alt in ordner.iterdir():  # frühere, nicht fertig vorbereitete Datei
        alt.unlink()
    ziel = ordner / f"original.{art}"
    groesse = 0
    try:
        with open(ziel, "wb") as f:
            while stueck := datei.file.read(1 << 20):
                groesse += len(stueck)
                if groesse > MAX_DATEI:
                    raise HTTPException(413, "Die Datei ist größer als 100 MB.")
                f.write(stueck)
        with open(ziel, "rb") as f:
            kopf = f.read(400)
        if not {"step": b"ISO-10303-21" in kopf, "iges": kopf[72:73] == b"S", "3mf": kopf[:2] == b"PK", "ply": kopf[:3] == b"ply", "pdf": b"%PDF" in kopf,
                "png": kopf[1:4] == b"PNG", "jpg": kopf[:2] == b"\xff\xd8", "jpeg": kopf[:2] == b"\xff\xd8", "webp": kopf[8:12] == b"WEBP"}.get(art, len(kopf) > 40):
            raise HTTPException(415, f"Der Inhalt passt nicht zur Endung .{endung}.")
    except HTTPException:
        verwerfen(ordner)
        raise
    EINLESEN["ordner"] = ordner
    try:
        aus = teil_anlegen(name.rsplit(".", 1)[0][:80] or "Teil", ordner, ["kern.py" if art in ("step", "iges") else "scan.py" if endung in NETZE else "kontur.py", "laden"],
                           ZEIT_CAD if art in ("step", "iges") else ZEIT_LADEN)
    finally:
        EINLESEN.pop("ordner", None)
    if z := aus.get("zerlegt"):
        protokoll("geaendert" if teil else "angelegt", "baugruppe", teil_holen(aus["id"])[0]["name"], aus["id"], aus["id"],
                  f"aus Datei {name}: {z['teile']} Teile aus {z['koerper']} Körpern" + (f", {len(z['fehler'])} ohne Modell" if z["fehler"] else ""))
    elif teil:
        protokoll("geaendert", "konstruktion", teil_holen(teil)[0]["name"], teil, teil, f"Datei geladen: {name}")
    else:
        protokoll("angelegt", "konstruktion", teil_holen(aus["id"])[0]["name"], aus["id"], aus["id"], f"aus Datei {name}")
    return aus


@app.get("/api/einlesen")
def einlesen_stand():
    """Fortschritt beim Hochladen; die Konstruktion hat da noch keine Nummer, die die Oberfläche kennt."""
    try:
        return json.loads((EINLESEN["ordner"] / "stand.json").read_text())
    except (KeyError, OSError, ValueError):
        return {}


@app.post("/api/beispiele/{name}")
def beispiel(name: str):
    if name not in beispiele.BEISPIELE:
        raise HTTPException(404, "Das Beispiel gibt es nicht.")
    ordner = neuer_ordner(None)
    aus = teil_anlegen(beispiele.BEISPIELE[name][0], ordner, ["beispiele.py", name])
    protokoll("angelegt", "konstruktion", beispiele.BEISPIELE[name][0], aus["id"], aus["id"], "Beispiel")
    return aus


@app.get("/api/teile/{nr}")
def teil(nr: str):
    z, ordner = teil_holen(nr)
    aus = {"id": nr, "name": z["name"], "fall": Fall(**json.loads(z["fall"])).model_dump(), "anzeige": None, "ergebnis": ergebnis_holen(ordner), "dynamik": ergebnis_holen(ordner, "dynamik"),
           "gruppe": (dynamik.GRUPPEN.get(ermuedungsgruppe(next((w for w in alle_werkstoffe() if w["name"] == json.loads(z["fall"])["werkstoff"]), {"name": ""})), [None]))[0],
           "rechnungen": rechnungen(nr), "urteil": urteil(nr), "vorstufe": vorstufe(ordner), "art": z["art"], "glieder": glieder_info(nr),
           "masse_kg": masse_von(nr), "in": [{"id": x["id"], "name": x["name"]} for x in enthalten_in(nr)]}
    if (ordner / "ansicht.json").exists():  # Gesamtansicht einer eingelesenen Baugruppe, nur zum Anschauen
        aus["ansicht"] = json.loads((ordner / "ansicht.json").read_text())
    if (ordner / "anzeige.json").exists():
        k = json.loads((ordner / "anzeige.json").read_text())
        aus |= {"anzeige": k, "schaetzung": {s: kern.schaetzen(k, s) for s in kern.ZIEL}}
    return aus


def vorstufe(ordner):
    """Was vor dem Modell kommt: ein Scan oder eine Zeichnung, mit den zuletzt gewählten Einstellungen."""
    for art, datei, einstellung in (("scan", "scan.json", "vorbereitung.json"), ("zeichnung", "zeichnung.json", "kontur.json")):
        if (ordner / datei).exists():
            alt = ordner / einstellung
            return {"art": art, "kopf": json.loads((ordner / datei).read_text()), "zuletzt": json.loads(alt.read_text()) if alt.exists() else None}
    return None


@app.get("/api/teile/{nr}/bild.jpg")
def bild(nr: str):
    pfad = teil_holen(nr)[1] / "bild.jpg"
    if not pfad.exists():
        raise HTTPException(404, "Es gibt kein Bild.")
    return FileResponse(pfad, media_type="image/jpeg")


class Scan(BaseModel):
    faktor: float = Field(gt=0, le=1e6, allow_inf_nan=False)
    drehung: tuple[Richtung, Richtung, Richtung] = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    glaetten: int = Field(0, ge=0, le=3)
    genau: bool = False

    @model_validator(mode="after")
    def nur_drehen(self):
        d = self.drehung
        if any(abs(sum(a * b for a, b in zip(d[i], d[j])) - (i == j)) > 1e-3 for i in range(3) for j in range(3)):
            raise ValueError("Die Ausrichtung ist ungültig.")
        return self


Punkt = tuple[Zahl, Zahl]


class Linienstueck(BaseModel):
    t: Literal["l", "b", "s"]
    p: Punkt
    m: Punkt | None = None
    ps: list[Punkt] = Field([], max_length=200)

    @model_validator(mode="after")
    def vollstaendig(self):
        if self.t == "b" and self.m is None:
            raise ValueError("Einem Bogen fehlt der mittlere Punkt.")
        return self


class Schleife(BaseModel):
    typ: Literal["zug", "kreis"]
    x: Zahl = 0
    y: Zahl = 0
    r: float = Field(1, gt=0, allow_inf_nan=False)
    start: Punkt = (0, 0)
    teile: list[Linienstueck] = Field([], max_length=3000)


class Kontur(BaseModel):
    schleifen: list[Schleife] = Field(min_length=1, max_length=2000)
    faktor: float = Field(1, gt=0, le=1e6, allow_inf_nan=False)
    art: Literal["platte", "dreh"] = "platte"
    dicke: float = Field(10, gt=0, le=1e5, allow_inf_nan=False)
    achse: Literal["x", "y"] = "x"
    abstand: float = Field(0, ge=0, le=1e5, allow_inf_nan=False)


class Viereck(BaseModel):
    punkte: tuple[Punkt, Punkt, Punkt, Punkt]
    breite: float = Field(gt=0, le=1e5, allow_inf_nan=False)
    hoehe: float = Field(gt=0, le=1e5, allow_inf_nan=False)


def aus_vorstufe(nr, art, einstellung, daten, *befehl):
    protokoll("geaendert", "konstruktion", teil_holen(nr)[0]["name"], nr, nr, "3D-Modell aus Scan erzeugt" if art == "scan" else "3D-Modell aus Zeichnung erzeugt")
    """Baut das Modell neu. Lager, Lasten und Ergebnis passen danach nicht mehr und werden geleert."""
    z, ordner = teil_holen(nr)
    if (vorstufe(ordner) or {}).get("art") != art:
        raise HTTPException(422, "Dazu gibt es keine passende Datei.")
    modell = [ordner / x for x in ("anzeige.json", "anzeige.bin", "koerper.npz", "referenz.npz", "teil.brep", "kontur.step", einstellung)]
    vorher = {x: x.read_bytes() for x in modell if x.exists()}
    (ordner / einstellung).write_text(json.dumps(daten))
    try:
        ausfuehren(ordner, *befehl)
    except HTTPException:  # das bisherige Modell bleibt unversehrt, ein halbes neues verschwindet
        for x in modell:
            x.write_bytes(vorher[x]) if x in vorher else x.unlink(missing_ok=True)
        raise
    for x in ("ergebnis.json", "ergebnis.bin", "start.json", "dynamik.json", "dynamik.bin", "basis.npz"):
        (ordner / x).unlink(missing_ok=True)
    return modell_uebernehmen(z["name"], ordner, ("werkstoff", "soll", "dicke") if modell[0] in vorher else ("werkstoff", "soll"))


@app.post("/api/teile/{nr}/scan")
def scan_uebernehmen(nr: str, s: Scan):
    return aus_vorstufe(nr, "scan", "vorbereitung.json", s.model_dump(), "scan.py", "koerper")


@app.post("/api/teile/{nr}/kontur")
def kontur_uebernehmen(nr: str, k: Kontur):
    quelle = ((vorstufe(teil_holen(nr)[1]) or {}).get("kopf") or {}).get("art")
    return aus_vorstufe(nr, "zeichnung", "kontur.json", k.model_dump() | {"grob": quelle == "bild", "quelle": quelle}, "kontur.py", "koerper")


@app.post("/api/teile/{nr}/entzerren")
def bild_entzerren(nr: str, v: Viereck):
    ordner = teil_holen(nr)[1]
    if not (ordner / "bild.jpg").exists():
        raise HTTPException(422, "Es gibt kein Bild zum Entzerren.")
    (ordner / "entzerren.json").write_text(v.model_dump_json())
    ausfuehren(ordner, "kontur.py", "entzerren")
    return vorstufe(ordner)


@app.post("/api/teile/{nr}/seite")
def bild_neu(nr: str, seite: Annotated[int, Body(embed=True, ge=0, le=5000)] = 0):
    """Andere PDF-Seite oder das unveränderte Bild neu laden."""
    ordner = teil_holen(nr)[1]
    if not (ordner / "bild.jpg").exists() or not list(ordner.glob("original.*")):
        raise HTTPException(422, "Es gibt kein Bild.")
    (ordner / "seite.txt").write_text(str(seite))
    ausfuehren(ordner, "kontur.py", "laden")
    return vorstufe(ordner)


@app.post("/api/zeichnung")
def leere_zeichnung(teil: str | None = None):
    """Kontur ohne Vorlage selbst zeichnen."""
    ordner = neuer_ordner(teil)
    (ordner / "zeichnung.json").write_text(json.dumps({"art": "leer"}))
    if not teil:
        db("INSERT INTO teile(id,name,fall) VALUES(?,?,?)", ordner.name, "Neue Kontur", Fall(dicke=16).model_dump_json())
        protokoll("angelegt", "konstruktion", "Neue Kontur", ordner.name, ordner.name, "Kontur selbst zeichnen")
    return {"id": ordner.name}


@app.post("/api/teile/{nr}/pinsel")
def pinseln(nr: str, dreiecke: Annotated[list[int], Body(embed=True, min_length=1, max_length=200_000)]):
    """Angemalte Dreiecke eines Scans werden eine eigene, wählbare Fläche."""
    ordner = teil_holen(nr)[1]
    if not (ordner / "referenz.npz").exists():
        raise HTTPException(422, "Der Pinsel ist nur für Scans da.")
    if (l := Lauf.aktiv.get(nr)) and not l.fertig.is_set():
        raise HTTPException(409, "Warte, bis die Rechnung fertig ist.")
    if min(dreiecke) < 0 or max(dreiecke) >= json.loads((ordner / "anzeige.json").read_text())["felder"]["flaeche"][1]:
        raise HTTPException(422, "Diese Stelle gibt es nicht.")
    protokoll("geaendert", "konstruktion", teil_holen(nr)[0]["name"], nr, nr, "Fläche am Scan markiert")
    return {"nr": scan.pinseln(ordner, dreiecke), "anzeige": json.loads((ordner / "anzeige.json").read_text())}


@app.get("/api/teile/{nr}/{datei}.bin")
def daten(nr: str, datei: Literal["anzeige", "ergebnis", "scan", "dynamik", "ansicht"]):
    pfad = teil_holen(nr)[1] / f"{datei}.bin"
    if not pfad.exists():
        raise HTTPException(404, "Noch kein Ergebnis.")
    return FileResponse(pfad, media_type="application/octet-stream")


@app.put("/api/teile/{nr}/fall")
def fall_sichern(nr: str, fall: Fall):
    z, _ = teil_holen(nr)
    if json.loads(z["fall"]) != fall.model_dump():
        protokoll("geaendert", "konstruktion", z["name"], nr, nr, "Werkstoff, Lager, Lasten oder Einstellungen")
    db("UPDATE teile SET fall=? WHERE id=?", fall.model_dump_json(), nr)
    return {}


@app.put("/api/teile/{nr}/name")
def umbenennen(nr: str, name: Annotated[str, Body(embed=True, min_length=1, max_length=80)]):
    alt = teil_holen(nr)[0]["name"]
    if alt != name:
        protokoll("geaendert", "konstruktion", name, nr, nr, f"umbenannt, vorher: {alt}")
    db("UPDATE teile SET name=? WHERE id=?", name, nr)
    return {}


@app.delete("/api/teile/{nr}")
def loeschen(nr: str):
    z, ordner = teil_holen(nr)
    n = len(db("SELECT 1 FROM rechnungen WHERE teil=?", nr))
    eigene = [u["id"] for u in db("SELECT id FROM teile WHERE teil_von=?", nr)]  # aus derselben Datei eingelesene Teile
    zusatz = ([f"mit {n} Berechnung{'en' if n != 1 else ''}"] if n else []) + ([f"mit {len(eigene)} eingelesenen Teilen"] if eigene else [])
    protokoll("geloescht", "baugruppe" if z["art"] == "baugruppe" else "konstruktion", z["name"], nr, nr, ", ".join(zusatz))
    for u in [nr, *eigene]:
        if u != nr:
            ordner = teil_holen(u)[1]
        if lauf := Lauf.aktiv.pop(u, None):
            lauf.abbrechen()
            lauf.fertig.wait(10)
        for b in enthalten_in(u):
            db("UPDATE teile SET glieder=? WHERE id=?", json.dumps([g for g in json.loads(b["glieder"]) if g["teil"] != u]), b["id"])
            if u == nr:
                protokoll("geaendert", "baugruppe", b["name"], b["id"], b["id"], f"{z['name']} entfernt, weil gelöscht")
        db("DELETE FROM rechnungen WHERE teil=?", u)
        db("DELETE FROM dfmea WHERE teil=?", u)
        db("DELETE FROM teile WHERE id=?", u)
        shutil.rmtree(ordner, ignore_errors=True)
    return {}


def ohne_dynamik(f):
    """Was in die Statik eingeht."""
    return {k: v for k, v in f.items() if k not in ("verformung_max", "dynamik", "lasten")} | {"lasten": [{k: v for k, v in l.items() if k != "verlauf"} for l in f["lasten"]]}


def nur_dynamik(f):
    return {k: v for k, v in f.items() if k not in ("verformung_max",)}


@app.post("/api/teile/{nr}/rechnen")
def rechnen(nr: str, fall: Fall):
    return auftrag_starten(nr, fall, "kern.py", "rechnen")


@app.post("/api/teile/{nr}/dynamik")
def dynamik_rechnen(nr: str, fall: Fall):
    return auftrag_starten(nr, fall, "dynamik.py")


def auftrag_starten(nr, fall, *befehl):
    _, ordner = teil_holen(nr)
    w = next((w for w in alle_werkstoffe() if w["name"] == fall.werkstoff), None)
    if not w:
        raise HTTPException(422, "Den Werkstoff gibt es nicht mehr.")
    if not (ordner / "anzeige.json").exists():
        raise HTTPException(422, "Diese Konstruktion hat noch kein 3D-Modell.")
    if w["fehlt"]:
        raise HTTPException(422, f"Für {w['name']} fehlt noch: {', '.join(KENNWERTE[k] for k in w['fehlt'])}.")
    werte = kennwerte(w, fall.dicke)
    if not werte:
        raise HTTPException(422, f"Für {w['name']} sind bei {fall.dicke:g} mm Dicke keine Kennwerte hinterlegt. "
                                 "Lege einen eigenen Werkstoff an.")
    lauf = Lauf.aktiv.get(nr)
    if lauf and not lauf.fertig.is_set():
        raise HTTPException(409, "Für dieses Teil läuft schon eine Rechnung.")
    zusatz = baugruppe_im_modell(ordner, fall)
    if befehl[0] == "dynamik.py" and (zusatz["koerper_werkstoffe"] or zusatz["kontakte"] or zusatz["schrauben"]):
        raise HTTPException(422, "Die Dynamik rechnet Baugruppen bisher nur fest verbunden, ohne Vorspannung und aus einem Werkstoff. Stell dafür unter Statik alle Körper auf den Werkstoff der Konstruktion, alle Fugen auf fest und nimm die Vorspannkräfte heraus.")
    andere = [kennwerte(a, fall.dicke) for a in alle_werkstoffe()
              if not a["fehlt"] and not a.get("richtwert") and not a.get("sproede") and abs(a["E"] / w["E"] - 1) < 0.1 and a["name"] != w["name"]]
    auftrag = fall.model_dump() | {"werkstoff": werte, "alternativen": [{"name": a["name"], "Re": a["Re"]} for a in andere if a],
                                   "eingabe": fall.model_dump(), "gruppe": ermuedungsgruppe(w)} | zusatz
    (ordner / "fall.json").write_text(json.dumps(auftrag))
    if json.loads(teil_holen(nr)[0]["fall"]) != fall.model_dump():
        protokoll("geaendert", "konstruktion", teil_holen(nr)[0]["name"], nr, nr, "Werkstoff, Lager, Lasten oder Einstellungen")
    db("UPDATE teile SET fall=? WHERE id=?", fall.model_dump_json(), nr)
    Lauf(nr, [*befehl, str(ordner)], ZEIT_RECHNEN, lambda: festhalten(nr, "dynamik" if befehl[0] == "dynamik.py" else "statik"))
    return {}


def baugruppe_im_modell(ordner, fall):
    """Werkstoff je Körper und Kontaktfugen für den Rechenkern. Nur, was vom Werkstoff der Konstruktion oder von „fest“ abweicht."""
    k = json.loads((ordner / "anzeige.json").read_text())
    koerper = {x["nr"]: x for x in k.get("koerper_liste", [])}
    stoffe, kontakte = {}, []
    for nr_, name in fall.koerper.items():
        if int(nr_) not in koerper or name == fall.werkstoff:
            continue
        w = next((w for w in alle_werkstoffe() if w["name"] == name), None)
        if not w or w["fehlt"]:
            raise HTTPException(422, f"{koerper[int(nr_)]['name']}: Den Werkstoff {name} gibt es nicht oder ihm fehlen Kennwerte.")
        if not (werte := kennwerte(w, fall.dicke)):
            raise HTTPException(422, f"{koerper[int(nr_)]['name']}: Für {name} sind bei {fall.dicke:g} mm Dicke keine Kennwerte hinterlegt.")
        stoffe[nr_] = werte
    for x in k.get("fugen", []):
        f = fall.fugen.get(x["paar"])
        if f and f.art == "kontakt":
            kontakte.append({"paar": x["paar"], "flaechen": x["flaechen"], "mu": f.mu})
    flaechen, schrauben = {x["nr"]: x for x in k["flaechen"]}, []
    for nr_, kraft in fall.schrauben.items():
        if int(nr_) not in koerper:
            continue
        schaft = max((flaechen[s] for s in koerper[int(nr_)]["flaechen"] if s in flaechen and flaechen[s]["art"] == "zapfen"), key=lambda x: x["flaeche"], default=None)
        if not schaft:
            raise HTTPException(422, f"{koerper[int(nr_)]['name']} hat keinen runden Schaft. Vorspannen lässt sich nur eine Schraube oder ein Bolzen.")
        schrauben.append({"koerper": int(nr_), "kraft": kraft, "achse": schaft["achse"], "mitte": schaft["mitte"]})
    return {"koerper_werkstoffe": stoffe, "kontakte": kontakte, "schrauben": schrauben}


@app.get("/api/teile/{nr}/stand")
def stand(nr: str):
    _, ordner = teil_holen(nr)
    lauf = Lauf.aktiv.get(nr)
    if lauf and not lauf.fertig.is_set():
        return {"laeuft": True} | json.loads((ordner / "stand.json").read_text())
    fehler = ordner / "fehler.txt"
    return {"laeuft": False, "abgebrochen": bool(lauf and lauf.abgebrochen), "eintrag": lauf.eintrag if lauf else None, "fehler": fehler.read_text() if fehler.exists() else None}


@app.post("/api/teile/{nr}/abbrechen")
def abbrechen(nr: str):
    teil_holen(nr)
    if lauf := Lauf.aktiv.get(nr):
        lauf.abbrechen()
        lauf.fertig.wait(10)
    return {}


@app.put("/api/werkstoffe")
def werkstoff_sichern(w: Werkstoff):
    neu = not db("SELECT 1 FROM werkstoffe WHERE name=?", w.name) and all(x["name"] != w.name for x in GRUNDLAGEN + TCM)
    protokoll("angelegt" if neu else "geaendert", "werkstoff", w.name, ziel=w.name, inhalt="" if neu else "Kennwerte")
    db("INSERT OR REPLACE INTO werkstoffe VALUES(?,?)", w.name, w.model_dump_json())
    return alle_werkstoffe()


@app.delete("/api/werkstoffe/{name:path}")
def werkstoff_loeschen(name: str):
    """Geänderte Werkstoffe gehen aufs Original zurück, eigene verschwinden."""
    if all(w["name"] != name for w in GRUNDLAGEN + TCM):
        if n := sum(json.loads(z["fall"])["werkstoff"] == name for z in db("SELECT fall FROM teile")):
            raise HTTPException(409, f"Der Werkstoff wird noch in {n} Konstruktion{'en' if n > 1 else ''} verwendet.")
    if db("SELECT 1 FROM werkstoffe WHERE name=?", name):
        mitgeliefert = any(w["name"] == name for w in GRUNDLAGEN + TCM)
        protokoll("geaendert" if mitgeliefert else "geloescht", "werkstoff", name, ziel=name, inhalt="auf mitgelieferte Werte zurückgesetzt" if mitgeliefert else "")
    db("DELETE FROM werkstoffe WHERE name=?", name)
    return alle_werkstoffe()


# ---------------------------------------------------------------- Rechner

def eigene_vorlagen():
    return [json.loads(z["daten"]) | {"id": z["id"], "gruppe": "Eigene Formeln", "eigen": True} for z in db("SELECT * FROM eigene ORDER BY rowid")]


def vorlage_von(id, daten, k):
    """Vorlage einer Berechnung; ein Rechenblatt baut sie aus seinen Zeilen."""
    if id == "blatt":
        return blatt.vorlage(daten.get("blatt", ""), k)[0]
    return vorlage_holen(id)


def vorlage_holen(id):
    if id == "blatt":
        return {"id": "blatt", "name": "Rechenblatt", "text": "", "quelle": "", "eingaben": [], "schritte": [], "nachweise": []}
    if v := VORLAGEN.get(id) or next((v for v in eigene_vorlagen() if v["id"] == id), None):
        return v
    raise HTTPException(404, "Diese Formel gibt es nicht mehr.")


def kontext(fall):
    """Werkstoffwerte und Soll-Sicherheit der Konstruktion, soweit vorhanden."""
    w = next((w for w in alle_werkstoffe() if w["name"] == fall["werkstoff"]), None)
    werte = (kennwerte(w, fall["dicke"]) if w else None) or {}
    return {k: werte.get(k) or None for k in ("Re", "Rm", "E", "nu")} | {"soll": fall["soll"]}


def ausgerechnet(z, k):
    d = json.loads(z["daten"])
    reihen = None
    if z["vorlage"] == "blatt":
        v, reihen = blatt.vorlage(d.get("blatt", ""), k)
    else:
        v = vorlage_holen(z["vorlage"])
    e = formel.rechnen(v, d["werte"], d["auswahl"], k)
    if reihen is not None:
        ein = {x["id"]: x for x in v["eingaben"]}
        reihen = [r | ({"einheit": ein[r["id"]]["einheit"], "name": ein[r["id"]]["name"]} if r["art"] == "eingabe" else {}) for r in reihen]
        reihen = blatt.diagramme(v, reihen, d["werte"], d["auswahl"], k)
        e |= {"reihen": reihen, "blattfehler": [r for r in reihen if r["art"] == "fehler"], "blattvorlage": v, "varianten": blatt.varianten(v, d["werte"], d["auswahl"], k)}
        if e["blattfehler"] and not e["fehler"]:
            e["fehler"] = f"Zeile {e['blattfehler'][0]['zeile']}: {e['blattfehler'][0]['text']}"
    return d | {"id": z["id"], "vorlage": z["vorlage"], "modell": beispiele.modell_moeglich(z["vorlage"], e["auswahl"])} | e


def rechnungen(nr):
    k = kontext(json.loads(db("SELECT fall FROM teile WHERE id=?", nr)[0]["fall"]))
    return [ausgerechnet(z, k) for z in db("SELECT * FROM rechnungen WHERE teil=? ORDER BY id", nr)]


def rechnung_holen(nr, id):
    teil_holen(nr)
    if not (z := db("SELECT * FROM rechnungen WHERE teil=? AND id=?", nr, id)):
        raise HTTPException(404, "Die Berechnung gibt es nicht mehr.")
    d = json.loads(z[0]["daten"])
    fall = json.loads(db("SELECT fall FROM teile WHERE id=?", nr)[0]["fall"])
    k = kontext(fall)
    return z[0], d, vorlage_von(z[0]["vorlage"], d, k), k, fall


@app.post("/api/konstruktionen")
def leere_konstruktion(name: Annotated[str, Body(embed=True, min_length=1, max_length=80)]):
    ordner = neuer_ordner(None)
    db("INSERT INTO teile(id,name,fall) VALUES(?,?,?)", ordner.name, name, Fall(dicke=16).model_dump_json())
    protokoll("angelegt", "konstruktion", name, ordner.name, ordner.name)
    return {"id": ordner.name}


# ---------------------------------------------------------------- Baugruppen

class Glied(BaseModel):
    teil: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    anzahl: int = Field(1, ge=1, le=10000)


def glieder_von(nr):
    z = db("SELECT glieder FROM teile WHERE id=?", nr)
    return json.loads(z[0]["glieder"]) if z else []


def enthalten_in(nr):
    """Baugruppen, die nr direkt enthalten."""
    return [z for z in db("SELECT id, name, glieder FROM teile WHERE art='baugruppe'") if any(g["teil"] == nr for g in json.loads(z["glieder"]))]


def enthaelt(gruppe, nr, gesehen=None):
    """Steckt nr in gruppe, auch über Unterbaugruppen?"""
    gesehen = gesehen or set()
    for g in glieder_von(gruppe):
        if g["teil"] == nr or (g["teil"] not in gesehen and enthaelt(g["teil"], nr, gesehen | {g["teil"]})):
            return True
    return False


def masse_von(nr, tiefe=0):
    """Gewicht in kg: aus dem Modell, bei Baugruppen die Summe der Teile. None, wenn etwas fehlt."""
    z = db("SELECT art, fall FROM teile WHERE id=?", nr)
    if not z or tiefe > 20:
        return None
    if z[0]["art"] == "baugruppe" and glieder_von(nr):
        werte = [(masse_von(g["teil"], tiefe + 1), g["anzahl"]) for g in glieder_von(nr)]
        return None if any(m is None for m, _ in werte) else sum(m * n for m, n in werte)
    a = TEILE / nr / "anzeige.json"
    if not a.exists():
        return None
    fall = json.loads(z[0]["fall"])
    anzeige = json.loads(a.read_text())
    teile = [(x["volumen"], fall.get("koerper", {}).get(str(x["nr"]), fall["werkstoff"])) for x in anzeige.get("koerper_liste", [])] or [(anzeige["volumen"], fall["werkstoff"])]
    summe = 0.0
    for v, name in teile:
        w = next((w for w in alle_werkstoffe() if w["name"] == name), None)
        k = w or {}  # die Dichte hängt nicht von der Dicke ab, Festigkeitsstufen hier egal
        if not k.get("dichte"):
            return None
        summe += v * k["dichte"] * 1e-6
    return summe


def glieder_info(nr, tiefe=0):
    aus = []
    for g in glieder_von(nr):
        if not (z := db("SELECT name, art FROM teile WHERE id=?", g["teil"])):
            continue
        u = urteil(g["teil"], tiefe + 1)
        aus.append({"teil": g["teil"], "anzahl": g["anzahl"], "name": z[0]["name"], "art": z[0]["art"], "stand": u["stand"],
                    "massgebend": u["massgebend"] and {"name": u["massgebend"]["name"], "auslastung": u["massgebend"]["auslastung"]}, "masse_kg": masse_von(g["teil"])})
    return aus


@app.post("/api/baugruppen")
def baugruppe_neu(name: Annotated[str, Body(embed=True, min_length=1, max_length=80)], glieder: Annotated[list[Glied], Body(embed=True, max_length=500)] = []):
    ordner = neuer_ordner(None)
    db("INSERT INTO teile(id,name,fall,art,glieder) VALUES(?,?,?,?,?)", ordner.name, name, Fall(dicke=16).model_dump_json(), "baugruppe", "[]")
    protokoll("angelegt", "baugruppe", name, ordner.name, ordner.name)
    if glieder:
        glieder_sichern(ordner.name, glieder)
    return {"id": ordner.name}


@app.put("/api/teile/{nr}/glieder")
def glieder_sichern(nr: str, glieder: Annotated[list[Glied], Body(embed=True, max_length=500)]):
    z, _ = teil_holen(nr)
    if z["art"] != "baugruppe":
        raise HTTPException(409, "Nur eine Baugruppe hat Teile.")
    neu, namen = {}, {}
    for g in glieder:
        x, _ = teil_holen(g.teil)
        if g.teil == nr or enthaelt(g.teil, nr):
            raise HTTPException(422, f"„{x['name']}“ enthält diese Baugruppe schon selbst, das gäbe einen Kreis.")
        neu[g.teil] = neu.get(g.teil, 0) + g.anzahl
        namen[g.teil] = x["name"]
    liste = [{"teil": k, "anzahl": n} for k, n in neu.items()]
    alt = {g["teil"]: g["anzahl"] for g in glieder_von(nr)}
    if neu != alt:
        dazu, weg = [namen[k] for k in neu if k not in alt], [k for k in alt if k not in neu]
        teile = ([f"{', '.join(dazu)} dazu"] if dazu else []) + ([f"{len(weg)} entfernt"] if weg else []) + (["Anzahl"] if not dazu and not weg else [])
        protokoll("geaendert", "baugruppe", z["name"], nr, nr, "Teile: " + "; ".join(teile))
        db("UPDATE teile SET glieder=? WHERE id=?", json.dumps(liste), nr)
    return {"glieder": glieder_info(nr), "urteil": urteil(nr), "masse_kg": masse_von(nr)}


@app.post("/api/teile/{nr}/rechnungen")
def rechnung_neu(nr: str, vorlage: Annotated[str, Body()], daten: Annotated[Rechnung, Body()]):
    teil_holen(nr)
    vorlage_holen(vorlage)
    with sqlite3.connect(DB, timeout=10) as v:
        id = v.execute("INSERT INTO rechnungen(teil,vorlage,daten) VALUES(?,?,?)", (nr, vorlage, daten.model_dump_json())).lastrowid
    v.close()
    protokoll("angelegt", "rechnung", daten.name, nr, f"{nr}/{id}", vorlage_holen(vorlage)["name"])
    return {"id": id}


@app.put("/api/teile/{nr}/rechnungen/{id}")
def rechnung_sichern(nr: str, id: int, daten: Rechnung):
    z, d, *_ = rechnung_holen(nr, id)
    if json.loads(Rechnung(**d).model_dump_json()) != json.loads(daten.model_dump_json()):
        protokoll("geaendert", "rechnung", daten.name, nr, f"{nr}/{id}", "Rechenblatt" if z["vorlage"] == "blatt" else "Werte")
    db("UPDATE rechnungen SET daten=? WHERE id=?", daten.model_dump_json(), id)
    z, *_, k, _ = rechnung_holen(nr, id)
    return {"rechnung": ausgerechnet(z, k), "urteil": urteil(nr)}


@app.delete("/api/teile/{nr}/rechnungen/{id}")
def rechnung_loeschen(nr: str, id: int):
    _, d, *_ = rechnung_holen(nr, id)
    protokoll("geloescht", "rechnung", d["name"], nr, f"{nr}/{id}")
    db("DELETE FROM rechnungen WHERE id=?", id)
    return {}


@app.post("/api/teile/{nr}/rechnungen/{id}/loesen")
def rechnung_loesen(nr: str, id: int, s: Suche):
    _, d, v, k, _ = rechnung_holen(nr, id)
    try:
        return formel.loesen(v, d["werte"], d["auswahl"], k, s.groesse, s.ziel, s.soll)
    except formel.Formelfehler as e:
        raise HTTPException(422, str(e))


@app.get("/api/teile/{nr}/rechnungen/{id}/mindest")
def rechnung_mindest(nr: str, id: int):
    """Kleinstes Maß, mit dem alle Nachweise passen. Dickes Material hat weniger Streckgrenze, deshalb wird nachgezogen."""
    _, d, v, k, fall = rechnung_holen(nr, id)
    return mindest_nachgezogen(v, d, k, fall)


def mindest_nachgezogen(v, d, k, fall):
    grund = None
    try:
        a = formel.mindestmass(v, d["werte"], d["auswahl"], k)
        for _ in range(5):
            stark = (a or {}).get("genormt") or 0
            if not a or a["art"] != "dicke" or stark <= fall["dicke"]:
                break
            neu = kontext(fall | {"dicke": stark})
            if neu["Re"] == k["Re"]:
                break
            if not neu["Re"]:
                grund = f"Für {stark:g} mm Dicke sind bei diesem Werkstoff keine Kennwerte hinterlegt."
                break
            k, fall = neu, fall | {"dicke": stark}
            a = formel.mindestmass(v, d["werte"], d["auswahl"], k)
            grund = f"Gerechnet mit Streckgrenze {k['Re']:g} MPa, weil dickeres Material weniger aushält. Passe links die Rohteildicke an."
        return {"mindest": a, "hinweis": grund}
    except formel.Formelfehler as e:
        return {"mindest": None, "hinweis": str(e)}


@app.get("/api/teile/{nr}/rechnungen/{id}/verlauf")
def rechnung_verlauf(nr: str, id: int, ueber: str, ziel: str = "auslastung"):
    _, d, v, k, _ = rechnung_holen(nr, id)
    return formel.verlauf(v, d["werte"], d["auswahl"], k, ueber, ziel)


@app.post("/api/teile/{nr}/rechnungen/{id}/alsblatt")
def rechnung_als_blatt(nr: str, id: int, sprache: Literal["de", "en"] = "de"):
    """Vorlage samt jetzigen Werten als frei änderbares Rechenblatt anlegen."""
    z, d, v, k, _ = rechnung_holen(nr, id)
    if z["vorlage"] == "blatt":
        raise HTTPException(422, "Das ist schon ein Rechenblatt.")
    t = i18n.uebersetzer(sprache)
    text = blatt.aus_vorlage(v, formel.rechnen(v, d["werte"], d["auswahl"], k, bilder=False), t)
    daten = Rechnung(name=t(f"{d['name'][:70]} (Blatt)"), notiz=d.get("notiz", ""), blatt=text)
    with sqlite3.connect(DB, timeout=10) as verb:
        neu = verb.execute("INSERT INTO rechnungen(teil,vorlage,daten) VALUES(?,?,?)", (nr, "blatt", daten.model_dump_json())).lastrowid
    verb.close()
    protokoll("angelegt", "rechnung", daten.name, nr, f"{nr}/{neu}", f"Rechenblatt aus {d['name']}")
    return {"id": neu}


@app.post("/api/teile/{nr}/rechnungen/{id}/modell")
def rechnung_modell(nr: str, id: int):
    """Baut das gerechnete Teil als 3D-Modell mit denselben Lasten, zum Gegenprüfen in der Statik."""
    z, d, v, k, fall = rechnung_holen(nr, id)
    e = formel.rechnen(v, d["werte"], d["auswahl"], k, bilder=False)
    if not beispiele.modell_moeglich(z["vorlage"], e["auswahl"]):
        raise HTTPException(422, "Für diesen Fall gibt es kein Kontrollmodell.")
    if e["fehler"] or e["fehlt"]:
        raise HTTPException(422, e["fehler"] or "Es fehlen noch Werte: " + ", ".join(e["fehlt"].values()))
    werte = {x["id"]: x["wert"] for x in e["eingaben"]}
    for a in v.get("auswahl", []):
        werte |= {n: w[0] if isinstance(w, tuple) else w for n, w in a["optionen"][e["auswahl"][a["id"]]].items()}
    neu = (TEILE / nr / "anzeige.json").exists()
    ordner = neuer_ordner(None if neu else nr)
    (ordner / "rechnung.json").write_text(json.dumps({"vorlage": z["vorlage"], "werte": werte, "auswahl": e["auswahl"],
                                                      "fall": {"werkstoff": fall["werkstoff"], "soll": fall["soll"], "dicke": fall["dicke"]}}))
    aus = teil_anlegen(f"{d['name'][:60]} (Kontrollmodell)", ordner, ["beispiele.py", "rechnung"])
    if neu:
        db("INSERT INTO rechnungen(teil,vorlage,daten) VALUES(?,?,?)", ordner.name, z["vorlage"], z["daten"])
        protokoll("angelegt", "konstruktion", teil_holen(ordner.name)[0]["name"], ordner.name, ordner.name, f"Kontrollmodell aus {d['name']}")
    else:
        protokoll("geaendert", "konstruktion", teil_holen(nr)[0]["name"], nr, nr, f"Kontrollmodell aus {d['name']}")
    return aus


@app.put("/api/eigene/{id}")
def eigene_sichern(id: str, v: EigeneVorlage):
    if id != "neu" and not db("SELECT 1 FROM eigene WHERE id=?", id):
        raise HTTPException(404, "Diese Formel gibt es nicht mehr.")
    try:
        formel.pruefen(v.model_dump())
    except formel.Formelfehler as e:
        raise HTTPException(422, str(e))
    protokoll("angelegt" if id == "neu" else "geaendert", "formel", v.name, ziel=None if id == "neu" else id)
    id = f"e{uuid.uuid4().hex[:12]}" if id == "neu" else id
    db("INSERT OR REPLACE INTO eigene VALUES(?,?)", id, v.model_dump_json())
    return {"id": id}


@app.delete("/api/eigene/{id}")
def eigene_loeschen(id: str):
    if n := db("SELECT COUNT(*) AS n FROM rechnungen WHERE vorlage=?", id)[0]["n"]:
        raise HTTPException(409, f"Die Formel wird noch in {n} Berechnung{'en' if n > 1 else ''} verwendet.")
    if z := db("SELECT daten FROM eigene WHERE id=?", id):
        protokoll("geloescht", "formel", json.loads(z[0]["daten"])["name"], ziel=id)
    db("DELETE FROM eigene WHERE id=?", id)
    return {}


# ---------------------------------------------------------------- Gesamturteil

def ergebnis_holen(ordner, name="ergebnis"):
    if not (ordner / f"{name}.json").exists():
        return None
    e = json.loads((ordner / f"{name}.json").read_text())
    e["fall"]["eingabe"] = Fall(**e["fall"]["eingabe"]).model_dump()
    return e


def urteil(nr, tiefe=0):
    """Fasst Statik und alle Berechnungen zusammen. „passt“ nur, wenn nichts fehlt, veraltet oder unsicher ist."""
    zeile = db("SELECT fall, art, glieder FROM teile WHERE id=?", nr)[0]
    fall = Fall(**json.loads(zeile["fall"])).model_dump()
    ordner, punkte, tipps, luecken, r = TEILE / nr, [], [], [], rechnungen(nr)
    vorlagen = {x["vorlage"] for x in r}

    def punkt(name, ziel, auslastung, worauf="", offen=()):
        stand = "nicht" if auslastung is not None and auslastung > 1.0005 else "offen" if offen or auslastung is None else "passt"
        punkte.append({"name": name, "ziel": ziel, "stand": stand, "auslastung": auslastung, "worauf": worauf, "offen": list(offen)})

    if (ordner / "anzeige.json").exists():
        if json.loads((ordner / "anzeige.json").read_text()).get("grob"):
            luecken.append("Grobeinschätzung: Das Modell stammt aus einem Scan oder Foto. Maße und innere Hohlräume sind unsicher, miss die wichtigen Maße nach.")
        e = ergebnis_holen(ordner)
        w = next((w for w in alle_werkstoffe() if w["name"] == fall["werkstoff"]), None)
        if not e:
            punkt("Statik am Modell", "statik", None, offen=["Noch nicht gerechnet"])
        elif ohne_dynamik(e["fall"]["eingabe"]) != ohne_dynamik(fall) or not w or not gleiche_werte(kennwerte(w, fall["dicke"]) or {}, e["fall"]["werkstoff"]):
            punkt("Statik am Modell", "statik", None, offen=["Seit der letzten Rechnung wurde etwas geändert, bitte neu berechnen"])
        else:
            offen = []
            if any(s.get("ecke") for s in e["spitzen"]):
                offen.append("Scharfe Innenecke ist nicht bewertet, den echten Radius einzeichnen")
            if e["abweichung_spannung"] > 0.1:
                offen.append("Spannung hängt noch vom Netz ab, feiner rechnen")
            if e["grosse_verformung"]:
                offen.append("Verformung zu groß für diese Rechenart")
            punkt("Statik am Modell", "statik", e["auslastung"], e["stellen"][0]["ursache"] if e["stellen"] else "", offen)
            if fall["verformung_max"]:
                punkt("Verschiebung am Modell", "statik", e["verformung"] / fall["verformung_max"], f"{formel.zahl(e['verformung'], 3)} von {formel.zahl(fall['verformung_max'])} mm")
        dy, schwingt = ergebnis_holen(ordner, "dynamik"), any(l["verlauf"] != "ruhend" for l in fall["lasten"])
        if dy and (nur_dynamik(dy["fall"]["eingabe"]) != nur_dynamik(fall) or not w or not gleiche_werte(kennwerte(w, fall["dicke"]) or {}, dy["fall"]["werkstoff"])):
            punkt("Dynamik", "dynamik", None, offen=["Seit der letzten Rechnung wurde etwas geändert, bitte neu berechnen"])
        elif dy:
            for x in dy["resonanz"]:
                if not x["name"].endswith("doppelte Frequenz") or x["auslastung"] > 1:
                    punkt(f"Resonanz: {x['name']}", "dynamik", x["auslastung"], f"{formel.zahl(x['hz'], 3)} Hz, nächste Eigenfrequenz {formel.zahl(x['eigen'], 3)} Hz",
                          ["Mehr Schwingformen rechnen, die Frequenz liegt am Rand des geprüften Bereichs"] if x["unklar"] else ())
            if a := dy["antwort"]:
                rand = lambda k: [t for t, da in (("Scharfe Innenecke ist nicht bewertet, den echten Radius einzeichnen", any(s.get("ecke") for s in k["spitzen"])),
                                                  ("Spannung hängt noch vom Netz ab, feiner rechnen", k["abweichung_spannung"] > 0.1)) if da]
                punkt("Stoß: höchste Spannung" if a["art"] == "stoss" else "Schwingung: höchste Spannung", "dynamik", a["spitze"]["auslastung"], a["spitze"]["stellen"][0]["ursache"] if a["spitze"]["stellen"] else "", rand(a["spitze"]))
                if k := a.get("dauer"):
                    punkt("Dauerfestigkeit", "dynamik", k["auslastung"], k["stellen"][0]["ursache"] if k["stellen"] else "", rand(k))
                elif a["art"] != "stoss":
                    luecken.append("Für diesen Werkstoff sind keine Beiwerte zur Dauerfestigkeit hinterlegt, die Wechsellast ist nicht bewertet.")
        elif schwingt:
            punkt("Dynamik", "dynamik", None, offen=["Eine Last schwellt oder wechselt, die Dauerfestigkeit ist noch nicht gerechnet"])
        if not dy and not schwingt:
            tipps.append("Alle Lasten gelten als ruhend. Wirken sie oft oder schwingend, stell das unter Dynamik ein.")
        arten = {x["nr"]: x["art"] for x in json.loads((ordner / "anzeige.json").read_text())["flaechen"]}
        if any(arten.get(n) == "bohrung" for l in fall["lager"] for n in l["flaechen"]) and not vorlagen & {"schraube", "schraube_quer", "bolzen"}:
            luecken.append("Das Teil hängt an Bohrungen. Schraube oder Bolzen sind noch nicht gerechnet.")
        if any(l["art"] == "druck" for l in fall["lasten"]) and "schraube" not in vorlagen:
            luecken.append("Innendruck belastet auch die Verschraubung, Schraubenverbindung mit Längskraft rechnen.")
    for x in r:
        if x["nachweise"] or x["fehlt"] or x["fehler"]:
            schlimmster = max((n for n in x["nachweise"] if n["auslastung"] is not None), key=lambda n: n["auslastung"], default=None)
            offen = [x["fehler"]] if x["fehler"] else [f"Es fehlt: {', '.join(x['fehlt'].values())}"] if x["fehlt"] else []
            punkt(x["name"], x["id"], schlimmster["auslastung"] if schlimmster else None, schlimmster["name"] if schlimmster else "", offen)
        else:
            punkte.append({"name": x["name"], "ziel": x["id"], "stand": "info", "auslastung": None, "worauf": "Ergebnis ohne Nachweis", "offen": []})
    if zeile["art"] == "baugruppe":
        if tiefe > 20:
            return {"stand": "offen", "punkte": [], "tipps": [], "luecken": ["Baugruppen sind zu tief verschachtelt."], "massgebend": None}
        for g in glieder_info(nr, tiefe):
            m = g["massgebend"]
            punkte.append({"name": g["name"] + (f" ({g['anzahl']}×)" if g["anzahl"] > 1 else ""), "ziel": f"teil:{g['teil']}", "stand": "offen" if g["stand"] == "leer" else g["stand"],
                           "auslastung": m["auslastung"] if m else None, "worauf": (f"{m['name']}" if m else ""),
                           "offen": ["Noch nichts gerechnet"] if g["stand"] == "leer" else ["In diesem Teil ist noch etwas offen"] if g["stand"] == "offen" else []})
        if not json.loads(zeile["glieder"]):
            luecken.append("Die Baugruppe hat noch keine Teile. Füge links die Konstruktionen hinzu, aus denen sie besteht.")
        elif not r:
            tipps.append("Verbindungen zwischen den Teilen, etwa Schrauben, Bolzen oder Schweißnähte, rechnest du im Rechner direkt in der Baugruppe.")
    stoff = next((w for w in alle_werkstoffe() if w["name"] == fall["werkstoff"]), {})
    if stoff.get("richtwert") and (r if zeile["art"] == "baugruppe" else punkte):
        luecken.append(f"Die Werte von {stoff['name']} sind ungeprüfte Richtwerte. Mit Datenblatt oder Zeugnis vergleichen und den Werkstoff speichern.")
    if stoff.get("hinweis") and not stoff["fehlt"]:
        tipps.append(stoff["hinweis"])
    if any(VORLAGEN.get(x["vorlage"], {}).get("druck") for x in r) or any(l["art"] == "druck" for l in fall["lasten"]):
        tipps.append("Druckführende Teile brauchen zusätzlich den Nachweis nach dem geltenden Regelwerk.")
    tipps.append("Schweißnähte und Schrauben haben bei Wechsellast eine viel geringere Dauerfestigkeit als das volle Material. Das ist nicht enthalten.")
    staende = {p["stand"] for p in punkte} - {"info"}
    stand = "nicht" if "nicht" in staende else "offen" if "offen" in staende else "passt" if staende else "leer"
    zahlen = [p for p in punkte if p["auslastung"] is not None]
    return {"stand": stand, "punkte": punkte, "tipps": tipps, "luecken": luecken, "massgebend": max(zahlen, key=lambda p: p["auslastung"]) if zahlen else None}


# ---------------------------------------------------------------- Historie, Bericht, Ablage

KOPF_STATIK = ("sicherheit", "spannung", "auslastung", "verformung", "abweichung_spannung", "abweichung_verformung", "stellen", "spitzen", "knoten", "groesse", "auflager", "lastsumme", "masse_kg", "grosse_verformung")


def aktueller_stand(nr):
    """Alles, was man später nachlesen will. Veraltete Ergebnisse bleiben draußen."""
    z, ordner = teil_holen(nr)
    fall = Fall(**json.loads(z["fall"])).model_dump()
    w = next((w for w in alle_werkstoffe() if w["name"] == fall["werkstoff"]), {"name": fall["werkstoff"], "fehlt": []})
    werte = kennwerte(w, fall["dicke"]) or w
    aus = {"name": z["name"], "fall": fall, "werkstoff": {k: werte.get(k) for k in (*KENNWERTE, "Rd", "sproede", "quelle", "richtwert")}, "modell": None, "statik": None, "dynamik": None, "urteil": urteil(nr),
           "rechnungen": [{"id": r["id"], "vorlage": r["vorlage"], "name": r["name"], "werte": r["werte"], "auswahl": r["auswahl"], "notiz": r["notiz"], "auslastung": r["auslastung"]} | ({"blatt": r["blatt"]} if r.get("blatt") else {}) for r in rechnungen(nr)]}
    if (ordner / "anzeige.json").exists():
        k = json.loads((ordner / "anzeige.json").read_text())
        aus["modell"] = {"kasten": k["kasten"], "volumen": k["volumen"], "grob": k.get("grob", False), "herkunft": k.get("herkunft", "cad"), "finger": [round(k["volumen"], 2), len(k["flaechen"])]}
        if k.get("koerper_liste"):
            aus["modell"]["koerper"] = [{"nr": x["nr"], "name": x["name"], "werkstoff": fall["koerper"].get(str(x["nr"]), fall["werkstoff"]),
                                         "vorspannung": fall["schrauben"].get(str(x["nr"]))} for x in k["koerper_liste"]]
            aus["modell"]["fugen"] = [{"namen": [next(y["name"] for y in k["koerper_liste"] if y["nr"] == n) for n in x["koerper"]], **(fall["fugen"].get(x["paar"]) or {"art": "fest"})} for x in k.get("fugen", [])]
        e, d = ergebnis_holen(ordner), ergebnis_holen(ordner, "dynamik")
        if e and ohne_dynamik(e["fall"]["eingabe"]) == ohne_dynamik(fall) and gleiche_werte(werte, e["fall"]["werkstoff"]):
            aus["statik"] = {k: e[k] for k in KOPF_STATIK if k in e}
        if d and nur_dynamik(d["fall"]["eingabe"]) == nur_dynamik(fall) and gleiche_werte(werte, d["fall"]["werkstoff"]):
            aus["dynamik"] = {k: d[k] for k in ("hz", "resonanz", "antwort")}
    if z["art"] == "baugruppe":
        aus |= {"art": "baugruppe", "glieder": glieder_info(nr), "masse_kg": masse_von(nr)}
    aus["dfmea"] = dfmea_aus(nr, aus)
    return aus


def dfmea_eigen(nr):
    z = db("SELECT daten FROM dfmea WHERE teil=?", nr)
    return json.loads(z[0]["daten"]) if z else {}


def dfmea_aus(nr, stand):
    """DFMEA einer Konstruktion: Vorschläge aus dem aktuellen Stand, darüber die Eingaben des Anwenders."""
    zeilen, merkmale = dfmea.zeilen_statik(stand)
    fall = stand["fall"]
    k = kontext(fall)
    sproede = bool(stand["werkstoff"].get("sproede"))
    zusatz = ["Werkstoffwerte sind ungeprüfte Richtwerte"] if stand["werkstoff"].get("richtwert") else []
    for r in rechnungen(nr):
        v = r.get("blattvorlage") or vorlage_holen(r["vorlage"])
        z, m = dfmea.zeilen_rechnung(r, v, k, sproede, zusatz)
        if any(x["schluessel"].startswith(f"m:r{r['id']}:") for x in m) and (mi := mindest_nachgezogen(v, r, k, fall)["mindest"]) and mi["art"] != "auswahl":
            for x in m:  # dieselbe Grenze wie im Rechner, dort zieht die Streckgrenze bei dickem Material nach
                if x["schluessel"] == f"m:r{r['id']}:{mi['id']}":
                    x["grenze"] = f"mindestens {formel.zahl(mi['wert'])} {mi.get('einheit', '')}".strip()
        zeilen += z
        merkmale += m
    eigen = dfmea_eigen(nr)
    aus = dfmea.zusammenfuehren(zeilen, merkmale, eigen)
    for g in stand.get("glieder", []):  # Baugruppe: die DFMEA der Teile gehört dazu, bearbeitet wird sie dort
        dfmea.anhaengen(aus, g["name"], g["teil"], aktueller_stand(g["teil"])["dfmea"])
    return aus | {"eingaben": eigen}


Wert10 = Annotated[int, Field(ge=1, le=10)] | None
Feld = Annotated[str, Field(max_length=600)] | None


class DfmeaWerte(BaseModel):
    B: Wert10 = None
    A: Wert10 = None
    E: Wert10 = None
    folge: Feld = None
    ursache: Feld = None
    vermeidung: Feld = None
    entdeckung: Feld = None
    massnahme: Feld = None
    wer: Annotated[str, Field(max_length=80)] | None = None
    bis: Annotated[str, Field(pattern=r"^(\d{4}-\d{2}-\d{2})?$")] | None = None


class DfmeaEigene(DfmeaWerte):
    schluessel: Annotated[str, Field(pattern=r"^eigen:[0-9a-z]{4,32}$")]
    element: Annotated[str, Field(max_length=120)] = ""
    funktion: Annotated[str, Field(max_length=300)] = ""
    fehlerart: Annotated[str, Field(max_length=300)] = ""


class DfmeaMerkmal(BaseModel):
    schluessel: Annotated[str, Field(pattern=r"^eigen:[0-9a-z]{4,32}$")]
    merkmal: Annotated[str, Field(max_length=200)] = ""
    wert: Annotated[str, Field(max_length=80)] = ""
    grenze: Annotated[str, Field(max_length=120)] = ""
    klasse: Literal["CC", "SC", ""] = ""


class DfmeaEingabe(BaseModel):
    kopf: dict[Literal["funktion", "team", "verantwortlich"], Annotated[str, Field(max_length=300)]] = {}
    zeilen: dict[Annotated[str, Field(max_length=100)], DfmeaWerte] = Field({}, max_length=1000)
    merkmale: dict[Annotated[str, Field(max_length=100)], Literal["CC", "SC", "-"]] = Field({}, max_length=500)
    eigene: list[DfmeaEigene] = Field([], max_length=200)
    eigene_merkmale: list[DfmeaMerkmal] = Field([], max_length=100)


@app.get("/api/teile/{nr}/dfmea")
def dfmea_holen(nr: str):
    teil_holen(nr)
    return aktueller_stand(nr)["dfmea"]


@app.put("/api/teile/{nr}/dfmea")
def dfmea_sichern(nr: str, e: DfmeaEingabe):
    z, _ = teil_holen(nr)
    neu = e.model_dump(exclude_none=True)
    neu["zeilen"] = {k: v for k, v in neu["zeilen"].items() if v}
    if neu != dfmea_eigen(nr):
        protokoll("geaendert", "dfmea", z["name"], nr, nr, "DFMEA")
        db("INSERT OR REPLACE INTO dfmea(teil,daten) VALUES(?,?)", nr, json.dumps(neu))
    return aktueller_stand(nr)["dfmea"]


def festhalten(nr, art, notiz="", ordner=None, stand=None):
    d = stand or aktueller_stand(nr)
    with sqlite3.connect(DB, timeout=10) as v:
        id = v.execute("INSERT INTO historie(teil,zeit,art,notiz,ordner,daten) VALUES(?,?,?,?,?,?)", (nr, datetime.now(timezone.utc).isoformat(timespec="seconds"), art, notiz, ordner, json.dumps(d))).lastrowid
    v.close()
    return id


def eintrag_holen(id):
    if not (z := db("SELECT * FROM historie WHERE id=?", id)):
        raise HTTPException(404, "Den Eintrag gibt es nicht mehr.")
    return z[0], json.loads(z[0]["daten"])


def jpeg(text, kante=2200):
    """Bild aus dem Browser prüfen und neu schreiben. Was kein Bild ist, kommt nicht durch."""
    from PIL import Image
    try:
        b = Image.open(io.BytesIO(base64.b64decode(text.split(",", 1)[1], validate=True)))
        if b.format != "JPEG" or max(b.size) > 5000:
            raise ValueError
        b = b.convert("RGB")
        b.thumbnail((kante, kante))
        aus = io.BytesIO()
        b.save(aus, "JPEG", quality=88)
        return aus.getvalue()
    except Exception:
        raise HTTPException(422, "Ein Bild für den Bericht ist beschädigt.") from None


Foto = Annotated[str, Field(max_length=6_000_000, pattern=r"^data:image/jpeg;base64,")]


class Bericht(BaseModel):
    titel: str = Field(min_length=1, max_length=120)
    bearbeiter: str = Field("", max_length=80)
    bemerkung: str = Field("", max_length=4000)
    rechenwege: bool = True
    dfmea: bool = True
    sprache: Literal["de", "en"] = "de"
    bilder: dict[Literal["modell", "statik", "statik_hinten", "form", "spitze", "dauer"], Foto] = {}


def fuer_bericht(nr):
    """Berechnungen mit Rechenweg und lesbaren Namen."""
    aus = []
    for r in rechnungen(nr):
        v = vorlage_von(r["vorlage"], r, kontext(json.loads(db("SELECT fall FROM teile WHERE id=?", nr)[0]["fall"])))
        ein = {e["id"]: e for e in v["eingaben"]}
        aus.append(r | {"text": v["text"], "art": v["name"] if v["name"] != r["name"] else "", "quelle": v["quelle"], "wahl": [(a["name"], r["auswahl"][a["id"]]) for a in v.get("auswahl", [])],
                        "eingaben": [x | {"name": ein[x["id"]]["name"], "einheit": ein[x["id"]]["einheit"]} for x in r["eingaben"]]})
    return aus


@app.post("/api/teile/{nr}/bericht")
def bericht_erstellen(nr: str, b: Bericht):
    _, ordner = teil_holen(nr)
    d, fotos = aktueller_stand(nr), {k: jpeg(v) for k, v in b.bilder.items()}
    try:
        ziel = ablage.neuer_ordner(d["name"], "Bericht")
    except OSError:
        raise HTTPException(507, f"In den Ablageordner lässt sich nicht schreiben: {ablage.ANZEIGE}")
    try:
        pdf = ziel / f"Bericht {ablage.dateiname(b.titel)}.pdf"
        bericht.erstellen(pdf, d | {"ausgerechnet": fuer_bericht(nr)}, fotos, b.model_dump())
        (ziel / "Daten.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
        vorlage = next(iter([*ordner.glob("original.*"), *ordner.glob("kontur.step")]), None)
        if vorlage:
            shutil.copyfile(vorlage, ziel / f"Modell{vorlage.suffix}")
    except Exception:
        shutil.rmtree(ziel, ignore_errors=True)
        raise
    id = festhalten(nr, "bericht", b.bemerkung[:300], str(pdf.relative_to(ablage.ORDNER)), d)
    protokoll("angelegt", "bericht", pdf.name, nr, f"h{id}", f"{ablage.ANZEIGE}/{pdf.relative_to(ablage.ORDNER)}")
    if foto := fotos.get("statik") or fotos.get("modell"):
        bild_ablegen(id, foto)
    return {"id": id, "ort": f"{ablage.ANZEIGE}/{pdf.relative_to(ablage.ORDNER)}"}


def bild_ablegen(id, daten):
    (DATEN / "historie").mkdir(exist_ok=True)
    (DATEN / "historie" / f"{id}.jpg").write_bytes(daten)


@app.get("/api/historie")
def historie():
    """Neueste zuerst, mit den Änderungen zum jeweils vorigen Stand derselben Konstruktion."""
    da, vor, aus = {z["id"]: z["name"] for z in db("SELECT id,name FROM teile")}, {}, []
    for z in db("SELECT * FROM historie ORDER BY id"):
        d = json.loads(z["daten"])
        s, dy = d["statik"], (d["dynamik"] or {}).get("antwort") or {}
        aus.append({"id": z["id"], "teil": z["teil"], "name": d["name"], "zeit": z["zeit"], "art": z["art"], "titel": ablage.ARTEN[z["art"]], "notiz": z["notiz"], "vorhanden": z["teil"] in da, "stand": d["urteil"]["stand"], "luecken": bool(d["urteil"]["luecken"]),
                    "werkstoff": d["fall"]["werkstoff"], "sicherheit": s and s["sicherheit"], "verformung": s and s["verformung"], "dauer": (dy.get("dauer") or {}).get("sicherheit"), "rechnungen": len(d["rechnungen"]),
                    "aenderungen": ablage.unterschiede(d, vor.get(z["teil"])), "bericht": bool(z["ordner"]) and (ablage.ORDNER / z["ordner"]).is_file(), "bild": (DATEN / "historie" / f"{z['id']}.jpg").exists()})
        vor[z["teil"]] = d
    return {"eintraege": aus[::-1], "ort": ablage.ANZEIGE}


@app.get("/api/historie/{id}")
def eintrag(id: int):
    z, d = eintrag_holen(id)
    return d | {"id": id, "zeit": z["zeit"], "titel": ablage.ARTEN[z["art"]], "notiz": z["notiz"], "lasten": [{"was": ablage.last_text(l), "richtung": ablage.richtung_text(l), "wo": ablage.ort_text(l), "verlauf": l["verlauf"]} for l in d["fall"]["lasten"]]}


@app.post("/api/teile/{nr}/historie")
def stand_sichern(nr: str, notiz: Annotated[str, Body(embed=True, max_length=1000)] = ""):
    id = festhalten(nr, "stand", notiz)
    protokoll("angelegt", "stand", teil_holen(nr)[0]["name"], nr, f"h{id}", notiz[:120])
    return {"id": id}


@app.put("/api/historie/{id}")
def notiz_aendern(id: int, notiz: Annotated[str, Body(embed=True, max_length=1000)]):
    z, d = eintrag_holen(id)
    if z["notiz"] != notiz:
        protokoll("geaendert", "bericht" if z["art"] == "bericht" else "stand", d["name"], z["teil"], f"h{id}", "Notiz")
    db("UPDATE historie SET notiz=? WHERE id=?", notiz, id)
    return {}


@app.post("/api/historie/{id}/bild")
def eintrag_bild(id: int, bild: Annotated[Foto, Body(embed=True)]):
    eintrag_holen(id)
    bild_ablegen(id, jpeg(bild, 700))
    return {}


@app.get("/api/historie/{id}/bild.jpg")
def eintrag_bild_holen(id: int):
    if not (pfad := DATEN / "historie" / f"{id}.jpg").exists():
        raise HTTPException(404, "Zu diesem Eintrag gibt es kein Bild.")
    return FileResponse(pfad, media_type="image/jpeg")


@app.get("/api/historie/{id}/bericht.pdf")
def eintrag_bericht(id: int):
    z, _ = eintrag_holen(id)
    if not z["ordner"] or not (pfad := ablage.ORDNER / z["ordner"]).is_file():
        raise HTTPException(404, "Der Bericht liegt nicht mehr im Ablageordner.")
    return FileResponse(pfad, media_type="application/pdf", filename=pfad.name, content_disposition_type="inline")


@app.post("/api/historie/{id}/wiederherstellen")
def wiederherstellen(id: int):
    """Lager, Lasten, Einstellungen und Berechnungen zurückholen. Der jetzige Stand wird vorher gesichert."""
    z, d = eintrag_holen(id)
    nr = z["teil"]
    teil_holen(nr)
    if (l := Lauf.aktiv.get(nr)) and not l.fertig.is_set():
        raise HTTPException(409, "Warte, bis die Rechnung fertig ist.")
    jetzt = aktueller_stand(nr)
    if (jetzt["modell"] or {}).get("finger") != (d["modell"] or {}).get("finger"):
        raise HTTPException(409, "Das Modell wurde seitdem geändert. Lager und Lasten von damals passen nicht mehr zu seinen Flächen.")
    festhalten(nr, "vorher", stand=jetzt)
    db("UPDATE teile SET fall=? WHERE id=?", Fall(**d["fall"]).model_dump_json(), nr)
    db("DELETE FROM rechnungen WHERE teil=?", nr)
    neu = {}
    for r in d["rechnungen"]:
        with sqlite3.connect(DB, timeout=10) as v:
            neu[f"r{r.get('id')}"] = f"r{v.execute('INSERT INTO rechnungen(teil,vorlage,daten) VALUES(?,?,?)', (nr, r['vorlage'], json.dumps({k: r[k] for k in ('name', 'werte', 'auswahl', 'notiz', 'blatt') if k in r}))).lastrowid}"
        v.close()
    if "glieder" in d:  # Baugruppe: Teile, die es noch gibt und die keinen Kreis bilden
        db("UPDATE teile SET glieder=? WHERE id=?", json.dumps([g for g in ({"teil": x["teil"], "anzahl": x["anzahl"]} for x in d["glieder"])
                                                                 if db("SELECT 1 FROM teile WHERE id=?", g["teil"]) and g["teil"] != nr and not enthaelt(g["teil"], nr)]), nr)
    if "dfmea" in d:  # Stände von vor der DFMEA lassen sie unverändert
        def umbenennen(s):  # Schlüssel einer Berechnung beginnen mit r<alte Nummer>:
            vorn, _, rest = s.partition(":")
            return f"{neu[vorn]}:{rest}" if vorn in neu else s
        e = d["dfmea"].get("eingaben", {})
        e = e | {"zeilen": {umbenennen(k): x for k, x in e.get("zeilen", {}).items()},
                 "merkmale": {("m:" + umbenennen(k[2:]) if k.startswith("m:") else k): x for k, x in e.get("merkmale", {}).items()}}
        db("INSERT OR REPLACE INTO dfmea(teil,daten) VALUES(?,?)", nr, json.dumps(e))
    protokoll("wiederhergestellt", "konstruktion", teil_holen(nr)[0]["name"], nr, nr, f"Stand vom {datetime.fromisoformat(z['zeit']).astimezone():%d.%m.%Y %H:%M}")
    return {"teil": nr}


@app.delete("/api/historie/{id}")
def eintrag_loeschen(id: int):
    """Löscht nur den Eintrag. Dateien im Ablageordner gehören dem Anwender und bleiben liegen."""
    z, d = eintrag_holen(id)
    protokoll("geloescht", "bericht" if z["art"] == "bericht" else "stand", d["name"], z["teil"], f"h{id}", "nur der Eintrag, die PDF bleibt im Ablageordner" if z["art"] == "bericht" else "")
    db("DELETE FROM historie WHERE id=?", id)
    (DATEN / "historie" / f"{id}.jpg").unlink(missing_ok=True)
    return {}


# ---------------------------------------------------------------- Administration

@app.get("/api/protokoll")
def protokoll_liste():
    """Änderungsprotokoll, neueste zuerst, und was gespeichert ist."""
    namen = {z["id"]: z["name"] for z in db("SELECT id,name FROM teile")}
    zahl = lambda sql: db(sql)[0][0]
    return {"eintraege": [dict(z) | {"teilname": namen.get(z["teil"]), "vorhanden": z["teil"] in namen} for z in db("SELECT * FROM protokoll ORDER BY zeit DESC, id DESC LIMIT 5000")],
            "zahlen": {"konstruktionen": len(namen), "rechnungen": zahl("SELECT COUNT(*) FROM rechnungen"), "historie": zahl("SELECT COUNT(*) FROM historie"),
                       "werkstoffe": zahl("SELECT COUNT(*) FROM werkstoffe"), "formeln": zahl("SELECT COUNT(*) FROM eigene"), "protokoll": zahl("SELECT COUNT(*) FROM protokoll"),
                       "speicher": sum(f.stat().st_size for f in DATEN.rglob("*") if f.is_file())},
            "ort": ablage.ANZEIGE}


# ---------------------------------------------------------------- Über

VERSION, STAND = "1.0", "Dezember 2026"
ZWECK = {"fastapi": "Webserver", "starlette": "Webserver", "uvicorn": "Webserver", "pydantic": "Prüfung der Eingaben", "pydantic-core": "Prüfung der Eingaben", "numpy": "Rechnen mit Zahlenfeldern",
         "scipy": "Rechnen, Suche nach Nachbarn", "gmsh": "Geometrie und Netz (enthält Open CASCADE, LGPL-2.1)", "trimesh": "Scans lesen", "pymeshfix": "Scans schließen", "pymeshlab": "Scans glätten und neu vernetzen",
         "ezdxf": "DXF lesen", "pypdfium2": "PDF lesen", "pillow": "Bilder", "pillow-heif": "iPhone-Fotos (HEIC)", "reportlab": "PDF-Bericht", "lxml": "3MF lesen", "networkx": "Scans lesen",
         "python-multipart": "Dateien hochladen", "pytest": "nur Tests", "httpx": "nur Tests", "fonttools": "Schriften in DXF", "pyparsing": "DXF lesen"}


def lizenz_von(m):
    """Kurzname der Lizenz aus den Paketangaben."""
    if x := m.get("License-Expression"):
        return x
    klassen = [c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License ::") and "OSI Approved" != c.split(" :: ")[-1]]
    if klassen:
        return ", ".join(dict.fromkeys(k.replace(" License", "").replace("GNU General Public", "GPL").replace("GNU Lesser General Public", "LGPL") for k in klassen))
    x = (m.get("License") or "").strip()
    return x if x and len(x) < 40 and "\n" not in x else "siehe Paket"


def pakete():
    from importlib.metadata import distributions
    aus = []
    for d in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
        m, n = d.metadata, d.metadata["Name"]
        if n.lower() in ("pip", "setuptools", "wheel"):
            continue
        link = next((u.split(", ", 1)[1] for u in m.get_all("Project-URL") or [] if u.lower().startswith(("homepage", "source", "repository"))), m.get("Home-page"))
        aus.append({"gruppe": "Python-Pakete", "name": n, "version": d.version, "lizenz": {"pypdfium2": "Apache-2.0 oder BSD-3-Clause, PDFium BSD-3-Clause"}.get(n.lower()) or lizenz_von(m), "zweck": ZWECK.get(re.sub(r"[-_.]+", "-", n.lower()), "wird von anderen Paketen gebraucht"), "link": link})
    ccx = Path(os.environ.get("CCX_VERSION", "/opt/ccx-version"))
    fest = [("Python", sys.version.split()[0], "PSF-2.0", "Laufzeit", "https://www.python.org"),
            ("CalculiX ccx", ccx.read_text().strip() if ccx.exists() else "?", "GPL-2.0-or-later", "Löser der Finite-Elemente-Rechnung", "http://www.calculix.de"),
            ("SPOOLES", "2.2", "Public Domain", "Gleichungslöser in CalculiX", None), ("ARPACK", "3", "BSD-3-Clause", "Eigenwerte in CalculiX", None),
            ("three.js", "0.187.0", "MIT", "3D-Ansicht im Browser", "https://threejs.org"), ("DejaVu Fonts", "2.37", "Bitstream Vera License, Public Domain", "Schrift im PDF-Bericht", "https://dejavu-fonts.github.io"),
            ("Debian", "12", "verschiedene freie Lizenzen", "Grundsystem im Container", "https://www.debian.org")]
    return [{"gruppe": "Programme", "name": a, "version": b, "lizenz": c, "zweck": z, "link": l} for a, b, c, z, l in fest] + aus


APPIMAGE = bool(os.environ.get("KUPKON_APPIMAGE"))  # gestartet aus der AppImage: kein Container, der Anwender beendet selbst


@app.post("/api/beenden")
def beenden():
    """Nur in der AppImage: Server beenden. Nicht, solange etwas rechnet."""
    if not APPIMAGE:
        raise HTTPException(404, "Nur in der AppImage-Version.")
    if any(not l.fertig.is_set() for l in Lauf.aktiv.values()):
        raise HTTPException(409, "Es läuft noch eine Rechnung oder ein Einlesen. Warte, bis sie fertig ist, oder brich sie ab.")
    threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
    return {}


@app.get("/api/ueber")
def ueber():
    return {"version": VERSION, "stand": STAND, "ablage": ablage.ANZEIGE, "pakete": pakete()}


def ansichten_nachholen():
    """Baugruppen, die vor der Gesamtansicht eingelesen wurden, bekommen sie im Hintergrund nachgebaut (über die normale Warteschlange)."""
    for z in db("SELECT id FROM teile WHERE art='baugruppe'"):
        o = TEILE / z["id"]
        if (o / "zerlegt.json").exists() and (o / "original.step").exists() and not (o / "ansicht.json").exists():
            Lauf(z["id"], ["kern.py", "ansicht", str(o)], ZEIT_CAD)


ansichten_nachholen()

app.mount("/", StaticFiles(directory=HIER / "static", html=True))
