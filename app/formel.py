"""Formeln mit Einheiten: prüfen, ausrechnen, als Formelbild ausgeben, nach einer Größe auflösen.

Der Formeltext wird nur in einen Baum zerlegt (ast.parse) und Knoten für Knoten nach einer festen
Liste erlaubter Bausteine gerechnet. Es wird nie Code ausgeführt.
"""
import ast
import math
import re
from functools import lru_cache
from html import escape


class Formelfehler(Exception):
    """Fehler, dessen Text für den Anwender gedacht ist."""


# ---------------------------------------------------------------- Einheiten: Faktor und Dimension (m, kg, s, K)

_BASIS = {
    "": (1, (0, 0, 0, 0)), "%": (0.01, (0, 0, 0, 0)), "rad": (1, (0, 0, 0, 0)), "°": (math.pi / 180, (0, 0, 0, 0)),
    "µm": (1e-6, (1, 0, 0, 0)), "mm": (1e-3, (1, 0, 0, 0)), "cm": (1e-2, (1, 0, 0, 0)), "dm": (0.1, (1, 0, 0, 0)), "m": (1, (1, 0, 0, 0)),
    "g": (1e-3, (0, 1, 0, 0)), "kg": (1, (0, 1, 0, 0)), "t": (1e3, (0, 1, 0, 0)),
    "ms": (1e-3, (0, 0, 1, 0)), "s": (1, (0, 0, 1, 0)), "min": (60, (0, 0, 1, 0)), "h": (3600, (0, 0, 1, 0)), "Hz": (1, (0, 0, -1, 0)),
    "N": (1, (1, 1, -2, 0)), "kN": (1e3, (1, 1, -2, 0)), "MN": (1e6, (1, 1, -2, 0)),
    "Pa": (1, (-1, 1, -2, 0)), "bar": (1e5, (-1, 1, -2, 0)), "MPa": (1e6, (-1, 1, -2, 0)), "GPa": (1e9, (-1, 1, -2, 0)),
    "Nm": (1, (2, 1, -2, 0)), "Nmm": (1e-3, (2, 1, -2, 0)), "kNm": (1e3, (2, 1, -2, 0)),
    "J": (1, (2, 1, -2, 0)), "kJ": (1e3, (2, 1, -2, 0)), "W": (1, (2, 1, -3, 0)), "kW": (1e3, (2, 1, -3, 0)),
    "l": (1e-3, (3, 0, 0, 0)), "K": (1, (0, 0, 0, 1)), "1": (1, (0, 0, 0, 0)),
}
_HOCH = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
EINHEITEN = ["", "%", "°", "mm", "cm", "m", "µm", "mm²", "cm²", "m²", "mm³", "cm³", "l", "mm⁴", "cm⁴", "N", "kN", "N/mm", "kN/m",
             "MPa", "GPa", "bar", "Nm", "Nmm", "kNm", "kg", "t", "kg/dm³", "s", "min", "h", "1/min", "Hz", "m/s", "m/min", "mm/min",
             "m/s²", "W", "kW", "J", "kJ", "K", "1/K"]


@lru_cache(512)
def einheit(text):
    """'N/mm²' -> (Faktor zur Basiseinheit, Dimension)"""
    faktor, dim, zeichen = 1.0, (0, 0, 0, 0), 1
    for teil in re.split(r"([/·*])", text.replace(" ", "")):
        if teil in ("/", "·", "*"):
            zeichen = -1 if teil == "/" else 1
            continue
        m = re.fullmatch(r"([A-Za-zµ°%1]*)([⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+|\^-?\d)?", teil)
        if not m or m[1] not in _BASIS:
            raise Formelfehler(f"Die Einheit „{text}“ kenne ich nicht.")
        hoch = zeichen * int((m[2] or "1").lstrip("^").translate(_HOCH))
        f, d = _BASIS[m[1]]
        faktor *= f**hoch
        dim = tuple(a + b * hoch for a, b in zip(dim, d))
    return faktor, dim


def _gleich(a, b):
    return all(abs(x - y) < 1e-6 for x, y in zip(a, b))


def dimension_text(dim):
    for e in EINHEITEN:
        if _gleich(einheit(e)[1], dim):
            return e or "ohne Einheit"
    return "·".join(f"{n}^{x:g}" for n, x in zip(("m", "kg", "s", "K"), dim) if abs(x) > 1e-6)


# ---------------------------------------------------------------- Rechnen

_OHNE = (0, 0, 0, 0)
_FUNKTIONEN = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
               "exp": math.exp, "ln": math.log, "log": math.log10}
# e_mm, e_MPa, e_g (1 m/s²): Einheiten für Tabellenwerte in Formeln
NAMEN = {"pi": (math.pi, _OHNE), "e_mm": (1e-3, (1, 0, 0, 0)), "e_MPa": (1e6, (-1, 1, -2, 0)), "e_g": (1.0, (1, 0, -2, 0))}
# Metrisches Regelgewinde nach ISO 261: Nenndurchmesser -> Steigung, beides in mm
REGELGEWINDE = {1.6: .35, 2: .4, 2.5: .45, 3: .5, 4: .7, 5: .8, 6: 1, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2, 16: 2, 18: 2.5, 20: 2.5, 22: 2.5, 24: 3, 27: 3, 30: 3.5,
                33: 3.5, 36: 4, 39: 4, 42: 4.5, 45: 4.5, 48: 5, 52: 5, 56: 5.5, 60: 5.5, 64: 6}
