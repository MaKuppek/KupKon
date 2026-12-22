"""Schwingung, Wechsellast und Stoß. Aufruf als eigener Prozess: python dynamik.py ORDNER (liest fall.json).

Einmal je Teil werden Eigenformen und statische Antworten gerechnet (basis.npz). Alles Weitere setzt sich daraus zusammen:
Antwort = statischer Anteil + Summe der Eigenformen mit ihrer dynamischen Verstärkung. Andere Drehzahl, Dämpfung oder
Rauheit kosten deshalb nur Sekunden.
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

import kern
from kern import Hinweis, melde

# Wechselfestigkeit = fW * Rm, Mittelspannung aM/bM, Rauheit aR/Rm,N,min. Nach FKM-Richtlinie, aus Sekundärquellen
# (Schmied/BFH 2008, idoc.pub, Einbock Akademie). Bei Widersprüchen der vorsichtigere Wert; fW nichtrostend ungeprüft.
GRUPPEN = {
    "stahl": ("Stahl", 0.45, 0.35, -0.1, 0.22, 400), "nichtrostend": ("Nichtrostender Stahl", 0.40, 0.35, -0.1, 0.22, 400),
    "stahlguss": ("Stahlguss", 0.34, 0.35, 0.05, 0.20, 400), "gjs": ("Sphäroguss", 0.34, 0.35, 0.08, 0.16, 400),
    "gjm": ("Temperguss", 0.28, 0.35, 0.13, 0.12, 350), "gjl": ("Grauguss", 0.26, 0.0, 0.5, 0.06, 100),
    "alu": ("Aluminium, Knet", 0.30, 1.0, -0.04, 0.22, 133), "aluguss": ("Aluminium, Guss", 0.30, 1.5, 0.2, 0.20, 133)}
PHASEN = np.arange(24) * np.pi / 24


# ---------------------------------------------------------------- Grundlage: Eigenformen und statische Anteile

def masse_mal(p, tet, dichte, u):
    """Massenmatrix mal Verschiebung, mit genauer Integration. Unabhängig von CalculiX."""
    a, b = (1 + np.sqrt(5 / 14)) / 4, (1 - np.sqrt(5 / 14)) / 4
    punkte = [([.25] * 4, -74 / 5625)] + [(np.where(np.arange(4) == i, 11 / 14, 1 / 14), 343 / 45000) for i in range(4)]
    punkte += [(np.where(np.isin(np.arange(4), (i, j)), a, b), 56 / 2250) for i in range(4) for j in range(i)]
    paare = np.array([(0, 1), (1, 2), (2, 0), (3, 0), (2, 3), (1, 3)])
    nach_rst = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    aus = np.zeros_like(u)
    for l, g in punkte:
        l = np.asarray(l, float)
        form = np.r_[l * (2 * l - 1), 4 * l[paare[:, 0]] * l[paare[:, 1]]]
        ab = np.zeros((10, 4))
        ab[range(4), range(4)] = 4 * l - 1
        ab[range(4, 10), paare[:, 0]] = 4 * l[paare[:, 1]]
        ab[range(4, 10), paare[:, 1]] = 4 * l[paare[:, 0]]
        dv = np.linalg.det(np.einsum("ia,eij->eaj", ab @ nach_rst, p[tet])) * g * dichte
        np.add.at(aus, tet, form[None, :, None] * (np.einsum("i,eij->ej", form, u[tet]) * dv[:, None])[:, None, :])
    return aus


def anteile(lasten):
    """Ruhender Mittelwert und Ausschlag je Last: schwellend pendelt zwischen 0 und voll, wechselnd zwischen plus und minus."""
    faktor = {"ruhend": (1, 0), "schwellend": (.5, .5), "wechselnd": (0, 1)}
    return [(l, *faktor[l.get("verlauf", "ruhend")]) for l in lasten]


def grundlage(ordner, fall):
    """Rechnet oder lädt die Basis. Der Schlüssel enthält alles, was in sie eingeht."""
    w, moden = fall["werkstoff"], fall["dynamik"]["moden"]
    schluessel = hashlib.sha256(json.dumps([fall["lager"], fall["lasten"], fall["feinheit"], moden, [w[k] for k in ("E", "nu", "dichte")],
                                            (ordner / "anzeige.json").stat().st_mtime_ns], sort_keys=True).encode()).hexdigest()
    datei = ordner / "basis.npz"
    if datei.exists():
        with np.load(datei, allow_pickle=False) as z:
            if str(z["schluessel"]) == schluessel:
                return json.loads(str(z["teil"])), [{k[1:]: z[k] for k in z.files if k[0] == n} for n in "gf"]

    def loese(name, text, anteil, p, tet, d, f, sperre):
        volumen = kern.innere_kraefte(p, tet, w, np.zeros_like(p))[1]
        mittel, ausschlag = np.zeros_like(p), np.zeros_like(p)
        for l, m, a in anteile(fall["lasten"]):
            k, g = kern.lasten_setzen(p, d, f, [l])
            k = k + sum((volumen[:, None] * w["dichte"] * 1e-9 * 9810 * r for r in g), np.zeros(3))
            mittel += m * k
            ausschlag += a * k
        statisch = []
        for k in (mittel, ausschlag):
            if np.abs(k).max() < 1e-12:
                statisch += [np.zeros_like(p), np.zeros((len(p), 6))]
                continue
            u, s = kern.loesen(ordner, name, p, tet, w, sperre, k, [])
            kern.gleichgewicht(p, tet, w, u, sperre, k, [])
            statisch += [u, s]
        melde(ordner, text.replace("werden gerechnet", "schwingen"), anteil + 0.12)
        hz, formen = kern.loesen(ordner, name, p, tet, w, sperre, np.zeros_like(p), [], moden=moden)
        phi, sphi = np.array([x[0] for x in formen]), np.array([x[1] for x in formen])
        for i, x in enumerate(phi):  # eigene Kontrolle: aus Steifigkeit und Masse muss dieselbe Frequenz folgen
            m = (x * masse_mal(p, tet, w["dichte"] * 1e-9, x)).sum()
            eigen = np.sqrt((x * kern.innere_kraefte(p, tet, w, x)[0]).sum() / m) / 2 / np.pi
            if abs(eigen / hz[i] - 1) > 0.02:
                raise Hinweis("Die Kontrolle der Eigenfrequenzen ist fehlgeschlagen, das Ergebnis wäre falsch. Rechne mit einer anderen Stufe.")
            phi[i], sphi[i] = x / np.sqrt(m), sphi[i] / np.sqrt(m)
        return hz, phi, sphi, np.einsum("ijk,jk->i", phi, ausschlag), *statisch

    teil, netze = kern.beide_netze(ordner, fall, loese)
    namen = ("p", "tet", "d", "f", "hz", "phi", "sphi", "b", "um", "sm", "ua", "sa")
    netze = [dict(zip(namen, (x.astype(np.float32) if n in ("phi", "sphi", "um", "sm", "ua", "sa") else x for n, x in zip(namen, e)))) for e in netze]
    teil["flaechen"] = list(teil["flaechen"].values())
    np.savez(datei, schluessel=schluessel, teil=json.dumps(teil), **{n + k: x for n, e in zip("gf", netze) for k, x in e.items()})
    return teil, netze


# ---------------------------------------------------------------- Antwort auf Erregung und Stoß

def periodisch(n, f, daempfung):
    """Komplexe Schwingungsantwort bei Frequenz f. Hohe, nicht berechnete Formen wirken über den statischen Anteil mit."""
    r = f / n["hz"]
    c = n["b"] / (2 * np.pi * n["hz"]) ** 2 * (1 / (1 - r**2 + 2j * daempfung * r) - 1)
    return n["ua"] + np.tensordot(c, n["phi"], 1), n["sa"] + np.tensordot(c, n["sphi"], 1)


def halbsinus(n, dauer, daempfung):
    """Zeitverlauf der Eigenformen bei einem Stoß (halbe Sinuswelle), Schritt für Schritt exakt gelöst."""
    w = 2 * np.pi * n["hz"]
    ende = dauer + 1.5 / n["hz"][0]
    dt = min(dauer / 40, 1 / n["hz"][-1] / 12, ende / 400)
    dt = max(dt, ende / 20000)
    t = np.arange(int(ende / dt) + 2) * dt
    stoss = np.where(t <= dauer, np.sin(np.pi * np.clip(t, 0, dauer) / dauer), 0.0)
    z, wd = daempfung, w * np.sqrt(1 - daempfung**2)
    e, si, co = np.exp(-z * w * dt), np.sin(wd * dt), np.cos(wd * dt)
    q, v, verlauf = np.zeros(len(w)), np.zeros(len(w)), [np.zeros(len(w))]
    for i in range(len(t) - 1):  # Last zwischen zwei Schritten linear: q = Einschwingen + A + B t
        b1 = n["b"] * (stoss[i + 1] - stoss[i]) / dt
        a0 = n["b"] * stoss[i] / w**2 - 2 * z * b1 / w**3
        a1 = b1 / w**2
        c1 = q - a0
        c2 = (v - a1 + z * w * c1) / wd
        q, v = (e * (c1 * co + c2 * si) + a0 + a1 * dt,
                e * ((c2 * wd - z * w * c1) * co - (c1 * wd + z * w * c2) * si) + a1)
        verlauf.append(q)
    return t, stoss, np.array(verlauf)


def bei_zeit(n, stoss, q):
    c = q - n["b"] / (2 * np.pi * n["hz"]) ** 2 * stoss
    return n["ua"] * stoss + np.tensordot(c, n["phi"], 1), n["sa"] * stoss + np.tensordot(c, n["sphi"], 1)


# ---------------------------------------------------------------- Dauerfestigkeit

def mises(s):
    xx, yy, zz, xy, yz, zx = np.moveaxis(s, -1, 0)
    return np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy**2 + yz**2 + zx**2))


def wechselfestigkeit(w, gruppe, rz, eigen=None):
    """Ertragbarer Ausschlag an der Oberfläche bei reiner Wechsellast, dazu Rauheitsfaktor und Mittelspannungsempfindlichkeit."""
    _, fw, am, bm, ar, rmin = GRUPPEN[gruppe]
    rauh = 1 - ar * np.log10(max(rz, 1)) * np.log10(max(2 * w["Rm"] / rmin, 1))
    return (eigen or fw * w["Rm"]) * rauh, rauh, max(am * 1e-3 * w["Rm"] + bm, 0)


def ersatzausschlag(a, m, empf):
    """Ausschlag bei Mittelspannung null, der gleich schädlich ist (Haigh-Diagramm nach FKM, Überlastfall 2)."""
    a = np.maximum(a, 1e-12)
    v = m / a
    return a * np.select([v < -1, v <= 1, v < 3], [1 - empf, 1 + empf * v, (1 + empf) * (1 + empf / 3 * v) / (1 + empf / 3)], 3 * (1 + empf) ** 2 / (3 + empf))


def schwingbreite(s, w, gruppe, rz, eigen):
    """Bewertung für auswerten(): gleichwertiger Ausschlag, Vorzeichen der Mittelspannung, Ausnutzung."""
    mittel, komplex = s[..., :6].real, s[..., 6:]
    if w.get("sproede"):  # größte Hauptspannung; ein Anteil auf derselben Richtung ist die sichere Annahme
        ausschlag = np.max([np.abs(kern.bewerten((komplex * np.exp(1j * x)).real, w)[1]) for x in PHASEN], 0)
        m = kern.bewerten(mittel, w)[1]
    else:
        ausschlag = np.max([mises((komplex * np.exp(1j * x)).real) for x in PHASEN], 0)
        spur = mittel[:, :3].sum(1)
        m = mises(mittel) * np.where(spur >= 0, 1, -1)
    grenze, _, empf = wechselfestigkeit(w, gruppe, rz, eigen)
    a = ersatzausschlag(ausschlag, m, empf)
    return a, np.where(m < 0, -1.0, 1.0), a / grenze


# ---------------------------------------------------------------- Ablauf

def erregungen(e):
    """Frequenzen, die Drehzahl und Schneiden erzeugen."""
    if not e["drehzahl"]:
        return []
    n = e["drehzahl"] / 60
    return [("Drehzahl (Unwucht)", n)] + ([("Zahneingriff", n * e["zaehne"]), ("Zahneingriff, doppelte Frequenz", 2 * n * e["zaehne"])] if e["zaehne"] else [])


def rechnen(ordner, fall):
    ordner, e, w = Path(ordner), fall["dynamik"], fall["werkstoff"]
    teil, (grob, fein) = grundlage(ordner, fall)
    melde(ordner, "Schwingung wird ausgewertet", 0.9)
    flaechen, daempfung, hz = {x["nr"]: x for x in teil["flaechen"]}, e["daempfung"] / 100, fein["hz"]
    d, f = fein["d"], fein["f"]
    ecken, index, _ = kern.trennen(f, d[:, [0, 3, 5]], d[:, [3, 1, 4]], d[:, [5, 4, 2]], d[:, [3, 4, 5]])
    liste = erregungen(e)
    if e["betrieb"] == "frei" and e["frequenz"]:
        liste.append(("Eigene Frequenz", e["frequenz"]))
    resonanz = []
    for name, x in liste:
        i = int(np.argmin(np.abs(hz / x - 1)))
        abstand = float(abs(hz[i] / x - 1))
        resonanz.append({"name": name, "hz": x, "form": i + 1, "eigen": float(hz[i]), "abstand": abstand, "auslastung": min(e["abstand"] / 100 / max(abstand, 1e-9), 1e6),
                         "unklar": bool(x > hz[-1] * (1 - e["abstand"] / 100))})
    kopf = {"hz": hz.tolist(), "abweichung_hz": float(np.abs(grob["hz"] / hz - 1).max()), "resonanz": resonanz, "knoten": len(fein["p"]), "fall": fall, "antwort": None}
    felder = dict(ecken=fein["p"][ecken], index=index)
    for i, x in enumerate(fein["phi"]):
        felder[f"form{i}"] = (x / np.linalg.norm(x, axis=1).max())[ecken]
    if np.abs(fein["ua"]).max() > 0:
        ort = int(np.argmax(np.linalg.norm(fein["ua"], axis=1)))
        langsam = float(np.linalg.norm(fein["ua"][ort]))
        antwort = {"art": e["art"], "langsam": langsam, "ort": fein["p"][ort].tolist()}
        ohne = dict(fall, alternativen=[])
        if e["art"] == "stoss":
            dauer = e["stoss_ms"] / 1000
            t, stoss, q = halbsinus(fein, dauer, daempfung)
            q_g = halbsinus(grob, dauer, daempfung)
            an = fein["ua"][ort][None] * stoss[:, None] + (q - fein["b"] / (2 * np.pi * hz) ** 2 * stoss[:, None]) @ fein["phi"][:, ort]
            weg = np.linalg.norm(an, axis=1)
            probe = sorted({int(x) for x in np.linspace(0, len(t) - 1, 50)} | {int(weg.argmax())})
            ob = np.unique(d)
            klein = {k: (x[:, ob] if x.ndim == 3 else x[ob] if k in ("ua", "sa") else x) for k, x in fein.items()}
            hoch = [mises(fein["sm"][ob] + bei_zeit(klein, stoss[i], q[i])[1]).max() for i in probe]
            i = probe[int(np.argmax(hoch))]
            i_g = int(np.argmin(np.abs(q_g[0] - t[i])))
            u, s = bei_zeit(fein, stoss[i], q[i])
            s_g = bei_zeit(grob, q_g[1][i_g], q_g[2][i_g])[1]
            kette = np.linspace(0, len(t) - 1, min(len(t), 400)).astype(int)
            antwort |= {"faktor": float(weg.max() / langsam), "weg": float(weg.max()), "zeit": (t[kette] * 1000).tolist(), "verlauf": weg[kette].tolist(), "last": (stoss[kette] * langsam).tolist(), "zeitpunkt": float(t[i] * 1000)}
            spitze, u_schau = lambda n, s: n["sm"] + s, u
            gesamt_f, gesamt_g = spitze(fein, s), spitze(grob, s_g)
        else:
            quelle = {"langsam": 0.0, "drehzahl": e["drehzahl"] / 60, "zahn": e["drehzahl"] / 60 * e["zaehne"], "frei": e["frequenz"]}[e["betrieb"]]
            if e["betrieb"] != "langsam" and not quelle:
                raise Hinweis("Für die gewählte Erregung fehlt die Drehzahl, die Zähnezahl oder die Frequenz.")
            u, s = periodisch(fein, quelle, daempfung)
            s_g = periodisch(grob, quelle, daempfung)[1]
            laengen = np.array([np.linalg.norm((u[ort] * np.exp(1j * x)).real) for x in PHASEN])
            u_schau = (u * np.exp(1j * PHASEN[laengen.argmax()])).real
            bis = min(hz[-1] * 1.1, max(2.5 * hz[0], 1.4 * quelle, *[1.4 * x for _, x in liste]))  # nur der Bereich, um den es geht
            alle = np.unique(np.concatenate([np.linspace(0, bis, 320), [quelle], *[h * (1 + np.linspace(-4, 4, 17) * max(daempfung, .002)) for h in hz]]))
            alle = alle[(alle >= 0) & (alle <= bis)]
            c = fein["b"] / (2 * np.pi * hz) ** 2 * (1 / (1 - (alle[:, None] / hz) ** 2 + 2j * daempfung * alle[:, None] / hz) - 1)
            kurve = np.linalg.norm(fein["ua"][ort] + c @ fein["phi"][:, ort], axis=1)
            antwort |= {"hz": quelle, "faktor": float(laengen.max() / langsam), "weg": float(laengen.max()), "kurve_hz": alle.tolist(), "kurve": kurve.tolist()}
            def spitze(n, s):  # höchste Beanspruchung im Takt: Mittelwert plus Ausschlag, jeweils die ungünstigste Phase
                alles = np.array([mises(n["sm"] + (s * np.exp(1j * x)).real) for x in np.r_[PHASEN, PHASEN + np.pi]])
                return n["sm"] + (s * np.exp(1j * np.r_[PHASEN, PHASEN + np.pi][alles.argmax(0)])[:, None]).real
            gesamt_f, gesamt_g = spitze(fein, s), spitze(grob, s_g)
        u_schau = np.asarray(u_schau, float)
        fest = lambda n: (n["p"], n["tet"], n["d"], n["f"])
        k1, f1 = kern.auswerten(ohne, flaechen, (*fest(fein), fein["um"] + u_schau, gesamt_f), (*fest(grob), grob["um"] + grob["ua"], gesamt_g), teil["dicke"])
        antwort["spitze"] = k1
        felder |= {"weg": u_schau[ecken], "spitze_auslastung": f1["auslastung"], "spitze_spannung": f1["spannung"], "spitze_zone": f1["zone"]}
        gruppe = fall.get("gruppe")
        if e["art"] != "stoss" and gruppe:
            urteil = lambda x: schwingbreite(x, w, gruppe, e["rz"], e["wechselfest"])
            k2, f2 = kern.auswerten(ohne | {"soll": e["soll"]}, flaechen, (*fest(fein), u_schau, np.hstack([fein["sm"], s])), (*fest(grob), grob["ua"], np.hstack([grob["sm"], s_g])), teil["dicke"], urteil)
            grenze, rauh, empf = wechselfestigkeit(w, gruppe, e["rz"], e["wechselfest"])
            zahl = 1 / k2["sicherheit"] if k2["sicherheit"] else 0
            antwort["dauer"] = k2 | {"grenze": float(grenze), "rauheit": float(rauh), "empfindlichkeit": float(empf), "gruppe": GRUPPEN[gruppe][0],
                                     "lastwechsel": float(1e6 * zahl**-5) if zahl > 1 else None}
            felder |= {"dauer_auslastung": f2["auslastung"], "dauer_spannung": f2["spannung"], "dauer_zone": f2["zone"]}
        kopf["antwort"] = antwort
    kern.speichern(ordner / "dynamik", kopf, **felder)
    return kopf


if __name__ == "__main__":
    ordner = Path(sys.argv[1])
    try:
        rechnen(ordner, json.loads((ordner / "fall.json").read_text()))
    except Hinweis as e:
        (ordner / "fehler.txt").write_text(str(e))
        sys.exit(2)
    except MemoryError:
        (ordner / "fehler.txt").write_text("Der Arbeitsspeicher reicht nicht. Wähle eine gröbere Stufe.")
        sys.exit(2)
