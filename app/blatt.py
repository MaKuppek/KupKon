"""Rechenblatt: frei getippte Zeilen wie auf Papier, gerechnet mit Einheiten.

    # Überschrift oder Text
    F = 2500 N                     Eingabe (nur Zahl und Einheit)
    A = b*t                        Formel, Einheit des Ergebnisses ergibt sich
    sigma = F/A -> MPa             Formel mit gewünschter Einheit
    sigma <= Re/S   # Spannung     Nachweis, Text hinter # ist sein Name

Re, Rm, E, nu und S kommen aus Werkstoff und Soll-Sicherheit der Konstruktion, solange das Blatt sie nicht selbst festlegt.
Aus dem Blatt wird eine Vorlage wie in vorlagen.py, damit Rechenweg, Suche, Bericht und Gesamturteil dieselbe geprüfte Rechnung nutzen.
"""
import math
import re

import formel as F

KONTEXT = {"Re": ("Streckgrenze", "MPa", "Re"), "Rm": ("Zugfestigkeit", "MPa", "Rm"), "E": ("E-Modul", "MPa", "E"), "nu": ("Querkontraktion", "", "nu"),
           "S": ("Soll-Sicherheit", "", "soll")}
# Einheit, in der ein Ergebnis gezeigt wird, wenn das Blatt keine verlangt
BEVORZUGT = ["", "mm", "mm²", "mm³", "mm⁴", "N", "N/mm", "MPa", "Nm", "kg", "s", "1/s", "m/s", "m/s²", "W", "K", "1/K", "kg/dm³", "kg/m", "N/mm³"]
NAME = re.compile(r"[A-Za-zÄÖÜäöüßΑ-Ωα-ω][A-Za-zÄÖÜäöüßΑ-Ωα-ω0-9]{0,15}(?:_[A-Za-zÄÖÜäöüßΑ-Ωα-ω0-9]{1,15}){0,2}")
ZAHL = r"(?<![\w.,])(\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)"
EINH = r"([A-Za-zµ°%Α-Ωα-ω][A-Za-zµ°%Α-Ωα-ω0-9²³⁴⁻/·^]*|[°%])"
GESPERRT = {"lambda", "if", "else", "and", "or", "not", "in", "is", "for", "None", "True", "False", *F.ERLAUBT}
MAX_ZEILEN = 200


class Fehler(F.Formelfehler):
    pass


def _einheitname(e):
    """Name, unter dem eine Einheit in der Formel steht: N/mm² -> u__N_je_mm2 (zwei Unterstriche kann kein Anwender tippen). Die Anzeige zeigt wieder „N/mm²“."""
    n = "u__" + e.translate(str.maketrans({"/": "_je_", "·": "_", "²": "2", "³": "3", "⁴": "4", "⁻": "m", "^": "", "-": "m", "µ": "u", "°": "grad", "%": "prozent", "*": "_"}))
    if n not in F.NAMEN:
        if len(F.NAMEN) > 400:
            raise Fehler("Zu viele verschiedene Einheiten.")
        F.NAMEN[n] = F.einheit(e)
        F._EINH[n] = e
    return n


def _einheit_vorne(text):
    """Längster Anfang von text, der eine Einheit ist: „mm²*b“ -> „mm²“."""
    for i in range(len(text), 0, -1):
        teil = text[:i]
        if teil[-1] in "/·^":
            continue
        try:
            F.einheit(teil)
            return teil
        except F.Formelfehler:
            continue
    return None


def ausdruck(text, eigene):
    """Zahlen mit Einheit („2500 N“, „45°“) in Formelschreibweise; „2 b“ wird zu „2*b“. eigene: schon festgelegte Namen."""
    aus, pos = [], 0
    for m in re.finditer(ZAHL + r"\s*" + EINH, text):
        zahl, wort = m[1], m[2]
        if re.fullmatch(r"[eE][-+]?\d*", wort):
            continue
        e = None if wort in eigene else _einheit_vorne(wort)
        aus.append(text[pos:m.start()])
        if e:
            aus.append(f"({zahl}*{_einheitname(e)})")
            pos = m.start(2) + len(e)
        else:
            aus.append(f"{zahl}*")
            pos = m.start(2)
    return "".join(aus) + text[pos:]