# d2 und d3 nach ISO 724, Spannungsquerschnitt nach ISO 898-1; Ergebnis in mm bzw. mm²
GEWINDE = {"gewinde_P": lambda d, p: (p, 1), "gewinde_d2": lambda d, p: (d - 0.649519 * p, 1), "gewinde_d3": lambda d, p: (d - 1.226869 * p, 1),
           "gewinde_As": lambda d, p: (math.pi / 4 * ((2 * d - 1.876388 * p) / 2) ** 2, 2)}
# Warmgewalzte I-Profile nach EN 10365: Nenngröße -> h, b, tw, tf, r in mm. Querschnittswerte werden daraus samt Ausrundungen berechnet
# (gegen Tabellenwerte geprüft: Fläche auf 0,1 %, Trägheitsmomente auf 1 % genau, siehe tests/test_blatt.py).
PROFILE = {
    "IPE": {80: (80, 46, 3.8, 5.2, 5), 100: (100, 55, 4.1, 5.7, 7), 120: (120, 64, 4.4, 6.3, 7), 140: (140, 73, 4.7, 6.9, 7), 160: (160, 82, 5, 7.4, 9),
            180: (180, 91, 5.3, 8, 9), 200: (200, 100, 5.6, 8.5, 12), 220: (220, 110, 5.9, 9.2, 12), 240: (240, 120, 6.2, 9.8, 15), 270: (270, 135, 6.6, 10.2, 15),
            300: (300, 150, 7.1, 10.7, 15), 330: (330, 160, 7.5, 11.5, 18), 360: (360, 170, 8, 12.7, 18), 400: (400, 180, 8.6, 13.5, 21), 450: (450, 190, 9.4, 14.6, 21),
            500: (500, 200, 10.2, 16, 21), 550: (550, 210, 11.1, 17.2, 24), 600: (600, 220, 12, 19, 24)},
    "HEA": {100: (96, 100, 5, 8, 12), 120: (114, 120, 5, 8, 12), 140: (133, 140, 5.5, 8.5, 12), 160: (152, 160, 6, 9, 15), 180: (171, 180, 6, 9.5, 15),
            200: (190, 200, 6.5, 10, 18), 220: (210, 220, 7, 11, 18), 240: (230, 240, 7.5, 12, 21), 260: (250, 260, 7.5, 12.5, 24), 280: (270, 280, 8, 13, 24),
            300: (290, 300, 8.5, 14, 27), 320: (310, 300, 9, 15.5, 27), 340: (330, 300, 9.5, 16.5, 27), 360: (350, 300, 10, 17.5, 27), 400: (390, 300, 11, 19, 27),
            450: (440, 300, 11.5, 21, 27), 500: (490, 300, 12, 23, 27)},
    "HEB": {100: (100, 100, 6, 10, 12), 120: (120, 120, 6.5, 11, 12), 140: (140, 140, 7, 12, 12), 160: (160, 160, 8, 13, 15), 180: (180, 180, 8.5, 14, 15),
            200: (200, 200, 9, 15, 18), 220: (220, 220, 9.5, 16, 18), 240: (240, 240, 10, 17, 21), 260: (260, 260, 10, 17.5, 24), 280: (280, 280, 10.5, 18, 24),
            300: (300, 300, 11, 19, 27), 320: (320, 300, 11.5, 20.5, 27), 340: (340, 300, 12, 21.5, 27), 360: (360, 300, 12.5, 22.5, 27), 400: (400, 300, 13.5, 24, 27),
            450: (450, 300, 14, 26, 27), 500: (500, 300, 14.5, 28, 27)},
}


def profilwerte(h, b, tw, tf, r):
    """Querschnittswerte eines I-Profils mit vier Ausrundungen, in mm-Potenzen und kg/m (Stahl 7850 kg/m³)."""
    af, c = (1 - math.pi / 4) * r * r, (10 - 3 * math.pi) / (12 - 3 * math.pi) * r
    i0 = (1 / 3 - math.pi / 16) * r**4 - af * c * c
    a = 2 * b * tf + (h - 2 * tf) * tw + 4 * af
    iy = (b * h**3 - (b - tw) * (h - 2 * tf) ** 3) / 12 + 4 * (i0 + af * (h / 2 - tf - c) ** 2)
    iz = 2 * tf * b**3 / 12 + (h - 2 * tf) * tw**3 / 12 + 4 * (i0 + af * (tw / 2 + c) ** 2)
    return {"A": (a, 2), "Iy": (iy, 4), "Iz": (iz, 4), "Wy": (iy / (h / 2), 3), "Wz": (iz / (b / 2), 3), "h": (h, 1), "b": (b, 1), "tw": (tw, 1), "tf": (tf, 1), "m": (a * 7.85e-3, None)}


