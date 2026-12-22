"""Mitgelieferte Berechnungen. Formelschreibweise: Semikolon trennt Angaben, ^ ist hoch, siehe formel.py.

aus="Re" usw.: Wert kommt aus dem Werkstoff der Konstruktion, solange nichts eingetragen ist.
reihe: Ergebnis der Suche wird auf übliche Maße gerundet. haupt: Maß, dessen Mindestwert die App von selbst zeigt.
"""


def E(id, name, einheit="", wert=None, **k):
    return {"id": id, "name": name, "einheit": einheit, "wert": wert} | k


def S(id, name, einheit, formel, **k):
    return {"id": id, "name": name, "einheit": einheit} | ({"je": formel} if isinstance(formel, tuple) else {"formel": formel}) | k


def N(name, ist, grenze, **k):
    return {"name": name, "ist": ist, "grenze": grenze} | k


RE, EM, NU = E("Re", "Streckgrenze", "MPa", aus="Re"), E("E", "E-Modul", "MPa", aus="E"), E("nu", "Querkontraktion", "", aus="nu")
SF = E("S", "Soll-Sicherheit", "", aus="soll")
ZUL = S("sigma_zul", "Zulässige Spannung", "MPa", "Re/S")
TAUZUL = S("tau_zul", "Zulässige Schubspannung", "MPa", "Re/(wurzel(3)*S)")
TM = "Grundformel der Technischen Mechanik"

# ---- Querschnitte, gemeinsam für Stab, Träger und Knicken
_P = {"Rechteck": ("b", "h"), "Rundstab": ("d",), "Rohr": ("D", "s"), "Vierkantrohr": ("B", "H", "s"), "Eigene Werte": ()}
QUER = {"id": "quer", "name": "Querschnitt", "optionen": {k: {} for k in _P}}


def quer_eingaben(eigene):
    nur = lambda *q: {"nur": {"quer": list(q)}}
    return [E("b", "Breite", "mm", 40, reihe="blech", **nur("Rechteck")), E("h", "Höhe in Lastrichtung", "mm", 20, reihe="blech", **nur("Rechteck")),
            E("d", "Durchmesser", "mm", 25, reihe="rund", **nur("Rundstab")), E("D", "Außendurchmesser", "mm", 40, **nur("Rohr")),
            E("B", "Breite", "mm", 40, **nur("Vierkantrohr")), E("H", "Höhe in Lastrichtung", "mm", 60, **nur("Vierkantrohr")),
            E("s", "Wandstärke", "mm", 4, reihe="blech", **nur("Rohr", "Vierkantrohr"))] + [e | nur("Eigene Werte") for e in eigene]


FLAECHE = S("A", "Querschnittsfläche", "mm²", ("quer", {"Rechteck": "b*h", "Rundstab": "pi/4*d^2", "Rohr": "pi/4*(D^2-(D-2*s)^2)",
            "Vierkantrohr": "B*H-(B-2*s)*(H-2*s)", "Eigene Werte": "A_0"}))
TRAEGHEIT = S("I", "Flächenträgheitsmoment", "cm⁴", ("quer", {"Rechteck": "b*h^3/12", "Rundstab": "pi/64*d^4", "Rohr": "pi/64*(D^4-(D-2*s)^4)",
              "Vierkantrohr": "(B*H^3-(B-2*s)*(H-2*s)^3)/12", "Eigene Werte": "I_0"}))
WIDERSTAND = S("W", "Widerstandsmoment", "cm³", ("quer", {"Rechteck": "I/(h/2)", "Rundstab": "I/(d/2)", "Rohr": "I/(D/2)",
               "Vierkantrohr": "I/(H/2)", "Eigene Werte": "W_0"}))
A0, I0, W0 = E("A_0", "Querschnittsfläche", "mm²", 800), E("I_0", "Flächenträgheitsmoment", "cm⁴", 80), E("W_0", "Widerstandsmoment", "cm³", 20)

GEWINDE = {"id": "gewinde", "name": "Gewinde", "start": "M12", "optionen": {f"M{d:g}": {"d": (d, "mm"), "P": (p, "mm")} for d, p in
           ((5, .8), (6, 1), (8, 1.25), (10, 1.5), (12, 1.75), (14, 2), (16, 2), (20, 2.5), (24, 3), (30, 3.5), (36, 4))}}
KLASSE = {"id": "klasse", "name": "Festigkeitsklasse", "optionen": {"8.8": {"k_v": 0.6}, "10.9": {"k_v": 0.5}, "12.9": {"k_v": 0.5}}}
RP = S("R_p", "Streckgrenze der Schraube", "MPa", ("klasse", {"8.8": "stufe(d; 16*e_mm; 640*e_MPa; 100*e_mm; 660*e_MPa)", "10.9": "940*e_MPa", "12.9": "1100*e_MPa"}))
RM = S("R_m", "Zugfestigkeit der Schraube", "MPa", ("klasse", {"8.8": "stufe(d; 16*e_mm; 800*e_MPa; 100*e_mm; 830*e_MPa)", "10.9": "1040*e_MPa", "12.9": "1220*e_MPa"}))
KERN = [S("d_2", "Flankendurchmesser", "mm", "d-0,6495*P"), S("d_3", "Kerndurchmesser", "mm", "d-1,2269*P"),
        S("A_s", "Spannungsquerschnitt", "mm²", "pi/4*((d_2+d_3)/2)^2")]

# ---- Schnittkraft nach Kienzle: k_c = k_c11 * h^(-m_c), h in mm
SCHNITT = {"id": "stoff", "name": "Werkstoff des Werkstücks", "start": "C45", "optionen": {
    n: {"k_11": (k, "MPa"), "m_c": m} for n, k, m in (("S235JR", 1780, .17), ("C45", 2220, .14), ("42CrMo4", 2500, .26), ("X5CrNi18-10 (1.4301)", 2350, .21), ("EN-GJL-250", 1160, .26), ("AlMgSi", 800, .25))} | {"Eigene Werte": {}}}
EIGEN_KC = [E("k_11", "Spezifische Schnittkraft kc1.1", "MPa", 2000, nur={"stoff": ["Eigene Werte"]}), E("m_c", "Anstiegswert mc", "", .2, nur={"stoff": ["Eigene Werte"]})]
KC = S("k_c", "Spezifische Schnittkraft", "MPa", "k_11*(h/e_mm)^(-m_c)")
KQ = "Kienzle, Beiwerte über cnckalkulator.de und indumor.com (AlMgSi über machiningdoctor.com), Verschleißzuschlag über Wikipedia. Andere Tabellen weichen bis 30 % ab"