def _einheit_von(dim):
    for e in BEVORZUGT:
        if F._gleich(F.einheit(e)[1], dim):
            return e
    oben = [f"{n}^{x:g}" if x != 1 else n for n, x in zip(("m", "kg", "s", "K"), dim) if x > 1e-9]
    unten = [f"/{n}^{-x:g}" if x != -1 else f"/{n}" for n, x in zip(("m", "kg", "s", "K"), dim) if x < -1e-9]
    if any(abs(x - round(x)) > 1e-9 for x in dim):
        raise Fehler("Das Ergebnis hat eine gebrochene Einheit. Gib die gewünschte Einheit mit -> an.")
    return "·".join(oben or ["1"]) + "".join(unten)


def _zerlegen(zeile):
    """(art, links, rechts, einheit, kommentar)"""
    kommentar = ""
    if "#" in zeile:
        zeile, kommentar = zeile.split("#", 1)
        kommentar = kommentar.strip()
    zeile = zeile.strip()
    if not zeile:
        return ("text", "", "", "", kommentar)
    if m := re.fullmatch(r"(?:diagramm|plot)\s*\((.*)\)", zeile, re.I):
        return ("diagramm", m[1], "", "", kommentar)
    for zeichen, art in (("<=", "max"), ("≤", "max"), (">=", "min"), ("≥", "min")):
        if zeichen in zeile:
            l, r = zeile.split(zeichen, 1)
            return ("nachweis_" + art, l.strip(), r.strip(), "", kommentar)
    if zeile.startswith("=") or zeile.endswith("=") and zeile.count("=") == 1:  # nur auswerten: „= F/A -> MPa“ oder „F/A =“
        r, einh = zeile.strip("=").strip(), ""
        for pfeil in ("->", "→"):
            if pfeil in r:
                r, einh = (x.strip() for x in r.split(pfeil, 1))
        if not r:
            raise Fehler("Hinter = fehlt, was ausgewertet werden soll.")
        return ("wert", "", r, einh, kommentar)
    if "=" not in zeile:
        raise Fehler("Erwartet ist „Name = Wert“, ein Nachweis mit <= oder >=, oder Text hinter #.")
    l, r = zeile.split("=", 1)
    einh = ""
    for pfeil in ("->", "→"):
        if pfeil in r:
            r, einh = r.split(pfeil, 1)
            einh = einh.strip()
    if m := re.fullmatch(r"(.*?)\s*\[([^\]]+)\]\s*", r):
        r, einh = m[1], m[2].strip()
    return ("def", l.strip(), r.strip(), einh, kommentar)


