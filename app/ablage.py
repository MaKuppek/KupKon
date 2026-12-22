"""Historie und Ablageordner: Stände festhalten, vergleichen, als Dateien ablegen."""
import os
import re
from datetime import datetime
from pathlib import Path

ORDNER = Path(os.environ.get("ABLAGE", "/ablage"))
ANZEIGE = os.environ.get("ABLAGE_ANZEIGE") or str(ORDNER)  # Pfad, wie ihn der Anwender auf seinem Rechner sieht
ARTEN = {"statik": "Statik gerechnet", "dynamik": "Dynamik gerechnet", "stand": "Stand gesichert", "bericht": "Bericht erstellt", "vorher": "Vor dem Wiederherstellen gesichert"}


def dateiname(text, laenge=60):
    """Auf jedem System gültiger Datei- oder Ordnername, nie ein Pfad."""
    t = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", text)
    t = re.sub(r"\s+", " ", t).strip(" .")[:laenge].strip(" .")
    return t if t and not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", t) else "Ohne Namen"


def neuer_ordner(name, art, zeit=None):
    zeit = zeit or datetime.now()
    grund = ORDNER / dateiname(name) / f"{zeit:%Y-%m-%d %H.%M} {art}"
    ziel, n = grund, 1
    while ziel.exists():
        n += 1
        ziel = grund.with_name(f"{grund.name} ({n})")
    ziel.mkdir(parents=True)
    return ziel


def z(x, stellen=3):
    from formel import zahl
    return "–" if x is None else zahl(x, stellen)


def last_text(l):
    wert = {"kraft": f"{z(l['kraft_N'], 5)} N", "druck": f"{z(l['druck_bar'], 4)} bar", "moment": f"{z(l['moment_Nm'], 4)} Nm", "traegheit": f"{z(l['beschl_g'])} g", "gewicht": ""}[l["art"]]
    name = {"kraft": "Kraft", "druck": "Druck", "moment": "Moment", "gewicht": "Eigengewicht", "traegheit": "Beschleunigung"}[l["art"]]
    return f"{name} {wert}".strip()


def richtung_text(l):
    if l["art"] == "druck":
        return "senkrecht auf die Flächen"
    r = l["achse"] if l["art"] == "moment" else l["richtung"]
    if r == "senkrecht":
        return "senkrecht auf die Fläche"
    for i, a in enumerate("XYZ"):
        if all((abs(x) > 1e-9) == (j == i) for j, x in enumerate(r)):
            return ("um " if l["art"] == "moment" else "") + ("+" if r[i] > 0 else "−") + a
    return " / ".join(z(x) for x in r)


def ort_text(l):
    if l["art"] in ("gewicht", "traegheit"):
        return "ganzes Teil"
    if l.get("wo") == "punkt":
        return f"bei {' / '.join(z(x, 4) for x in l['ort'])} mm, Ø {z(l['fleck'])} mm"
    n = len(l["flaechen"])
    return f"{n} {'Fläche' if n == 1 else 'Flächen'}" + (f", Hebelarm ab {' / '.join(z(x, 4) for x in l['ort'])} mm" if l.get("wo") == "abseits" else "")


def unterschiede(neu, alt):
    """Was sich gegenüber dem vorigen Stand geändert hat, in Worten."""
    if not alt:
        return []
    aus, a, b = [], alt["fall"], neu["fall"]
    for k, name, einheit in (("werkstoff", "Werkstoff", ""), ("dicke", "Rohteildicke", " mm"), ("soll", "Soll-Sicherheit", "")):
        if a[k] != b[k]:
            aus.append(f"{name}: {a[k] if k == 'werkstoff' else z(a[k], 4)} → {b[k] if k == 'werkstoff' else z(b[k], 4)}{einheit}")
    if (alt.get("modell") or {}).get("finger") != (neu.get("modell") or {}).get("finger"):
        aus.append("Modell geändert")
    if a["lager"] != b["lager"]:
        aus.append("Lager geändert" if len(a["lager"]) == len(b["lager"]) else f"Lager: {len(a['lager'])} → {len(b['lager'])}")
    for i in range(max(len(a["lasten"]), len(b["lasten"]))):
        x, y = (l[i] if i < len(l) else None for l in (a["lasten"], b["lasten"]))
        if x == y:
            continue
        if not x or not y:
            aus.append(f"Last {i + 1} {'dazu' if y else 'entfernt'}: {last_text(y or x)}")
        elif last_text(x) != last_text(y):
            aus.append(f"Last {i + 1}: {last_text(x)} → {last_text(y)}")
        elif x["verlauf"] != y["verlauf"]:
            aus.append(f"Last {i + 1}: {x['verlauf']} → {y['verlauf']}")
        else:
            aus.append(f"Last {i + 1} ({last_text(y)}): Ort oder Richtung geändert")
    d = {"drehzahl": "Drehzahl", "zaehne": "Schneiden", "art": "Erregung", "stoss_ms": "Stoßdauer", "daempfung": "Dämpfung", "rz": "Rauheit", "betrieb": "Auswertung"}
    for k, name in d.items():
        if (p := a.get("dynamik", {}).get(k)) != (q := b.get("dynamik", {}).get(k)):
            aus.append(f"{name}: {p if isinstance(p, str) else z(p)} → {q if isinstance(q, str) else z(q)}")
    ra, rb = ({x["name"]: x for x in s["rechnungen"]} for s in (alt, neu))
    aus += [f"Berechnung dazu: {n}" for n in rb if n not in ra] + [f"Berechnung entfernt: {n}" for n in ra if n not in rb]
    aus += [f"Berechnung geändert: {n}" for n in rb if n in ra and (ra[n]["werte"], ra[n]["auswahl"], ra[n].get("blatt")) != (rb[n]["werte"], rb[n]["auswahl"], rb[n].get("blatt"))]
    sa, sb = ((s.get("statik") or {}).get("sicherheit") for s in (alt, neu))
    if sa and sb and z(sa) != z(sb):
        aus.append(f"Sicherheit: {z(sa)} → {z(sb)}")
    return aus