PROFILFUNKTIONEN = [f"{reihe}_{w}" for reihe in PROFILE for w in ("A", "Iy", "Iz", "Wy", "Wz", "h", "b", "tw", "tf", "m")]
ERLAUBT = sorted([*_FUNKTIONEN, *GEWINDE, *PROFILFUNKTIONEN, "wurzel", "betrag", "min", "max", "wenn", "tabelle", "stufe", "runden"])


@lru_cache(4096)
def baum(text):
    if len(text) > 600:
        raise Formelfehler("Die Formel ist zu lang.")
    # Schreibweise wie in der Tabellenkalkulation: Dezimalkomma, Semikolon trennt, ^ für hoch
    t = re.sub(r"(?<=\d),(?=\d)", ".", text).replace(";", ",").replace("^", "**").replace("·", "*").replace("²", "**2").replace("³", "**3")
    try:
        k = ast.parse(t.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise Formelfehler(f"Die Formel „{text}“ ist unvollständig oder enthält einen Tippfehler.") from None
    _pruefen(k, text, 0)
    return k


def _pruefen(k, text, tiefe):
    if tiefe > 60:
        raise Formelfehler("Die Formel ist zu tief verschachtelt.")
    if isinstance(k, ast.Constant):
        if type(k.value) not in (int, float):
            raise Formelfehler(f"In „{text}“ steht etwas anderes als eine Zahl.")
        kinder = []
    elif isinstance(k, ast.Name):
        kinder = []
    elif isinstance(k, ast.BinOp) and isinstance(k.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
        kinder = [k.left, k.right]
    elif isinstance(k, ast.UnaryOp) and isinstance(k.op, (ast.USub, ast.UAdd)):
        kinder = [k.operand]
    elif isinstance(k, ast.Compare) and len(k.ops) == 1 and isinstance(k.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
        kinder = [k.left, *k.comparators]
    elif isinstance(k, ast.Call) and isinstance(k.func, ast.Name) and k.func.id in ERLAUBT and not k.keywords:
        kinder = k.args
        if any(isinstance(x, ast.Starred) for x in kinder):
            raise Formelfehler(f"Das Zeichen * steht in „{text}“ an der falschen Stelle.")
        n, f = len(kinder), k.func.id
        if not {"wenn": n == 3, "min": n >= 1, "max": n >= 1, "tabelle": n >= 5 and n % 2, "stufe": n >= 3 and n % 2}.get(f, n == 1):
            raise Formelfehler(f"„{f}“ hat in „{text}“ die falsche Anzahl Angaben. Trenne sie mit Semikolon.")
    elif isinstance(k, ast.Call) and isinstance(k.func, ast.Name):
        raise Formelfehler(f"Die Funktion „{k.func.id}“ gibt es nicht. Möglich sind: {', '.join(ERLAUBT)}.")
    else:
        raise Formelfehler(f"In „{text}“ ist etwas nicht erlaubt. Möglich sind Zahlen, Größen, + - * / ^ und Funktionen.")
    for x in kinder:
        _pruefen(x, text, tiefe + 1)


def namen_in(text):
    k = baum(text)
    return {x.id for x in ast.walk(k) if isinstance(x, ast.Name)} - set(ERLAUBT) - set(NAMEN)


def _wert(k, env):
    if isinstance(k, ast.Constant):
        return float(k.value), _OHNE
    if isinstance(k, ast.Name):
        if k.id in env:
            return env[k.id]
        if k.id in NAMEN:
            return NAMEN[k.id]
        raise Formelfehler(f"Die Größe „{k.id}“ ist nicht festgelegt.")
    if isinstance(k, ast.UnaryOp):
        w, d = _wert(k.operand, env)
        return (-w if isinstance(k.op, ast.USub) else w), d
    if isinstance(k, ast.BinOp):
        (a, da), (b, db) = _wert(k.left, env), _wert(k.right, env)
        if isinstance(k.op, (ast.Add, ast.Sub)):
            if not _gleich(da, db):
                raise Formelfehler(f"Einheiten passen nicht zusammen: {dimension_text(da)} und {dimension_text(db)} lassen sich nicht addieren.")
            return (a + b if isinstance(k.op, ast.Add) else a - b), da
        if isinstance(k.op, ast.Mult):
            return a * b, tuple(x + y for x, y in zip(da, db))
        if isinstance(k.op, ast.Div):
            return a / b, tuple(x - y for x, y in zip(da, db))
        if not _gleich(db, _OHNE):
            raise Formelfehler("Ein Exponent darf keine Einheit haben.")
        w = a**b
        if isinstance(w, complex):
            raise ValueError
        return w, tuple(x * b for x in da)
    if isinstance(k, ast.Compare):
        (a, da), (b, db) = _wert(k.left, env), _wert(k.comparators[0], env)
        if not _gleich(da, db):
            raise Formelfehler("Verglichen werden können nur Größen mit gleicher Einheit.")
        o = k.ops[0]
        return float(a < b if isinstance(o, ast.Lt) else a <= b if isinstance(o, ast.LtE) else a > b if isinstance(o, ast.Gt) else a >= b), _OHNE
    f = k.func.id
    if f == "wenn":
        return _wert(k.args[1] if _wert(k.args[0], env)[0] else k.args[2], env)
    w = [_wert(x, env) for x in k.args]
    if f in ("min", "max", "tabelle", "stufe"):
        paare = w if f in ("min", "max") else None
        if paare and not all(_gleich(x[1], w[0][1]) for x in paare):
            raise Formelfehler(f"In „{f}“ müssen alle Größen die gleiche Einheit haben.")
        if paare:
            return (min if f == "min" else max)(x[0] for x in w), w[0][1]
        x, xs, ys = w[0], w[1::2], w[2::2]
        if f == "stufe":  # erster Wert, dessen Grenze noch nicht überschritten ist
            for g, y in zip(xs, ys):
                if not _gleich(g[1], x[1]) and not _gleich(g[1], _OHNE):
                    raise Formelfehler("In „stufe“ passen die Einheiten nicht zusammen.")
                if x[0] <= g[0] * (1 + 1e-9):
                    return y
            raise Formelfehler("Der Wert liegt außerhalb der hinterlegten Tabelle.")
        if x[0] <= xs[0][0]:
            return ys[0]
        for (x0, _), (x1, _), (y0, d), (y1, _) in zip(xs, xs[1:], ys, ys[1:]):
            if x[0] <= x1:
                return y0 + (y1 - y0) * (x[0] - x0) / (x1 - x0), d
        return ys[-1]
    a, d = w[0]
    if f in PROFILFUNKTIONEN:
        reihe, groesse = f.split("_")
        if not _gleich(d, _OHNE) or round(a) not in PROFILE[reihe] or abs(a - round(a)) > 1e-9:
            raise Formelfehler(f"{reihe} {zahl(a)} gibt es nicht. Möglich: {reihe} {', '.join(str(x) for x in PROFILE[reihe])}.")
        x, hoch = profilwerte(*PROFILE[reihe][round(a)])[groesse]
        return (x, (-1, 1, 0, 0)) if hoch is None else (x * 1e-3**hoch, (hoch, 0, 0, 0))
    if f in GEWINDE:
        if not _gleich(d, (1, 0, 0, 0)):
            raise Formelfehler(f"„{f}“ braucht den Nenndurchmesser als Länge, zum Beispiel {f}(12 mm).")
        nenn = round(a * 1000, 3)
        if nenn not in REGELGEWINDE:
            raise Formelfehler(f"M{zahl(nenn)} ist kein metrisches Regelgewinde. Möglich: M{', M'.join(zahl(x) for x in REGELGEWINDE)}.")
        x, hoch = GEWINDE[f](nenn, REGELGEWINDE[nenn])
        return x * 1e-3**hoch, (hoch, 0, 0, 0)
    if f == "wurzel":
        return math.sqrt(a), tuple(x / 2 for x in d)
    if f == "betrag":
        return abs(a), d
    if not _gleich(d, _OHNE):
        raise Formelfehler(f"„{f}“ braucht einen Wert ohne Einheit oder einen Winkel.")
    return (float(round(a)) if f == "runden" else _FUNKTIONEN[f](a)), _OHNE


def wert(text, env, ziel):
    """Formel in Basiseinheiten ausrechnen und gegen die Zieleinheit prüfen."""
    try:
        w, d = _wert(baum(text), env)
    except ZeroDivisionError:
        raise Formelfehler(f"In „{text}“ wird durch null geteilt.") from None
    except (ValueError, OverflowError):
        raise Formelfehler(f"„{text}“ hat mit diesen Werten kein Ergebnis.") from None
    if not _gleich(d, einheit(ziel)[1]):
        raise Formelfehler(f"„{text}“ ergibt {dimension_text(d)}, angegeben ist {ziel or 'ohne Einheit'}.")
    if not math.isfinite(w):
        raise Formelfehler(f"„{text}“ hat mit diesen Werten kein Ergebnis.")
    return w, d


# ---------------------------------------------------------------- Formelbild (MathML)

_GRIECH = dict(alpha="α", beta="β", gamma="γ", delta="δ", epsilon="ε", eta="η", theta="θ", kappa="κ", mu="µ", nu="ν", rho="ρ", sigma="σ",
               tau="τ", phi="φ", psi="ψ", omega="ω", Delta="Δ", Phi="Φ", Omega="Ω", pi="π")


_EINH = {"e_mm": "mm", "e_MPa": "MPa", "e_g": "m/s²"}


def zahl(x, stellen=4):
    if x == 0:
        return "0"
    if abs(x) >= 1e7 or abs(x) < 1e-4:
        m, e = f"{x:.{stellen - 1}e}".split("e")
        return f"{m.rstrip('0').rstrip('.')}".replace(".", ",") + f"·10^{int(e)}"
    n = max(0, stellen - 1 - math.floor(math.log10(abs(x))))
    t = f"{x:,.{n}f}"
    if n:
        t = t.rstrip("0").rstrip(".")
    return t.replace(",", "\u202f").replace(".", ",")


def symbol(name):
    haupt, _, tief = name.partition("_")
    haupt = "λ" if haupt == "lam" else _GRIECH.get(haupt, haupt)
    m = f"<mi>{escape(haupt)}</mi>"
    return f"<msub>{m}<mtext>{escape(tief.replace('_', ','))}</mtext></msub>" if tief else m


def _zahlbild(x, e=""):
    t = zahl(x)
    if "·10^" in t:
        a, b = t.split("·10^")
        m = f"<mn>{a}</mn><mo>·</mo><msup><mn>10</mn><mn>{b.replace('-', '−')}</mn></msup>"
    else:
        m = f"<mn>{t.replace('-', '−')}</mn>"
    return f"<mrow>{m}{_einh(e)}</mrow>"


def _einh(e):
    return f'<mspace width="0.17em"/><mtext>{escape(e)}</mtext>' if e else ""


def _norm_name(f, arg):
    """Profil- und Gewindefunktionen lesbar: IPE_Iy(200) -> („Iy“, „IPE 200“), gewinde_As(12 mm) -> („As“, „M12“). Nur mit fester Zahl."""
    try:
        w, _ = _wert(arg, {})
    except Formelfehler:
        return None
    if f in PROFILFUNKTIONEN:
        reihe, groesse = f.split("_")
        return groesse, f"{reihe} {zahl(w)}"
    if f in GEWINDE:
        return f.split("_")[1], f"M{zahl(w * 1000)}"
    return None


def bild(text, werte=None, env=None):
    """MathML einer Formel. Mit werte = {Name: (Zahl, Einheit)} werden die Zahlen eingesetzt."""
    def klammer(x):
        return f"<mrow><mo>(</mo>{x}<mo>)</mo></mrow>"

    def b(k):
        if isinstance(k, ast.Constant):
            return _zahlbild(k.value)
        if isinstance(k, ast.Name):
            if werte and k.id in werte:
                w, e = werte[k.id]
                x = _zahlbild(w, e)
                return klammer(x) if w < 0 else x
            return symbol(k.id)
        if isinstance(k, ast.UnaryOp):
            x = b(k.operand)
            return f"<mrow><mo>{'−' if isinstance(k.op, ast.USub) else '+'}</mo>{klammer(x) if strich(k.operand) else x}</mrow>"
        if isinstance(k, ast.BinOp):
            l, r = b(k.left), b(k.right)
            if isinstance(k.op, ast.Div):
                if isinstance(k.right, ast.Name) and k.right.id in _EINH:
                    return l
                return f"<mfrac><mrow>{l}</mrow><mrow>{r}</mrow></mfrac>"
            if isinstance(k.op, ast.Pow):
                eingesetzt = isinstance(k.left, ast.Name) and werte and werte.get(k.left.id, (0, ""))[1]
                return f"<msup>{klammer(l) if eingesetzt or not isinstance(k.left, (ast.Name, ast.Constant)) else l}<mrow>{r}</mrow></msup>"
            if isinstance(k.op, ast.Mult):
                if isinstance(k.right, ast.Name) and k.right.id in _EINH:  # 640·e_MPa als „640 MPa“ zeigen
                    return f"<mrow>{l}{_einh(_EINH[k.right.id])}</mrow>"
                return f"<mrow>{klammer(l) if strich(k.left) else l}<mo>·</mo>{klammer(r) if strich(k.right) else r}</mrow>"
            minus = isinstance(k.op, ast.Sub)
            return f"<mrow>{l}<mo>{'−' if minus else '+'}</mo>{klammer(r) if minus and strich(k.right) else r}</mrow>"
        if isinstance(k, ast.Compare):
            z = {ast.Lt: "&lt;", ast.LtE: "≤", ast.Gt: "&gt;", ast.GtE: "≥"}[type(k.ops[0])]
            return f"<mrow>{b(k.left)}<mo>{z}</mo>{b(k.comparators[0])}</mrow>"
        f = k.func.id
        if f == "wurzel":
            # kein <msqrt>: ohne passende Mathe-Schrift lässt der Browser das Wurzelzeichen weg
            return f"<mrow><mo>√</mo>{klammer(b(k.args[0]))}</mrow>"
        if f == "betrag":
            return f"<mrow><mo>|</mo>{b(k.args[0])}<mo>|</mo></mrow>"
        if f == "wenn" and werte is not None:  # nur den Zweig zeigen, der gilt
            return b(k.args[1] if _wert(k.args[0], env)[0] else k.args[2])
        if f in ("tabelle", "stufe"):
            return f"<mrow><mtext>Tabelle</mtext>{klammer(b(k.args[0]))}</mrow>"
        if (n := _norm_name(f, k.args[0])):
            return f"<mrow><mi>{escape(n[0])}</mi><mtext>({escape(n[1])})</mtext></mrow>"
        return f"<mrow><mi>{f}</mi>{klammer('<mo>;</mo>'.join(b(x) for x in k.args))}</mrow>"

    def strich(k):
        return isinstance(k, ast.BinOp) and isinstance(k.op, (ast.Add, ast.Sub)) or isinstance(k, ast.UnaryOp)
    return b(baum(text))


def zeile(text, werte=None, env=None):
    """Formel als eine Textzeile mit <sub> und <super>, für den PDF-Bericht."""
    def sym(n):
        haupt, _, tief = n.partition("_")
        haupt = "λ" if haupt == "lam" else _GRIECH.get(haupt, haupt)
        return escape(haupt) + (f"<sub>{escape(tief.replace('_', ','))}</sub>" if tief else "")

    def num(x, e=""):
        return re.sub(r"\^(-?\d+)", r"<super>\1</super>", zahl(x)) + (f"\u202f{escape(e)}" if e else "")

    def rang(k):  # Bindung: Strich 1, Punkt 2, Hoch 3, sonst 4
        if isinstance(k, ast.BinOp):
            return 1 if isinstance(k.op, (ast.Add, ast.Sub)) else 2 if isinstance(k.op, (ast.Mult, ast.Div)) else 3
        return 1 if isinstance(k, ast.UnaryOp) else 4

    def b(k, mindest=0):
        t = roh(k)
        return f"({t})" if rang(k) < mindest else t

    def roh(k):
        if isinstance(k, ast.Constant):
            return num(k.value)
        if isinstance(k, ast.Name):
            if werte and k.id in werte:
                w, e = werte[k.id]
                return f"({num(w, e)})" if w < 0 else num(w, e)
            return _EINH.get(k.id) or sym(k.id)
        if isinstance(k, ast.UnaryOp):
            return ("−" if isinstance(k.op, ast.USub) else "") + b(k.operand, 2)
        if isinstance(k, ast.BinOp):
            einh = isinstance(k.right, ast.Name) and k.right.id in _EINH
            if isinstance(k.op, ast.Pow):
                t = b(k.left, 4)
                eingesetzt = isinstance(k.left, ast.Name) and werte and werte.get(k.left.id, (0, ""))[1]
                return f"{f'({t})' if eingesetzt else t}<super>{roh(k.right)}</super>"
            if isinstance(k.op, ast.Mult):
                return f"{b(k.left, 2)}\u202f{_EINH[k.right.id]}" if einh else f"{b(k.left, 2)} · {b(k.right, 2)}"
            if isinstance(k.op, ast.Div):
                return b(k.left, 2) if einh else f"{b(k.left, 2)} / {b(k.right, 3)}"
            return f"{b(k.left)} {'−' if isinstance(k.op, ast.Sub) else '+'} {b(k.right, 2 if isinstance(k.op, ast.Sub) else 0)}"
        if isinstance(k, ast.Compare):
            return f"{b(k.left)} {({ast.Lt: '&lt;', ast.LtE: '≤', ast.Gt: '&gt;', ast.GtE: '≥'})[type(k.ops[0])]} {b(k.comparators[0])}"
        f = k.func.id
        if f == "wenn" and werte is not None:
            return b(k.args[1] if _wert(k.args[0], env)[0] else k.args[2])
        if f in ("tabelle", "stufe"):
            return f"Tabelle({roh(k.args[0])})"
        if (n := _norm_name(f, k.args[0])):
            return f"{escape(n[0])}({escape(n[1])})"
        return f"{'√' if f == 'wurzel' else f}({'; '.join(roh(x) for x in k.args)})"
    return roh(baum(text))


# ---------------------------------------------------------------- Ganze Berechnung

BLECH = [0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 35, 40, 50, 60, 70, 80, 90, 100, 120, 150, 200]
RUND = [4, 5, 6, 8, 10, 12, 14, 15, 16, 18, 20, 22, 25, 28, 30, 32, 35, 38, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 130, 140, 150, 160, 180, 200]


def aktiv(x, auswahl):
    return all(auswahl.get(k) in v for k, v in x.get("nur", {}).items())


def auswahl_voll(v, auswahl):
    return {a["id"]: auswahl[a["id"]] if auswahl.get(a["id"]) in a["optionen"] else a.get("start") or next(iter(a["optionen"])) for a in v.get("auswahl", [])}


def formel_von(s, auswahl):
    return s["je"][1][auswahl[s["je"][0]]] if "je" in s else s["formel"]


def rechnen(v, werte, auswahl, kontext, bilder=True):
    """Rechnet eine Vorlage v durch. Was fehlt, steht in 'fehlt'; alles Übrige wird trotzdem gerechnet."""
    auswahl = auswahl_voll(v, auswahl)
    env, anzeige, fehlt, eingaben, schritte, nachweise = {}, {}, {}, [], [], []
    for a in v.get("auswahl", []):
        for name, w in a["optionen"][auswahl[a["id"]]].items():
            x, e = w if isinstance(w, (list, tuple)) else (w, "")
            f, d = einheit(e)
            env[name], anzeige[name] = (x * f, d), (x, e)
    for e in v["eingaben"]:
        if not aktiv(e, auswahl):
            continue
        x, woher = werte.get(e["id"]), "eigen"
        if x is None and e.get("aus"):
            x, woher = kontext.get(e["aus"]), "werkstoff"
        if x is None and not e.get("aus"):
            x, woher = e.get("wert"), "vorgabe"
        eingaben.append({"id": e["id"], "wert": x, "woher": woher if x is not None else "fehlt"})
        if x is None:
            fehlt[e["id"]] = e["name"]
            continue
        f, d = einheit(e["einheit"])
        env[e["id"]], anzeige[e["id"]] = (x * f, d), (x, e["einheit"])
    unbekannt, fehler = set(fehlt), None
    for s in v["schritte"]:
        if not aktiv(s, auswahl):
            continue
        text = formel_von(s, auswahl)
        aus = {"id": s["id"], "name": s["name"], "einheit": s["einheit"], "wert": None} | ({"versteckt": True} if s.get("versteckt") else {})
        if bilder:
            aus["formel"] = f"<math displaystyle='true'>{symbol(s['id'])}<mo>=</mo>{bild(text)}</math>"
        if namen_in(text) & unbekannt:
            unbekannt.add(s["id"])
        elif fehler is None:
            try:
                w = wert(text, env, s["einheit"])
                x = w[0] / einheit(s["einheit"])[0]
                if bilder:
                    aus["eingesetzt"] = f"<math displaystyle='true'>{symbol(s['id'])}<mo>=</mo>{bild(text, anzeige, env)}<mo>=</mo>{_zahlbild(x, s['einheit'])}</math>"
                    symbolisch = bild(text)
                    kopf = "" if s.get("ohne_name") else f"{symbol(s['id'])}<mo>=</mo>"
                    aus["voll"] = f"<math displaystyle='true'>{kopf}{symbolisch}" + (f"<mo>=</mo>{bild(text, anzeige, env)}" if symbolisch != bild(text, anzeige, env) else "") + f"<mo>=</mo>{_zahlbild(x, s['einheit'])}</math>"
                    mitte = zeile(text, anzeige, env)
                    aus["zeile"] = ("" if s.get("ohne_name") else f"{zeile(s['id'])} = ") + f"{zeile(text)} = " + (f"{mitte} = " if mitte != zeile(text) else "") + f"<b>{re.sub(r'\^(-?[0-9]+)', r'<super>\1</super>', zahl(x))} {escape(s['einheit'])}</b>"
                env[s["id"]], anzeige[s["id"]], aus["wert"] = w, (x, s["einheit"]), x
            except Formelfehler as e:
                fehler = f"{s['name']}: {e}"
                unbekannt.add(s["id"])
        else:
            unbekannt.add(s["id"])
        schritte.append(aus)
    for n in v.get("nachweise", []):
        if not aktiv(n, auswahl):
            continue
        aus = {"name": n["name"], "ist": n["ist"], "grenze": n["grenze"], "min": bool(n.get("min")), "auslastung": None}
        if n["ist"] in env and n["grenze"] in env:
            (i, di), (g, dg) = env[n["ist"]], env[n["grenze"]]
            if not _gleich(di, dg):
                fehler = fehler or f"{n['name']}: {symbol_text(n['ist'])} und {symbol_text(n['grenze'])} haben verschiedene Einheiten."
            else:
                # „mindestens“: ein negativer Istwert (etwa eine klaffende Verbindung) ist nie erfüllt
                oben, unten = (g, i) if n.get("min") else (abs(i), g)
                aus["auslastung"] = 0.0 if oben <= 0 else min(oben / unten, 1e6) if unten > 0 else 1e6
        if n["ist"] in anzeige:
            aus["istwert"] = anzeige[n["ist"]]
        if n["grenze"] in anzeige:
            aus["grenzwert"] = anzeige[n["grenze"]]
        nachweise.append(aus)
    zahlen = [n["auslastung"] for n in nachweise]
    return {"auswahl": auswahl, "eingaben": eingaben, "schritte": schritte, "nachweise": nachweise, "fehlt": fehlt, "fehler": fehler,
            "auslastung": max(zahlen) if zahlen and None not in zahlen else None}


def symbol_text(name):
    haupt, _, tief = name.partition("_")
    return ("λ" if haupt == "lam" else _GRIECH.get(haupt, haupt)) + (f"_{tief}" if tief else "")


def _ziel(v, werte, auswahl, kontext, groesse, ziel):
    def f(x):
        r = rechnen(v, werte | {groesse: x}, auswahl, kontext, bilder=False)
        if r["fehler"] or r["fehlt"]:
            return None
        if ziel == "auslastung":
            return r["auslastung"]
        return next((s["wert"] for s in r["schritte"] if s["id"] == ziel), None)
    return f


def loesen(v, werte, auswahl, kontext, groesse, ziel, soll):
    """Sucht den Wert einer Eingabe, bei dem 'ziel' den Wert 'soll' annimmt."""
    e = next((e for e in v["eingaben"] if e["id"] == groesse), None)
    if not e:
        raise Formelfehler("Diese Größe lässt sich nicht suchen.")
    stand = rechnen(v, werte | {groesse: 1.0}, auswahl, kontext, bilder=False)
    if stand["fehlt"]:
        raise Formelfehler("Dafür fehlt noch: " + ", ".join(stand["fehlt"].values()) + ".")
    jetzt = next((x["wert"] for x in rechnen(v, werte, auswahl, kontext, bilder=False)["eingaben"] if x["id"] == groesse), None)
    mitte = abs(jetzt) if jetzt else abs(e.get("wert") or 1) or 1
    f = _ziel(v, werte, auswahl, kontext, groesse, ziel)
    punkte = [mitte * 10 ** (i / 50) for i in range(-200, 201)]
    ys = [f(x) for x in punkte]
    treffer = []
    for (a, ya), (b, yb) in zip(zip(punkte, ys), zip(punkte[1:], ys[1:])):
        if ya is None or yb is None or (ya - soll) * (yb - soll) > 0 or ya == yb:
            continue
        faellt = ya > yb
        for _ in range(60):
            m = (a + b) / 2
            ym = f(m)
            if ym is None or (ym > soll) == faellt:
                a = m
            else:
                b = m
        treffer.append((b if faellt else a, faellt))
    gueltig = [y for y in ys if y is not None]
    if not treffer:
        if gueltig and ziel == "auslastung" and max(gueltig) <= soll:
            raise Formelfehler(f"Die Nachweise sind unabhängig von „{e['name']}“ erfüllt.")
        raise Formelfehler(f"Mit „{e['name']}“ allein lässt sich das nicht erreichen. Ändere eine andere Größe.")
    x, faellt = min(treffer, key=lambda t: abs(math.log(t[0] / mitte)))
    ergebnis = {"wert": x, "einheit": e["einheit"], "richtung": ("mindestens" if faellt else "höchstens") if ziel == "auslastung" else "genau",
                "weitere": [t[0] for t in treffer if t[0] != x]}
    if ziel == "auslastung" and e.get("reihe"):
        reihe = {"blech": BLECH, "rund": RUND, "naht": [3, 4, 5, 6, 7, 8, 10, 12, 15], "fuenf": range(5, 1001, 5)}.get(e["reihe"])
        if e["reihe"] == "ganz":
            rund = math.ceil(x - 1e-9) if faellt else math.floor(x + 1e-9)
        elif faellt:
            rund = next((r for r in reihe if r >= x * (1 - 1e-9)), None)
        else:
            rund = next((r for r in reversed(reihe) if r <= x * (1 + 1e-9)), None)
        if rund and (y := f(float(rund))) is not None and y <= soll * (1 + 1e-9):
            ergebnis |= {"genormt": float(rund), "auslastung": y}
    return ergebnis


def mindestmass(v, werte, auswahl, kontext):
    """Kleinstes Maß (oder Gewinde) der Vorlage, mit dem alle Nachweise passen. None, wenn sie keines kennt."""
    h, voll = v.get("haupt"), auswahl_voll(v, auswahl)
    if isinstance(h, dict):
        h = h.get(voll["quer"])
    if not h:
        return None
    if a := next((a for a in v.get("auswahl", []) if a["id"] == h), None):
        for o in a["optionen"]:
            r = rechnen(v, werte, voll | {h: o}, kontext, bilder=False)
            if r["fehlt"]:
                raise Formelfehler("Dafür fehlt noch: " + ", ".join(r["fehlt"].values()) + ".")
            if not r["fehler"] and r["auslastung"] is not None and r["auslastung"] <= 1:
                return {"id": h, "name": a["name"], "art": "auswahl", "option": o, "auslastung": r["auslastung"]}
        raise Formelfehler("Keine der hinterlegten Größen reicht aus.")
    e = next(e for e in v["eingaben"] if e["id"] == h)
    l = loesen(v, werte, voll, kontext, h, "auslastung", 1)
    if l["richtung"] != "mindestens":
        return None
    return l | {"id": h, "name": e["name"], "art": "dicke" if e.get("reihe") in ("blech", "rund") else "mass"}


def verlauf(v, werte, auswahl, kontext, groesse, ziel):
    """Punkte für das Diagramm: Zielgröße über einer Eingabe."""
    r = rechnen(v, werte, auswahl, kontext, bilder=False)
    jetzt = next((x["wert"] for x in r["eingaben"] if x["id"] == groesse), None)
    if not jetzt or r["fehlt"]:
        return {"x": [], "y": []}
    f = _ziel(v, werte, auswahl, kontext, groesse, ziel)
    xs = [jetzt * (0.4 + 1.8 * i / 72) for i in range(73)]
    return {"x": xs, "y": [f(x) for x in xs], "jetzt": jetzt}


def pruefen(v):
    """Eigene Vorlage auf Vollständigkeit, erlaubte Namen und passende Einheiten prüfen."""
    bekannt = set(NAMEN)
    for x in [*v["eingaben"], *v["schritte"]]:
        n = x["id"]
        if not re.fullmatch(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9]{0,15}(_[A-Za-zÄÖÜäöüß0-9]{1,15}){0,2}", n) or n in ERLAUBT or n in ("lambda", "if", "else", "and", "or", "not", "in", "is", "for", "None", "True", "False"):
            raise Formelfehler(f"„{n}“ geht nicht als Kurzzeichen. Nimm Buchstaben und Ziffern, zum Beispiel sigma_zul.")
        if n in bekannt:
            raise Formelfehler(f"„{n}“ ist doppelt vergeben.")
        einheit(x["einheit"])
        if "formel" in x and (fremd := namen_in(x["formel"]) - bekannt):
            raise Formelfehler(f"In „{x['name']}“ kommt „{sorted(fremd)[0]}“ vor, das ist weder Eingabe noch vorher berechnet.")
        bekannt.add(n)
    for n in v["nachweise"]:
        for k in (n["ist"], n["grenze"]):
            if k not in bekannt:
                raise Formelfehler(f"Der Nachweis „{n['name']}“ verwendet „{k}“, das gibt es nicht.")
    r = rechnen(v, {e["id"]: 1.0 for e in v["eingaben"] if e.get("wert") is None}, {}, {})
    if r["fehler"] and any(x in r["fehler"] for x in ("Einheit", "ergibt")):
        raise Formelfehler(r["fehler"])