def vorlage(text, kontext=None):
    """Baut aus dem Blatt eine Vorlage und die Reihenfolge der Zeilen für die Anzeige."""
    kontext = kontext or {}
    zeilen = text.split("\n")
    zuviel = len(zeilen) > MAX_ZEILEN
    zeilen = zeilen[:MAX_ZEILEN]
    v = {"id": "blatt", "name": "Rechenblatt", "text": "", "quelle": "", "eingaben": [], "schritte": [], "nachweise": []}
    env, reihen, nr = {}, [], 0
    for i, roh in enumerate(zeilen):
        if not roh.strip():
            reihen.append({"art": "leer"})
            continue
        try:
            art, l, r, einh, kommentar = _zerlegen(roh)
            if art == "text":
                reihen.append({"art": "text", "text": kommentar, "zeile": i + 1})
                continue
            if art == "wert":
                formel = ausdruck(r, env)
                _kontext_dazu(formel, env, v, kontext, reihen, i + 1)
                w, d = F._wert(F.baum(formel), env)
                if not math.isfinite(w):
                    raise Fehler(f"„{r}“ hat mit diesen Werten kein Ergebnis.")
                ziel = einh or _einheit_von(d)
                if einh:
                    F.einheit(einh)
                if not F._gleich(F.einheit(ziel)[1], d):
                    raise Fehler(f"„{r}“ ergibt {F.dimension_text(d)}, verlangt ist {ziel}.")
                id = f"W__{i + 1}"
                v["schritte"].append({"id": id, "name": kommentar, "einheit": ziel, "formel": formel, "blatt": r, "versteckt": True, "ohne_name": True})
                env[id] = (w, d)
                reihen.append({"art": "schritt", "id": id, "zeile": i + 1})
                continue
            if art == "diagramm":
                reihen.append(_diagramm(l, v, env, kommentar) | {"zeile": i + 1})
                continue
            if art == "def":
                if not NAME.fullmatch(l) or l in GESPERRT or l in F.NAMEN:
                    raise Fehler(f"„{l}“ geht nicht als Name. Nimm Buchstaben und Ziffern, zum Beispiel sigma_zul.")
                if l in env:
                    raise Fehler(f"„{l}“ ist schon festgelegt. Nimm einen anderen Namen.")
                if einh:
                    F.einheit(einh)
                if ";" in r and "(" not in r:  # Varianten: b = 20; 30; 40 mm
                    if any(x.get("varianten") for x in v["eingaben"]):
                        raise Fehler("Nur eine Größe darf mehrere Werte haben.")
                    werte, e = _liste(r, einh)
                    v["eingaben"].append({"id": l, "name": kommentar or l, "einheit": e, "wert": werte[0], "varianten": werte})
                    env[l] = (werte[0] * F.einheit(e)[0], F.einheit(e)[1])
                    reihen.append({"art": "eingabe", "id": l, "zeile": i + 1, "varianten": werte})
                    continue
                if m := re.fullmatch(r"(-?)\s*(\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*(.*)", r):
                    e = m[3].strip()
                    if not e or (_einheit_vorne(e) == e and e not in env):
                        wert = float(m[2].replace(",", ".")) * (-1 if m[1] else 1)
                        e = e or einh
                        if einh and not F._gleich(F.einheit(einh)[1], F.einheit(e)[1]):
                            raise Fehler(f"{wert:g} {e} lässt sich nicht in {einh} angeben.")
                        if einh and einh != e:
                            wert, e = wert * F.einheit(e)[0] / F.einheit(einh)[0], einh
                        v["eingaben"].append({"id": l, "name": kommentar or l, "einheit": e, "wert": wert})
                        env[l] = (wert * F.einheit(e)[0], F.einheit(e)[1])
                        reihen.append({"art": "eingabe", "id": l, "zeile": i + 1})
                        continue
                formel = ausdruck(r, env)
                _kontext_dazu(formel, env, v, kontext, reihen, i + 1)
                w, d = F._wert(F.baum(formel), env)
                if not math.isfinite(w):
                    raise Fehler(f"„{r}“ hat mit diesen Werten kein Ergebnis.")
                ziel = einh or _einheit_von(d)
                if not F._gleich(F.einheit(ziel)[1], d):
                    raise Fehler(f"„{r}“ ergibt {F.dimension_text(d)}, verlangt ist {ziel}.")
                v["schritte"].append({"id": l, "name": kommentar or l, "einheit": ziel, "formel": formel, "blatt": r})
                env[l] = (w, d)
                reihen.append({"art": "schritt", "id": l, "zeile": i + 1})
                continue
            # Nachweis: beide Seiten werden zu Größen, wenn sie nicht schon Namen sind
            nr += 1
            seiten = []
            for seite, wort in ((l, "ist"), (r, "grenze")):
                formel = ausdruck(seite, env)
                _kontext_dazu(formel, env, v, kontext, reihen, i + 1)
                if formel in env:
                    seiten.append(formel)
                    continue
                w, d = F._wert(F.baum(formel), env)
                id = f"{'Grenze' if wort == 'grenze' else 'Ist'}_{nr}"
                while id in env:
                    id += "x"
                v["schritte"].append({"id": id, "name": "Grenze" if wort == "grenze" else "Vorhanden", "einheit": _einheit_von(d), "formel": formel, "blatt": seite, "versteckt": True})
                env[id] = (w, d)
                seiten.append(id)
            if not F._gleich(env[seiten[0]][1], env[seiten[1]][1]):
                raise Fehler("Beide Seiten des Nachweises brauchen dieselbe Einheit.")
            v["nachweise"].append({"name": kommentar or f"{l} {'≤' if art == 'nachweis_max' else '≥'} {r}", "ist": seiten[0], "grenze": seiten[1], "min": art == "nachweis_min"})
            reihen.append({"art": "nachweis", "nr": len(v["nachweise"]) - 1, "zeile": i + 1})
        except (F.Formelfehler, ZeroDivisionError, ValueError, OverflowError) as e:
            text_fehler = str(e) if isinstance(e, F.Formelfehler) else "Mit diesen Werten gibt es kein Ergebnis."
            reihen.append({"art": "fehler", "zeile": i + 1, "text": text_fehler, "quelle": roh.strip()})
    if zuviel:
        reihen.append({"art": "fehler", "zeile": MAX_ZEILEN + 1, "text": f"Ein Rechenblatt hat höchstens {MAX_ZEILEN} Zeilen. Der Rest wird nicht gerechnet.", "quelle": ""})
    return v, reihen