V = [
    # ------------------------------------------------ Stäbe und Träger
    dict(id="zugstab", haupt={"Rechteck": "h", "Rundstab": "d", "Rohr": "s", "Vierkantrohr": "s"}, name="Zug oder Druck", gruppe="Stäbe und Träger", skizze="zug", quelle=TM,
         text="Stab mit gleichmäßiger Längskraft. Lange Druckstäbe zusätzlich auf Knicken prüfen.", auswahl=[QUER],
         eingaben=[E("F", "Längskraft", "N", 20000), E("L", "Länge", "mm", 500), *quer_eingaben([A0]), RE, EM, SF],
         schritte=[FLAECHE, S("sigma", "Spannung", "MPa", "F/A"), ZUL, S("Delta_L", "Längenänderung", "mm", "F*L/(E*A)")],
         nachweise=[N("Spannung", "sigma", "sigma_zul")]),
    dict(id="traeger", haupt={"Rechteck": "h", "Rundstab": "d", "Rohr": "s", "Vierkantrohr": "s"}, name="Biegeträger", gruppe="Stäbe und Träger", skizze="traeger", quelle=TM,
         text="Gerader Träger mit Standard-Lastfall. F ist immer die gesamte Last. Gilt für schlanke Träger (Länge ab etwa 5 × Höhe), Eigengewicht ist nicht enthalten.",
         auswahl=[{"id": "lastfall", "name": "Lastfall", "optionen": {
             "Kragarm, Last am Ende": {"k_M": 1, "k_f": 1 / 3}, "Kragarm, Last verteilt": {"k_M": 1 / 2, "k_f": 1 / 8},
             "Zwei Stützen, Last mittig": {"k_M": 1 / 4, "k_f": 1 / 48}, "Zwei Stützen, Last verteilt": {"k_M": 1 / 8, "k_f": 5 / 384},
             "Beidseitig eingespannt, Last mittig": {"k_M": 1 / 8, "k_f": 1 / 192}, "Beidseitig eingespannt, Last verteilt": {"k_M": 1 / 12, "k_f": 1 / 384}}}, QUER],
         eingaben=[E("F", "Gesamtlast", "N", 500), E("L", "Länge", "mm", 200), *quer_eingaben([I0, W0]), RE, EM, SF, E("n_w", "Zulässige Durchbiegung: Länge geteilt durch", "", 300)],
         schritte=[TRAEGHEIT, WIDERSTAND, S("M_b", "Größtes Biegemoment", "Nm", "k_M*F*L"), S("sigma", "Biegespannung", "MPa", "M_b/W"), ZUL,
                   S("f", "Durchbiegung", "mm", "k_f*F*L^3/(E*I)"), S("f_zul", "Zulässige Durchbiegung", "mm", "L/n_w")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung", "f", "f_zul")]),
    dict(id="traeger_frei", haupt={"Rechteck": "h", "Rundstab": "d", "Rohr": "s", "Vierkantrohr": "s"}, name="Träger mit Last an beliebiger Stelle", gruppe="Stäbe und Träger", skizze="stuetzen", quelle=TM,
         text="Träger auf zwei Stützen, Einzellast im Abstand a von der linken Stütze.", auswahl=[QUER],
         eingaben=[E("F", "Kraft", "N", 2000), E("L", "Stützweite", "mm", 600), E("a", "Abstand der Last von links", "mm", 200), *quer_eingaben([I0, W0]), RE, EM, SF,
                   E("n_w", "Zulässige Durchbiegung: Länge geteilt durch", "", 300)],
         schritte=[S("F_A", "Stützkraft links", "N", "F*(L-a)/L"), S("F_B", "Stützkraft rechts", "N", "F*a/L"), S("M_b", "Größtes Biegemoment", "Nm", "F_A*a"), TRAEGHEIT, WIDERSTAND,
                   S("sigma", "Biegespannung", "MPa", "M_b/W"), ZUL,
                   S("a_k", "Kürzerer Abstand der Last zur Stütze", "mm", "min(a; L-a)"),
                   S("f", "Größte Durchbiegung", "mm", "F*a_k*(L^2-a_k^2)^1,5/(9*wurzel(3)*L*E*I)"), S("f_zul", "Zulässige Durchbiegung", "mm", "L/n_w")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung", "f", "f_zul")]),
    dict(id="halteblech", haupt="t", name="Halteblech auf Biegung", gruppe="Stäbe und Träger", skizze="halteblech", quelle=TM,
         text="Einseitig befestigtes Blech, die Kraft drückt im Abstand l auf die flache Seite. Für Laschen, Konsolen und Haltewinkel.",
         eingaben=[E("F", "Kraft", "N", 500), E("l", "Abstand der Kraft zur Befestigung", "mm", 80), E("b", "Breite des Blechs", "mm", 60), E("t", "Blechdicke", "mm", 8, reihe="blech"), RE, EM, SF, E("f_zul", "Zulässige Durchbiegung", "mm", 0.5)],
         schritte=[S("M_b", "Biegemoment", "Nm", "F*l"), S("W", "Widerstandsmoment", "cm³", "b*t^2/6"), S("sigma", "Biegespannung", "MPa", "M_b/W"), ZUL, S("f", "Durchbiegung an der Kraft", "mm", "F*l^3/(3*E*b*t^3/12)")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung", "f", "f_zul")]),
    dict(id="knicken", haupt={"Rechteck": "h", "Rundstab": "d", "Rohr": "s", "Vierkantrohr": "s"}, name="Knicken", gruppe="Stäbe und Träger", skizze="knicken", quelle="Euler und Johnson-Parabel",
         text="Druckstab, mittig belastet. Schlanke Stäbe nach Euler, gedrungene nach Johnson. Ersetzt keinen Nachweis nach Eurocode 3.",
         auswahl=[{"id": "fall", "name": "Lagerung", "optionen": {"Unten fest, oben frei": {"beta": 2}, "Beidseitig gelenkig": {"beta": 1},
                   "Unten fest, oben gelenkig": {"beta": 0.7}, "Beidseitig fest": {"beta": 0.5}}}, QUER],
         eingaben=[E("F", "Druckkraft", "N", 10000), E("L", "Länge", "mm", 800), *quer_eingaben([A0, I0 | {"name": "Kleinstes Flächenträgheitsmoment"}]), RE, EM, E("S_K", "Sicherheit gegen Knicken (gewählt)", "", 3)],
         schritte=[FLAECHE, S("I_min", "Kleinstes Trägheitsmoment", "cm⁴", ("quer", {"Rechteck": "min(b*h^3; h*b^3)/12", "Rundstab": "pi/64*d^4", "Rohr": "pi/64*(D^4-(D-2*s)^4)",
                   "Vierkantrohr": "min(B*H^3-(B-2*s)*(H-2*s)^3; H*B^3-(H-2*s)*(B-2*s)^3)/12", "Eigene Werte": "I_0"})),
                   S("lam", "Schlankheit", "", "beta*L/wurzel(I_min/A)"), S("lam_g", "Grenze zwischen Johnson und Euler", "", "pi*wurzel(2*E/Re)"),
                   S("sigma_K", "Knickspannung", "MPa", "wenn(lam > lam_g; pi^2*E/lam^2; Re-(Re*lam/(2*pi))^2/E)"),
                   S("F_K", "Knickkraft", "N", "sigma_K*A"), S("F_zul", "Zulässige Druckkraft", "N", "F_K/S_K")],
         nachweise=[N("Knicken", "F", "F_zul")]),
    dict(id="lochstab", haupt="t", name="Flachstab mit Bohrung", gruppe="Stäbe und Träger", skizze="lochstab", quelle="Heywood-Näherung für die Formzahl, mit eigener FEM-Rechnung auf 2 % geprüft",
         text="Zugstab mit mittiger Querbohrung. Die Spitzenspannung am Lochrand zählt vor allem bei Wechsellast und spröden Werkstoffen.",
         eingaben=[E("F", "Zugkraft", "N", 20000), E("b", "Breite", "mm", 100, reihe="blech"), E("t", "Dicke", "mm", 4, reihe="blech"), E("d", "Bohrung", "mm", 20), RE, SF],
         schritte=[S("sigma_n", "Spannung im Restquerschnitt", "MPa", "F/((b-d)*t)"), S("K_t", "Formzahl", "", "2+(1-d/b)^3"), S("sigma_max", "Spitze am Lochrand", "MPa", "K_t*sigma_n"), ZUL],
         nachweise=[N("Spitzenspannung", "sigma_max", "sigma_zul")]),
    # ------------------------------------------------ Wellen und Antrieb
    dict(id="torsion", haupt="d", name="Torsion", gruppe="Wellen und Antrieb", skizze="torsion", quelle=TM, text="Voll- oder Hohlwelle. Für eine Vollwelle Innendurchmesser 0 eintragen.",
         eingaben=[E("T", "Drehmoment", "Nm", 100), E("d", "Außendurchmesser", "mm", 20, reihe="rund"), E("d_i", "Innendurchmesser", "mm", 0), E("L", "Länge", "mm", 150), RE, EM, NU, SF,
                   E("phi_zul", "Zulässige Verdrehung", "°", 1)],
         schritte=[S("W_t", "Torsionswiderstandsmoment", "cm³", "pi*(d^4-d_i^4)/(16*d)"), S("tau", "Schubspannung", "MPa", "T/W_t"), TAUZUL,
                   S("G", "Schubmodul", "MPa", "E/(2*(1+nu))"), S("phi", "Verdrehung", "°", "T*L/(G*pi/32*(d^4-d_i^4))")],
         nachweise=[N("Schubspannung", "tau", "tau_zul"), N("Verdrehung", "phi", "phi_zul")]),
    dict(id="welle", haupt="d", name="Welle: Biegung und Torsion", gruppe="Wellen und Antrieb", skizze="welle", quelle="Gestaltänderungsenergiehypothese (von Mises)",
         text="Statischer Nachweis einer glatten Vollwelle. Umlaufbiegung ist Wechsellast, dafür die Dauerfestigkeit unter Dynamik rechnen.",
         eingaben=[E("M_b", "Biegemoment", "Nm", 150), E("T", "Drehmoment", "Nm", 200), E("d", "Durchmesser", "mm", 30, reihe="rund"), RE, SF],
         schritte=[S("sigma_b", "Biegespannung", "MPa", "32*M_b/(pi*d^3)"), S("tau", "Schubspannung", "MPa", "16*T/(pi*d^3)"), S("sigma_v", "Vergleichsspannung", "MPa", "wurzel(sigma_b^2+3*tau^2)"), ZUL],
         nachweise=[N("Vergleichsspannung", "sigma_v", "sigma_zul")]),
    dict(id="leistung", name="Leistung und Drehmoment", gruppe="Wellen und Antrieb", skizze="torsion", quelle=TM, text="Drehmoment aus Leistung und Drehzahl.",
         eingaben=[E("P", "Leistung", "kW", 5.5), E("n", "Drehzahl", "1/min", 1450), E("eta", "Wirkungsgrad", "", 1)], schritte=[S("T", "Drehmoment", "Nm", "eta*P/(2*pi*n)")], nachweise=[]),
    dict(id="passfeder", haupt="l", name="Passfeder", gruppe="Wellen und Antrieb", skizze="passfeder", quelle="DIN 6892 vereinfacht (Methode C), Maße DIN 6885-1 über lepold-maschinenbau.de und dswerk.de; unter 17 und über 58 mm ungeprüft",
         text="Flächenpressung an der Nabe, Form A (runde Enden). Streckgrenze vom schwächsten Teil eintragen: Welle, Nabe oder Feder.",
         eingaben=[E("T", "Drehmoment", "Nm", 150), E("d", "Wellendurchmesser (12 bis 95)", "mm", 30, reihe="rund"), E("l", "Länge der Passfeder", "mm", 40, reihe="fuenf"), RE, SF],
         schritte=[S("b", "Federbreite", "mm", "stufe(d/e_mm; 17; 5; 22; 6; 30; 8; 38; 10; 44; 12; 50; 14; 58; 16; 65; 18; 75; 20; 85; 22; 95; 25)*e_mm"),
                   S("h", "Federhöhe", "mm", "stufe(d/e_mm; 17; 5; 22; 6; 30; 7; 44; 8; 50; 9; 58; 10; 65; 11; 75; 12; 95; 14)*e_mm"),
                   S("t_1", "Nuttiefe Welle", "mm", "stufe(d/e_mm; 17; 3; 22; 3,5; 30; 4; 44; 5; 50; 5,5; 58; 6; 65; 7; 75; 7,5; 95; 9)*e_mm"),
                   S("l_tr", "Tragende Länge", "mm", "l-b"), S("p", "Flächenpressung", "MPa", "2*T/(d*(h-t_1)*l_tr)"), S("p_zul", "Zulässige Pressung", "MPa", "Re/S")],
         nachweise=[N("Flächenpressung", "p", "p_zul")]),
    dict(id="pressverband", name="Pressverband", gruppe="Wellen und Antrieb", skizze="pressverband", quelle="Dickwandige Ringe nach Lamé, wie DIN 7190 elastisch",
         text="Welle und Nabe aus gleichem Werkstoff. Wirksames Übermaß einsetzen: gemessenes Übermaß minus Glättung.",
         eingaben=[E("d", "Fugendurchmesser", "mm", 40), E("D_A", "Außendurchmesser der Nabe", "mm", 80), E("d_I", "Bohrung in der Welle", "mm", 0), E("l", "Fugenlänge", "mm", 40),
                   E("U", "Wirksames Übermaß (im Durchmesser)", "µm", 30), E("mu", "Haftreibung", "", 0.12), E("T", "Zu übertragendes Moment", "Nm", 300), E("S_R", "Sicherheit gegen Rutschen", "", 1.5), RE, EM, NU, SF],
         schritte=[S("Q_A", "Durchmesserverhältnis Nabe", "", "d/D_A"), S("Q_I", "Durchmesserverhältnis Welle", "", "d_I/d"),
                   S("p", "Fugenpressung", "MPa", "U/d*E/((1+Q_A^2)/(1-Q_A^2)+nu+(1+Q_I^2)/(1-Q_I^2)-nu)"),
                   S("T_R", "Rutschmoment", "Nm", "pi/2*d^2*l*mu*p"), S("T_erf", "Gefordertes Moment", "Nm", "T*S_R"),
                   S("sigma_t", "Zug in der Nabe innen", "MPa", "p*(1+Q_A^2)/(1-Q_A^2)"), S("sigma_v", "Vergleichsspannung Nabe", "MPa", "wurzel(sigma_t^2+sigma_t*p+p^2)"), ZUL],
         nachweise=[N("Rutschen", "T_R", "T_erf", min=True), N("Spannung in der Nabe", "sigma_v", "sigma_zul")]),
    dict(id="lager", name="Wälzlager-Lebensdauer", gruppe="Wellen und Antrieb", skizze="lager", quelle="Grundformel nach ISO 281", text="Nominelle Lebensdauer. Tragzahl C steht im Lagerkatalog.",
         auswahl=[{"id": "art", "name": "Lagerart", "optionen": {"Kugellager": {"q": 3}, "Rollenlager": {"q": 10 / 3}}}],
         eingaben=[E("C", "Dynamische Tragzahl", "kN", 19.5), E("P", "Äquivalente Lagerlast", "kN", 2), E("n", "Drehzahl", "1/min", 1500), E("L_soll", "Geforderte Lebensdauer", "h", 10000)],
         schritte=[S("L_h", "Lebensdauer", "h", "(C/P)^q*10^6/n")], nachweise=[N("Lebensdauer", "L_h", "L_soll", min=True)]),
    dict(id="spindel", name="Gewindespindel", gruppe="Wellen und Antrieb", skizze="spindel", quelle="Keilreibung am Gewinde, Grundformel Maschinenelemente; Richtwert der Pressung ungeprüft",
         text="Trapezgewinde, eingängig. Antriebsmoment ohne Reibung am Axiallager.",
         eingaben=[E("F", "Axialkraft", "N", 10000), E("d_2", "Flankendurchmesser", "mm", 18), E("P", "Steigung", "mm", 4), E("mu", "Reibung im Gewinde", "", 0.12), E("m", "Mutterhöhe", "mm", 30), E("p_zul", "Zulässige Pressung der Mutter", "MPa", 10)],
         schritte=[S("phi", "Steigungswinkel", "°", "atan(P/(pi*d_2))"), S("rho", "Reibungswinkel", "°", "atan(mu/cos(pi/12))"), S("T", "Moment zum Heben", "Nm", "F*d_2/2*tan(phi+rho)"),
                   S("eta", "Wirkungsgrad", "%", "tan(phi)/tan(phi+rho)"), S("p", "Pressung im Gewinde", "MPa", "F*P/(m*d_2*pi*P/2)")],
         nachweise=[N("Pressung der Mutter", "p", "p_zul"), N("Selbsthemmung", "phi", "rho")]),
    # ------------------------------------------------ Verbindungen
    dict(id="schraube", haupt="gewinde", name="Schraubenverbindung, Längskraft", gruppe="Verbindungen", skizze="schraube",
         quelle="Formeln nach VDI 2230 Blatt 1, vereinfacht; Werte gegen dswerk.de und normtorial.com geprüft, Schraubenfestigkeit ISO 898-1 über stahlnorm.de",
         text="Eine vorgespannte Schraube. Vereinfacht: mittiger Kraftangriff, Setzverlust als Schätzwert, Kopfreibung am Sechskantkopf.", auswahl=[GEWINDE, KLASSE],
         eingaben=[E("F_A", "Längskraft je Schraube", "N", 8000), E("F_Q", "Querkraft je Schraube (über Reibung)", "N", 0), E("F_K", "Nötige Restklemmkraft (Dichtung)", "N", 2000), E("mu_G", "Reibung im Gewinde und am Kopf", "", 0.12),
                   E("mu_T", "Reibung in der Trennfuge", "", 0.12), E("alpha_A", "Anziehfaktor (Drehmomentschlüssel 1,6)", "", 1.6), E("Phi", "Kraftverhältnis", "", 0.2), E("F_Z", "Vorspannverlust durch Setzen", "N", 2000)],
         schritte=[*KERN, RP, S("F_M", "Montagevorspannkraft (90 % ausgenutzt)", "kN", "0,9*R_p*A_s/wurzel(1+3*(1,5*d_2/((d_2+d_3)/2)*(P/(pi*d_2)+1,155*mu_G))^2)"),
                   S("M_A", "Anziehdrehmoment", "Nm", "F_M*(0,16*P+0,58*d_2*mu_G+1,26*d/2*mu_G)"), S("F_min", "Kleinste Klemmkraft im Betrieb", "kN", "F_M/alpha_A-F_Z-(1-Phi)*F_A"),
                   S("F_erf", "Nötige Klemmkraft", "kN", "F_K+F_Q/mu_T"), S("F_SA", "Zusatzkraft in der Schraube", "kN", "Phi*F_A"), S("F_frei", "Reserve der Schraube (10 % Streckgrenze)", "kN", "0,1*R_p*A_s")],
         nachweise=[N("Klemmkraft hält", "F_min", "F_erf", min=True), N("Schraube nicht überlastet", "F_SA", "F_frei")]),
    dict(id="schraube_quer", haupt="gewinde", name="Schraube auf Abscheren", gruppe="Verbindungen", skizze="abscheren", quelle="EN 1993-1-8 Tabelle 3.4, über Wiley Stahlbau-Kalender und calcoi.com",
         text="Nicht vorgespannte Schrauben, Gewinde in der Scherfuge, Randabstand quer zur Kraft mindestens 1,5 × Lochdurchmesser. Lasten mit Sicherheitsbeiwert einsetzen.", auswahl=[GEWINDE, KLASSE],
         eingaben=[E("F", "Querkraft gesamt", "N", 20000), E("n", "Anzahl Schrauben", "", 2, reihe="ganz"), E("m", "Scherfugen je Schraube", "", 1), E("t", "Kleinste Blechdicke", "mm", 10, reihe="blech"),
                   E("d_0", "Lochdurchmesser", "mm", 13), E("e_1", "Randabstand in Kraftrichtung", "mm", 30), E("Rm", "Zugfestigkeit des Blechs", "MPa", aus="Rm"), E("gamma_M", "Teilsicherheitsbeiwert", "", 1.25)],
         schritte=[*KERN, RM, S("F_v", "Kraft je Scherfuge", "kN", "F/(n*m)"), S("F_vR", "Tragkraft Abscheren", "kN", "k_v*R_m*A_s/gamma_M"),
                   S("alpha_b", "Beiwert Lochleibung", "", "min(e_1/(3*d_0); R_m/Rm; 1)"), S("F_b", "Kraft je Schraube", "kN", "F/n"), S("F_bR", "Tragkraft Lochleibung", "kN", "2,5*alpha_b*Rm*d*t/gamma_M")],
         nachweise=[N("Abscheren", "F_v", "F_vR"), N("Lochleibung", "F_b", "F_bR")]),
    dict(id="schraubengruppe", name="Schraubenkreis unter Moment", gruppe="Verbindungen", skizze="lochkreis", quelle=TM,
         text="Kraft je Schraube auf einem Lochkreis. Das Ergebnis als Querkraft oder Längskraft in die Schraubenberechnung übernehmen.",
         eingaben=[E("T", "Drehmoment um die Kreisachse", "Nm", 500), E("M_K", "Kippmoment", "Nm", 0), E("F_A", "Längskraft gesamt", "N", 0), E("d_t", "Lochkreisdurchmesser", "mm", 180), E("n", "Anzahl Schrauben (ab 3)", "", 8)],
         schritte=[S("F_Q", "Querkraft je Schraube", "N", "2*T/(n*d_t)"), S("F_S", "Größte Längskraft je Schraube", "N", "F_A/n+4*M_K/(n*d_t)")], nachweise=[]),
    dict(id="einschraubtiefe", haupt="m", name="Einschraubtiefe", gruppe="Verbindungen", skizze="einschraub", quelle="Scherfläche des Innengewindes wie VDI 2230, ohne Aufweitungsbeiwerte; Scherfestigkeit 0,6 × Rm als Faustwert, ungeprüft",
         text="Das Innengewinde soll mehr halten als die Schraube. Zugfestigkeit ist die des Teils mit dem Innengewinde.", auswahl=[GEWINDE, KLASSE],
         eingaben=[E("m", "Einschraubtiefe", "mm", 15, reihe="fuenf"), E("Rm", "Zugfestigkeit des Innengewindes", "MPa", aus="Rm"), E("S_G", "Zuschlag", "", 1.25)],
         schritte=[*KERN, RM, S("F_B", "Bruchkraft der Schraube", "kN", "R_m*A_s"), S("F_erf", "Geforderte Tragkraft", "kN", "S_G*F_B"),
                   S("A_G", "Scherfläche Innengewinde", "mm²", "pi*d*m/P*(P/2+(d-d_2)*tan(pi/6))"), S("F_G", "Tragkraft Innengewinde", "kN", "0,6*Rm*A_G")],
         nachweise=[N("Gewinde reißt nicht aus", "F_G", "F_erf", min=True)]),
    dict(id="kehlnaht", haupt="a", name="Kehlnaht", gruppe="Verbindungen", skizze="naht", quelle="EN 1993-1-8, 4.5.3.3 vereinfachtes Verfahren, Beiwerte über Formelsammlung Stahlbau EC3",
         text="Kraft wirkt entlang oder quer zur Naht. Lasten mit Sicherheitsbeiwert einsetzen. Nur statisch, ohne Biegung in der Naht.",
         auswahl=[{"id": "stahl", "name": "Grundwerkstoff", "optionen": {"S235": {"f_u": (360, "MPa"), "beta_w": .8}, "S275": {"f_u": (430, "MPa"), "beta_w": .85}, "S355": {"f_u": (490, "MPa"), "beta_w": .9}}}],
         eingaben=[E("F", "Kraft", "N", 40000), E("a", "Nahtdicke", "mm", 4, reihe="naht"), E("l", "Länge je Naht", "mm", 80), E("n", "Anzahl Nähte", "", 2, reihe="ganz"), E("gamma_M", "Teilsicherheitsbeiwert", "", 1.25)],
         schritte=[S("l_eff", "Wirksame Länge", "mm", "l-2*a"), S("tau_w", "Nahtspannung", "MPa", "F/(n*a*l_eff)"), S("f_vw", "Tragfähigkeit der Naht", "MPa", "f_u/(wurzel(3)*beta_w*gamma_M)")],
         nachweise=[N("Nahtspannung", "tau_w", "f_vw")]),
    dict(id="bolzen", haupt="d", name="Bolzen in Gabel und Stange", gruppe="Verbindungen", skizze="bolzen", quelle="Üblicher Ansatz für Spielpassung, M = F·(t_S + 2·t_G)/8 (Maschinenelemente)",
         text="Bolzen zweischnittig, mit Spiel. Streckgrenze des Bolzens getrennt eintragen.",
         eingaben=[E("F", "Kraft", "N", 10000), E("d", "Bolzendurchmesser", "mm", 16, reihe="rund"), E("t_S", "Dicke der Stange", "mm", 20, reihe="blech"), E("t_G", "Dicke einer Gabelwange", "mm", 10, reihe="blech"), E("R_B", "Streckgrenze des Bolzens", "MPa", aus="Re"), RE, SF],
         schritte=[S("M_b", "Biegemoment", "Nm", "F*(t_S+2*t_G)/8"), S("sigma_b", "Biegespannung", "MPa", "32*M_b/(pi*d^3)"), S("sigma_zul", "Zulässige Biegespannung", "MPa", "R_B/S"),
                   S("tau", "Größte Schubspannung", "MPa", "4/3*F/(2*pi/4*d^2)"), S("tau_zul", "Zulässige Schubspannung", "MPa", "R_B/(wurzel(3)*S)"),
                   S("p", "Größte Flächenpressung", "MPa", "max(F/(d*t_S); F/(2*d*t_G))"), S("p_zul", "Zulässige Pressung", "MPa", "Re/S")],
         nachweise=[N("Biegung Bolzen", "sigma_b", "sigma_zul"), N("Abscheren", "tau", "tau_zul"), N("Lochleibung", "p", "p_zul")]),
    # ------------------------------------------------ Platten und Druck
    dict(id="kreisplatte", haupt="t", name="Runde Platte unter Druck", gruppe="Platten und Druck", skizze="kreisplatte", quelle="Kirchhoffsche Plattentheorie, mit eigener FEM-Rechnung geprüft", druck=True,
         text="Gleichmäßiger Druck auf der ganzen Fläche. Gilt, solange die Durchbiegung kleiner als die halbe Dicke bleibt.",
         auswahl=[{"id": "rand", "name": "Rand", "optionen": {"Eingespannt": {}, "Aufliegend": {}}}],
         eingaben=[E("p", "Überdruck", "bar", 2), E("r", "Radius bis zur Auflage", "mm", 100), E("t", "Dicke", "mm", 4, reihe="blech"), RE, EM, NU, SF],
         schritte=[S("sigma", "Größte Biegespannung", "MPa", ("rand", {"Eingespannt": "3/4*p*r^2/t^2", "Aufliegend": "3*(3+nu)/8*p*r^2/t^2"})), ZUL,
                   S("f", "Durchbiegung in der Mitte", "mm", ("rand", {"Eingespannt": "3*(1-nu^2)/16*p*r^4/(E*t^3)", "Aufliegend": "3*(1-nu)*(5+nu)/16*p*r^4/(E*t^3)"})), S("f_zul", "Gültigkeitsgrenze", "mm", "t/2")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung klein genug", "f", "f_zul")]),
    dict(id="platte_kraft", haupt="t", name="Platte mit Einzelkraft", gruppe="Platten und Druck", skizze="platte_kraft", quelle="Plattentheorie, Druckstelle nach Roark (Tabelle 11.2), mit eigener FEM-Rechnung geprüft",
         text="Runde Platte, Kraft in der Mitte auf einer kleinen runden Druckstelle. Für eine quadratische Platte den halben Abstand der Auflagen als Radius nehmen, das ist eine Näherung.",
         auswahl=[{"id": "rand", "name": "Rand", "optionen": {"Eingespannt": {"k_r": 0}, "Aufliegend": {"k_r": 1}}}],
         eingaben=[E("F", "Kraft", "N", 5000), E("r", "Radius bis zur Auflage", "mm", 100), E("d_F", "Durchmesser der Druckstelle", "mm", 20), E("t", "Dicke", "mm", 10, reihe="blech"), RE, EM, NU, SF],
         schritte=[S("r_0", "Wirksamer Radius der Druckstelle", "mm", "wenn(d_F/2 < t/2; wurzel(1,6*(d_F/2)^2+t^2)-0,675*t; d_F/2)"),
                   S("sigma_m", "Biegespannung in der Mitte", "MPa", "3*F/(2*pi*t^2)*((1+nu)*ln(r/r_0)+k_r)"), S("sigma_r", "Biegespannung am Rand", "MPa", "(1-k_r)*3*F/(2*pi*t^2)"),
                   S("sigma", "Größte Biegespannung", "MPa", "max(sigma_m; sigma_r)"), ZUL,
                   S("f", "Durchbiegung in der Mitte", "mm", ("rand", {"Eingespannt": "3*(1-nu^2)*F*r^2/(4*pi*E*t^3)", "Aufliegend": "3*(1-nu)*(3+nu)*F*r^2/(4*pi*E*t^3)"})), S("f_zul", "Gültigkeitsgrenze", "mm", "t/2")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung klein genug", "f", "f_zul")]),
    dict(id="rechteckplatte", haupt="t", name="Rechteckige Platte unter Druck", gruppe="Platten und Druck", skizze="rechteckplatte", quelle="Roark, Tabelle 11.4, über engineersedge.com (Querkontraktion 0,3)", druck=True,
         text="Alle vier Seiten gleich gelagert, gleichmäßiger Druck. a ist die längere Seite.", auswahl=[{"id": "rand", "name": "Rand", "optionen": {"Eingespannt": {}, "Aufliegend": {}}}],
         eingaben=[E("p", "Überdruck", "bar", 1), E("a", "Lange Seite", "mm", 300), E("b", "Kurze Seite", "mm", 200), E("t", "Dicke", "mm", 5, reihe="blech"), RE, EM, SF],
         schritte=[S("k_1", "Beiwert Spannung", "", ("rand", {"Eingespannt": "tabelle(a/b; 1; 0,3078; 1,2; 0,3834; 1,4; 0,4356; 1,6; 0,468; 1,8; 0,4872; 2; 0,4974; 4; 0,5)",
                   "Aufliegend": "tabelle(a/b; 1; 0,2874; 1,2; 0,3762; 1,4; 0,453; 1,6; 0,5172; 1,8; 0,5688; 2; 0,6102; 3; 0,7134; 4; 0,741; 5; 0,7476; 10; 0,75)"})),
                   S("k_2", "Beiwert Durchbiegung", "", ("rand", {"Eingespannt": "tabelle(a/b; 1; 0,0138; 1,2; 0,0188; 1,4; 0,0226; 1,6; 0,0251; 1,8; 0,0267; 2; 0,0277; 4; 0,0284)",
                   "Aufliegend": "tabelle(a/b; 1; 0,0444; 1,2; 0,0616; 1,4; 0,077; 1,6; 0,0906; 1,8; 0,1017; 2; 0,111; 3; 0,1335; 4; 0,14; 5; 0,1417; 10; 0,1421)"})),
                   S("sigma", "Größte Biegespannung", "MPa", "k_1*p*b^2/t^2"), ZUL, S("f", "Durchbiegung in der Mitte", "mm", "k_2*p*b^4/(E*t^3)"), S("f_zul", "Gültigkeitsgrenze", "mm", "t/2")],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul"), N("Durchbiegung klein genug", "f", "f_zul")]),
    dict(id="blindflansch", haupt="t", name="Blindflansch, Vorauslegung", gruppe="Platten und Druck", skizze="flansch", quelle="Aufliegende Kreisplatte bis zum Lochkreis, bewusst auf der sicheren Seite", druck=True,
         text="Schnelle Vorgabe für die Dicke. Kein Nachweis nach AD 2000 oder EN 13445. Die Dichtkraft kommt dazu, rechne die Schrauben getrennt.", auswahl=[GEWINDE | {"name": "Schrauben"}],
         eingaben=[E("p", "Prüfdruck", "bar", 40), E("d_D", "Durchmesser der Dichtung", "mm", 138), E("d_t", "Lochkreisdurchmesser", "mm", 180), E("n", "Anzahl Schrauben", "", 8), E("t", "Dicke", "mm", 18, reihe="blech"), RE, NU, SF],
         schritte=[S("F_p", "Druckkraft gesamt", "kN", "p*pi/4*d_D^2"), S("F_S", "Kraft je Schraube aus Druck", "kN", "F_p/n"), S("sigma", "Biegespannung in der Mitte", "MPa", "3*(3+nu)/8*p*(d_t/2)^2/t^2"), ZUL],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul")]),
    dict(id="rohr", haupt="s", name="Rohr unter Innendruck", gruppe="Platten und Druck", skizze="rohr", quelle="Lamé, Rohr mit geschlossenen Enden", druck=True, text="Gilt für dünne und dicke Wände, geradliniges Rohr ohne Abzweige.",
         eingaben=[E("p", "Überdruck", "bar", 100), E("D", "Außendurchmesser", "mm", 60.3), E("s", "Wandstärke", "mm", 4, reihe="blech"), RE, SF],
         schritte=[S("sigma_t", "Umfangsspannung nach Kesselformel", "MPa", "p*(D-2*s)/(2*s)"), S("sigma_v", "Vergleichsspannung innen", "MPa", "wurzel(3)*p*D^2/(D^2-(D-2*s)^2)"), ZUL],
         nachweise=[N("Vergleichsspannung", "sigma_v", "sigma_zul")]),
    dict(id="pruefenergie", name="Druckprüfung: gespeicherte Energie", gruppe="Platten und Druck", skizze="rohr", quelle="Isentrope Entspannung eines idealen Gases und Kompression von Wasser", druck=True,
         text="Vergleicht, was bei einem Bruch frei wird: Prüfung mit Gas gegen Prüfung mit Wasser.",
         eingaben=[E("p", "Prüfüberdruck", "bar", 40), E("V", "Volumen", "l", 10), E("kappa", "Isentropenexponent (Luft, Stickstoff)", "", 1.4), E("K_W", "Kompressionsmodul Wasser", "GPa", 2.1), E("p_0", "Umgebungsdruck", "bar", 1)],
         schritte=[S("W_G", "Energie mit Gas", "kJ", "(p+p_0)*V/(kappa-1)*(1-(p_0/(p+p_0))^((kappa-1)/kappa))"), S("W_W", "Energie mit Wasser", "kJ", "p^2*V/(2*K_W)"), S("x", "Gas speichert das Vielfache von Wasser", "", "W_G/W_W")], nachweise=[]),
    # ------------------------------------------------ Vorrichtungen
    dict(id="spannkraft", name="Spannkraft über Reibung", gruppe="Vorrichtungen", skizze="spannen", quelle=TM, text="Werkstück wird nur durch Reibung gehalten. Schnittkraft großzügig ansetzen, beim Fräsen wechselt sie.",
         eingaben=[E("F_S", "Schnittkraft", "N", 1500), E("mu", "Reibung am Werkstück", "", 0.15), E("z", "Reibflächen (Auflage und Spanner)", "", 2), E("S_S", "Sicherheit (gewählt)", "", 2), E("F_Sp", "Vorhandene Spannkraft", "N", 12000)],
         schritte=[S("F_erf", "Nötige Spannkraft", "N", "S_S*F_S/(mu*z)")], nachweise=[N("Spannkraft reicht", "F_Sp", "F_erf", min=True)]),
    dict(id="pratze", haupt="h", name="Spannpratze", gruppe="Vorrichtungen", skizze="pratze", quelle=TM, text="Pratze liegt hinten auf einer Stütze, vorn auf dem Werkstück, dazwischen zieht die Schraube. Geprüft wird der Querschnitt am Langloch.",
         eingaben=[E("F_S", "Schraubenkraft", "N", 15000), E("l_1", "Abstand Schraube zur Stütze", "mm", 60), E("l", "Abstand Werkstück zur Stütze", "mm", 110), E("b", "Breite", "mm", 40), E("b_L", "Breite des Langlochs", "mm", 13), E("h", "Höhe", "mm", 25, reihe="blech"), RE, SF],
         schritte=[S("F_W", "Kraft auf das Werkstück", "N", "F_S*l_1/l"), S("M_b", "Biegemoment an der Schraube", "Nm", "F_W*(l-l_1)"), S("W", "Widerstandsmoment am Langloch", "cm³", "(b-b_L)*h^2/6"), S("sigma", "Biegespannung", "MPa", "M_b/W"), ZUL],
         nachweise=[N("Biegespannung", "sigma", "sigma_zul")]),
    dict(id="druckfeder", name="Druckfeder", gruppe="Vorrichtungen", skizze="feder", quelle="EN 13906-1 über dswerk.de; statisch zulässig 0,5 × Rm. Blocklänge für angelegte, geschliffene Enden",
         text="Kaltgeformte Schraubendruckfeder, ruhende Last. Zugfestigkeit des Federdrahts aus dem Datenblatt eintragen, sie hängt vom Drahtdurchmesser ab.",
         eingaben=[E("F", "Federkraft", "N", 100), E("d", "Drahtdurchmesser", "mm", 2), E("D", "Mittlerer Windungsdurchmesser", "mm", 16), E("n", "Federnde Windungen", "", 8), E("L_0", "Länge ohne Last", "mm", 50), E("G", "Schubmodul", "MPa", 81500), E("R_F", "Zugfestigkeit des Drahts", "MPa")],
         schritte=[S("R", "Federrate", "N/mm", "G*d^4/(8*D^3*n)"), S("s", "Federweg", "mm", "F/R"), S("tau", "Schubspannung", "MPa", "8*F*D/(pi*d^3)"), S("tau_zul", "Zulässig, ruhend", "MPa", "0,5*R_F"),
                   S("L_1", "Länge unter Last", "mm", "L_0-s"), S("L_c", "Blocklänge", "mm", "(n+2)*d")],
         nachweise=[N("Schubspannung", "tau", "tau_zul"), N("Feder geht nicht auf Block", "L_1", "L_c", min=True)]),
    dict(id="anschlag", name="Seil oder Kette im Schrägzug", gruppe="Vorrichtungen", skizze="anschlag", quelle=TM, text="Kraft je Strang beim Anheben. Bei vier Strängen nur zwei als tragend rechnen, wenn die Last starr ist. Maßgebend bleibt die Tragfähigkeit auf dem Anhänger.",
         eingaben=[E("m", "Masse der Last", "kg", 500), E("n", "Tragende Stränge", "", 2), E("beta", "Neigungswinkel zur Senkrechten", "°", 45), E("F_zul", "Tragfähigkeit je Strang", "kN", 10), E("beta_max", "Größter erlaubter Winkel", "°", 60)],
         schritte=[S("F", "Kraft je Strang", "kN", "m*9,81*e_g/(n*cos(beta))")], nachweise=[N("Tragfähigkeit", "F", "F_zul"), N("Neigungswinkel", "beta", "beta_max")]),
    # ------------------------------------------------ Kontakt und Allgemeines
    dict(id="vergleich", name="Vergleichsspannung", gruppe="Allgemein", skizze="element", quelle="Gestaltänderungsenergiehypothese (von Mises), ebener Spannungszustand", text="Fasst Zug in zwei Richtungen und Schub zusammen.",
         eingaben=[E("sigma_x", "Spannung in X", "MPa", 100), E("sigma_y", "Spannung in Y", "MPa", 0), E("tau", "Schubspannung", "MPa", 50), RE, SF],
         schritte=[S("sigma_v", "Vergleichsspannung", "MPa", "wurzel(sigma_x^2+sigma_y^2-sigma_x*sigma_y+3*tau^2)"), ZUL], nachweise=[N("Vergleichsspannung", "sigma_v", "sigma_zul")]),
    dict(id="pressung", name="Flächenpressung", gruppe="Allgemein", skizze="pressung", quelle=TM, text="Gleichmäßige Pressung auf einer Rechteckfläche. Zulässig ist hier die Streckgrenze des weicheren Teils geteilt durch die Sicherheit.",
         eingaben=[E("F", "Kraft", "N", 20000), E("l", "Länge", "mm", 40), E("b", "Breite", "mm", 20), RE, SF], schritte=[S("p", "Flächenpressung", "MPa", "F/(l*b)"), S("p_zul", "Zulässige Pressung", "MPa", "Re/S")], nachweise=[N("Flächenpressung", "p", "p_zul")]),
    dict(id="hertz", name="Hertzsche Pressung", gruppe="Allgemein", skizze="hertz", quelle="Hertz; Fließbeginn bei etwa 1,6 × Streckgrenze (Johnson, Contact Mechanics), hier für beide Formen angesetzt",
         text="Kugel oder Zylinder drückt auf eine Ebene, beide aus gleichem Werkstoff.", auswahl=[{"id": "form", "name": "Form", "optionen": {"Kugel": {}, "Zylinder": {}}}],
         eingaben=[E("F", "Kraft", "N", 500), E("r", "Radius", "mm", 20), E("l", "Berührlänge", "mm", 20, nur={"form": ["Zylinder"]}), RE, EM, NU, SF],
         schritte=[S("E_r", "Wirksamer E-Modul", "MPa", "E/(2*(1-nu^2))"), S("p_H", "Größte Pressung", "MPa", ("form", {"Kugel": "(6*F*E_r^2/(pi^3*r^2))^(1/3)", "Zylinder": "wurzel(F*E_r/(pi*l*r))"})), S("p_zul", "Beginn bleibender Eindrücke", "MPa", "1,6*Re/S")],
         nachweise=[N("Hertzsche Pressung", "p_H", "p_zul")]),
    dict(id="waerme", name="Wärmedehnung", gruppe="Allgemein", skizze="zug", quelle=TM + "; Ausdehnungszahlen sind übliche Richtwerte, ungeprüft", text="Längenänderung und die Spannung, wenn das Teil sich nicht dehnen kann.",
         auswahl=[{"id": "stoff", "name": "Werkstoffgruppe", "optionen": {"Baustahl": {"alpha": (12e-6, "1/K")}, "Edelstahl (austenitisch)": {"alpha": (16.5e-6, "1/K")}, "Aluminium": {"alpha": (23e-6, "1/K")}, "Grauguss": {"alpha": (10e-6, "1/K")}}}],
         eingaben=[E("L", "Länge", "mm", 1000), E("Delta_T", "Temperaturänderung", "K", 60), RE, EM, SF], schritte=[S("Delta_L", "Längenänderung", "mm", "alpha*L*Delta_T"), S("sigma", "Spannung, wenn fest eingespannt", "MPa", "E*alpha*Delta_T"), ZUL],
         nachweise=[N("Spannung bei fester Einspannung", "sigma", "sigma_zul")]),
    # ------------------------------------------------ Zerspanung und Stoß
    dict(id="drehen", name="Schnittkraft beim Drehen", gruppe="Zerspanung und Stoß", skizze="drehen", quelle=KQ, auswahl=[SCHNITT], last=dict(kraft="F_c", drehzahl="n"),
         text="Hauptschnittkraft nach Kienzle. Vorschub- und Passivkraft kommen dazu, sie sind meist kleiner als die Schnittkraft.",
         eingaben=[*EIGEN_KC, E("a_p", "Schnitttiefe", "mm", 3), E("f", "Vorschub je Umdrehung", "mm", 0.3), E("kappa", "Einstellwinkel", "°", 95), E("K", "Zuschlag für Verschleiß", "", 1.5), E("v_c", "Schnittgeschwindigkeit", "m/min", 150), E("D", "Drehdurchmesser", "mm", 60)],
         schritte=[S("b", "Spanungsbreite", "mm", "a_p/sin(kappa)"), S("h", "Spanungsdicke", "mm", "f*sin(kappa)"), KC, S("F_c", "Schnittkraft", "N", "b*h*k_c*K"), S("n", "Drehzahl", "1/min", "v_c/(pi*D)"), S("P_c", "Schnittleistung", "kW", "F_c*v_c")], nachweise=[]),
    dict(id="fraesen", name="Schnittkraft beim Fräsen", gruppe="Zerspanung und Stoß", skizze="fraesen", quelle=KQ + "; mittlere Spanungsdicke nach Springer-Formelanhang", auswahl=[SCHNITT], last=dict(kraft="F_ges", drehzahl="n", zaehne="z", verlauf="schwellend"),
         text="Mittlere Kraft im Eingriff. Beim Fräsen schwankt sie mit jeder Schneide, deshalb wird sie als schwellende Last übernommen.",
         eingaben=[*EIGEN_KC, E("D", "Fräserdurchmesser", "mm", 20), E("z", "Zähnezahl", "", 4), E("a_p", "Schnitttiefe", "mm", 10), E("a_e", "Eingriffsbreite", "mm", 8), E("f_z", "Vorschub je Zahn", "mm", 0.08), E("kappa", "Einstellwinkel", "°", 90), E("K", "Zuschlag für Verschleiß", "", 1.5), E("v_c", "Schnittgeschwindigkeit", "m/min", 120)],
         schritte=[S("phi_s", "Eingriffswinkel", "°", "acos(1-2*a_e/D)"), S("b", "Spanungsbreite", "mm", "a_p/sin(kappa)"), S("h", "Mittlere Spanungsdicke", "mm", "2/phi_s*f_z*sin(kappa)*a_e/D"), KC, S("F_c", "Schnittkraft je Schneide", "N", "b*h*k_c*K"),
                   S("z_e", "Schneiden im Eingriff", "", "z*phi_s/(2*pi)"), S("F_ges", "Schnittkraft gesamt", "N", "F_c*max(1; z_e)"), S("n", "Drehzahl", "1/min", "v_c/(pi*D)"), S("P_c", "Schnittleistung", "kW", "z_e*F_c*v_c")], nachweise=[]),
    dict(id="bohren", name="Schnittkraft beim Bohren", gruppe="Zerspanung und Stoß", skizze="bohren", quelle=KQ + "; Verhältnis der Vorschubkraft ist ein Schätzwert, ungeprüft", auswahl=[SCHNITT], last=dict(kraft="F_f", drehzahl="n", zaehne="z"),
         text="Bohren ins Volle mit zwei Schneiden. Für Vorrichtungen zählen die Vorschubkraft und das Drehmoment.",
         eingaben=[*EIGEN_KC, E("D", "Bohrerdurchmesser", "mm", 12), E("f", "Vorschub je Umdrehung", "mm", 0.2), E("sigma", "Spitzenwinkel", "°", 118), E("K", "Zuschlag für Verschleiß", "", 1.5), E("k_f", "Vorschubkraft zu Schnittkraft beider Schneiden", "", 0.6), E("v_c", "Schnittgeschwindigkeit", "m/min", 25), E("z", "Schneiden", "", 2)],
         schritte=[S("b", "Spanungsbreite", "mm", "D/(2*sin(sigma/2))"), S("h", "Spanungsdicke", "mm", "f/z*sin(sigma/2)"), KC, S("F_c", "Schnittkraft je Schneide", "N", "b*h*k_c*K"), S("F_f", "Vorschubkraft", "N", "k_f*z*F_c"), S("M", "Drehmoment", "Nm", "z*F_c*D/4"), S("n", "Drehzahl", "1/min", "v_c/(pi*D)")], nachweise=[]),
    dict(id="fall", name="Stoß: fallende Masse", gruppe="Zerspanung und Stoß", skizze="fallstoss", quelle="Energieerhaltung, Masse des Teils vernachlässigt", last=dict(kraft="F_max", stoss="t_s"),
         text="Größte Kraft, wenn eine Masse auf ein federndes Teil fällt. Die Steifigkeit ist Kraft durch Verschiebung aus der Statik. Sie sollte die ganze Umgebung einschließen, sonst wird die Kraft zu groß.",
         eingaben=[E("m", "Masse", "kg", 5), E("h", "Fallhöhe", "mm", 20), E("c", "Steifigkeit des Teils", "N/mm", 5000)],
         schritte=[S("G", "Gewichtskraft", "N", "m*9,81*e_g"), S("F_max", "Größte Stoßkraft", "N", "G+wurzel(G^2+2*G*h*c)"), S("x", "Vielfaches des Gewichts", "", "F_max/G"), S("s", "Einfederung", "mm", "F_max/c"), S("t_s", "Stoßdauer, ungefähr", "ms", "pi*wurzel(m/c)")], nachweise=[]),
    dict(id="aufprall", name="Stoß: Aufprall mit Geschwindigkeit", gruppe="Zerspanung und Stoß", skizze="aufprall", quelle="Energieerhaltung, Masse des Teils vernachlässigt", last=dict(kraft="F_max", stoss="t_s"),
         text="Zum Beispiel ein Schlitten, der gegen einen Anschlag fährt. Steifigkeit von Teil und Puffer zusammen einsetzen.",
         eingaben=[E("m", "Bewegte Masse", "kg", 20), E("v", "Geschwindigkeit", "m/s", 0.5), E("c", "Steifigkeit", "N/mm", 5000)],
         schritte=[S("W", "Bewegungsenergie", "J", "m*v^2/2"), S("F_max", "Größte Stoßkraft", "N", "v*wurzel(m*c)"), S("s", "Einfederung", "mm", "F_max/c"), S("t_s", "Stoßdauer", "ms", "pi*wurzel(m/c)")], nachweise=[]),
]

VORLAGEN = {v["id"]: v for v in V}