def _diagramm(text, v, env, kommentar):
    """diagramm(y; x; von; bis): y über der Eingabe x. Die Punkte rechnet diagramme() nachher aus."""
    teile = [x.strip() for x in text.split(";")]
    if len(teile) != 4:
        raise Fehler("Diagramm so schreiben: diagramm(sigma; b; 20 mm; 60 mm)")
    y, x, von, bis = teile
    e = next((e for e in v["eingaben"] if e["id"] == x and not e.get("aus")), None)
    if not e:
        raise Fehler(f"„{x}“ ist keine Eingabe dieses Blatts. Nimm eine Größe, die mit Zahl und Einheit festgelegt ist.")
    if y not in env:
        raise Fehler(f"„{y}“ ist noch nicht festgelegt.")
    grenzen = []
    for t in (von, bis):
        m = re.fullmatch(r"(-?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*(.*)", t)
        einh = (m[2].strip() if m else "") or e["einheit"]
        if not m or _einheit_vorne(einh) != einh or not F._gleich(F.einheit(einh)[1], F.einheit(e["einheit"])[1]):
            raise Fehler(f"Die Grenzen brauchen die Einheit von {x}, zum Beispiel {t.split()[0] if t.split() else '10'} {e['einheit']}.")
        grenzen.append(float(m[1].replace(",", ".")) * F.einheit(einh)[0] / F.einheit(e["einheit"])[0])
    if grenzen[0] == grenzen[1]:
        raise Fehler("Von und bis müssen verschieden sein.")
    return {"art": "diagramm", "x": x, "y": y, "von": min(grenzen), "bis": max(grenzen), "einheit_x": e["einheit"], "name": kommentar}


def diagramme(v, reihen, werte, auswahl, kontext, punkte=41):
    """Punkte aller Diagramme des Blatts: das ganze Blatt je x-Wert neu gerechnet."""
    n = 0
    for r in reihen:
        if r["art"] != "diagramm":
            continue
        n += 1
        if n > 3:
            r.update(art="fehler", text="Höchstens drei Diagramme je Blatt.", quelle="")
            continue
        xs = [r["von"] + (r["bis"] - r["von"]) * i / (punkte - 1) for i in range(punkte)]
        ys = []
        for x in xs:
            e = F.rechnen(v, werte | {r["x"]: x}, auswahl, kontext, bilder=False)
            ys.append(({s["id"]: s["wert"] for s in e["schritte"]} | {s["id"]: s["wert"] for s in e["eingaben"]}).get(r["y"]))
        einheit_y = next((s["einheit"] for s in [*v["schritte"], *v["eingaben"]] if s["id"] == r["y"]), "")
        r.update(xs=xs, ys=ys, einheit_y=einheit_y)
    return reihen


def _liste(text, einh):
    """„20; 30; 40 mm“ -> ([20, 30, 40], "mm"). Ohne Einheit gilt die des letzten Werts; alles wird in eine Einheit umgerechnet."""
    teile = []
    for t in text.split(";"):
        m = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*(.*?)\s*", t)
        if not m or (m[2] and _einheit_vorne(m[2]) != m[2]):
            raise Fehler("Mehrere Werte so schreiben: b = 20; 30; 40 mm")
        teile.append((float(m[1].replace(",", ".")), m[2]))
    if len(teile) > 12:
        raise Fehler("Höchstens 12 Werte je Variante.")
    ziel = einh or next((e for _, e in reversed(teile) if e), "")
    aus = []
    for x, e in teile:
        e = e or ziel
        if not F._gleich(F.einheit(e)[1], F.einheit(ziel)[1]):
            raise Fehler(f"{x:g} {e} passt nicht zu {ziel}.")
        aus.append(x * F.einheit(e)[0] / F.einheit(ziel)[0])
    return aus, ziel


def _zahl_text(x):
    return f"{x:.10g}".replace(".", ",")


def aus_vorlage(v, ergebnis, t=lambda x: x):
    """Eine gerechnete Vorlage als Rechenblatt: jede Auswahl, Eingabe, Formel und jeder Nachweis als eigene Zeile. t übersetzt die Kommentare."""
    auswahl, werte = ergebnis["auswahl"], {x["id"]: x["wert"] for x in ergebnis["eingaben"]}
    an = lambda x: all(auswahl.get(k) in w for k, w in x.get("nur", {}).items())
    kurz = {"Re": "Re", "Rm": "Rm", "E": "E", "nu": "nu", "soll": "S"}
    z = [f"# {t(v['name'])}"] + ([f"# {', '.join(f'{t(a['name'])}: {t(auswahl[a['id']])}' for a in v['auswahl'])}"] if v.get("auswahl") else [])
    for a in v.get("auswahl", []):
        for name, w in a["optionen"][auswahl[a["id"]]].items():
            x, e = w if isinstance(w, (list, tuple)) else (w, "")
            z.append(f"{name} = {_zahl_text(x)} {e}".rstrip() + f"   # {t(a['name'])}")
    for e in v["eingaben"]:
        if not an(e):
            continue
        if e.get("aus") and werte.get(e["id"]) is None or e.get("aus") and kurz[e["aus"]] == e["id"]:
            if kurz[e["aus"]] != e["id"]:
                z.append(f"{e['id']} = {kurz[e['aus']]}   # {t(e['name'])}")
            continue
        x = werte.get(e["id"])
        z.append((f"{e['id']} = {_zahl_text(x)} {e['einheit']}".rstrip() if x is not None else f"# {e['id']} {t('fehlt')}: {t(e['name'])}" + (f" in {e['einheit']}" if e["einheit"] else "")) + f"   # {t(e['name'])}")
    for s in v["schritte"]:
        if an(s):
            f = F.formel_von(s, auswahl)
            z.append(f"{s['id']} = {f}" + (f" -> {s['einheit']}" if s["einheit"] else "") + f"   # {t(s['name'])}")
    for n in v.get("nachweise", []):
        if an(n):
            z.append(f"{n['ist']} {'>=' if n.get('min') else '<='} {n['grenze']}   # {t(n['name'])}")
    return "\n".join(z)


def varianten(v, werte, auswahl, kontext):
    """Das ganze Blatt für jeden Wert der Variante rechnen: Tabelle mit Ergebnissen und Nachweisen."""
    e = next((x for x in v["eingaben"] if x.get("varianten")), None)
    if not e:
        return None
    spalten = [F.rechnen(v, werte | {e["id"]: x}, auswahl, kontext, bilder=False) for x in e["varianten"]]
    zeilen = [{"id": s["id"], "name": s["name"], "einheit": s["einheit"], "werte": [next(y["wert"] for y in r["schritte"] if y["id"] == s["id"]) for r in spalten]}
              for s in v["schritte"] if not s.get("versteckt")]
    nachweise = [{"name": n["name"], "auslastung": [r["nachweise"][i]["auslastung"] for r in spalten]} for i, n in enumerate(v["nachweise"])]
    return {"id": e["id"], "name": e["name"], "einheit": e["einheit"], "werte": e["varianten"], "zeilen": zeilen, "nachweise": nachweise,
            "gesamt": [r["auslastung"] for r in spalten]}


def _kontext_dazu(formel, env, v, kontext, reihen, zeile):
    """Re, Rm, E, nu, S aus der Konstruktion holen, wenn das Blatt sie verwendet, aber nicht festlegt."""
    for n in sorted(F.namen_in(formel) - set(env)):
        if n in KONTEXT:
            name, e, aus = KONTEXT[n]
            v["eingaben"].append({"id": n, "name": name, "einheit": e, "wert": None, "aus": aus})
            x = kontext.get(aus)
            env[n] = ((x if x is not None else 1.0) * F.einheit(e)[0], F.einheit(e)[1])
            reihen.append({"art": "eingabe", "id": n, "aus": True, "zeile": zeile})
        elif n not in F.NAMEN:
            raise Fehler(f"„{n}“ ist noch nicht festgelegt. Lege es weiter oben fest, zum Beispiel {n} = 10 mm.")
