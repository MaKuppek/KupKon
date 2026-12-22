"""Ergänzt app/static/en.json um neue englische Texte. Aufruf: python werkzeuge/uebersetzen.py

Deutsch ist die Quelle. Feste Texte schreibt man mit echten Zahlen, das Werkzeug macht daraus {0}, {1} ... wie i18n.js.
Muster mit {*} bleiben, wie sie sind; dort stehen Zahlen wörtlich. Vorhandene Einträge werden nicht überschrieben,
außer sie stehen in NEU anders drin. Die Datei bleibt alphabetisch sortiert.
"""
import json
import re
import sys
from pathlib import Path

ZAHL = re.compile(r"\d{1,3}(?:[.\u202f]\d{3}(?!\d))+(?:,\d+)?|\d+(?:,\d+)?")
ZIEL = Path(__file__).parents[1] / "app" / "static" / "en.json"

NEU = {
    # ---- Große STEP-Baugruppen
    "Richtwerte nach üblichen Normtabellen, ungeprüft; Zugfestigkeit nach Norm": "Guide values from common standard tables, unchecked; tensile strength per standard",
    "Richtwerte nach üblichen Normtabellen, ungeprüft; Zustand {*}; Zugfestigkeit nach Norm": "Guide values from common standard tables, unchecked; condition {*}; tensile strength per standard",
    "KupKon beenden": "Quit KupKon", "KupKon beenden?": "Quit KupKon?",
    "Deine Daten sind gespeichert. Zum Weiterarbeiten startest du KupKon einfach wieder.": "Your data is saved. To continue, just start KupKon again.",
    "KupKon ist beendet. Du kannst dieses Fenster schließen.": "KupKon has been closed. You can close this window.",
    "Nur in der AppImage-Version.": "Only in the AppImage version.",
    "Es läuft noch eine Rechnung oder ein Einlesen. Warte, bis sie fertig ist, oder brich sie ab.": "A calculation or import is still running. Wait until it is finished or cancel it.",
    "Das Original bleibt erhalten.": "The original is kept.",
    "Teile werden erkannt": "Recognising parts", "Gesamtansicht wird zusammengesetzt": "Assembling the overall view", "Gesamtansicht": "Overall view",
    "Klick im Modell auf ein Teil, um es auszuwählen und zu öffnen.": "Click a part in the model to select and open it.",
    "{*} verschiedene Teile, {*} Stück. Nur zum Anschauen; gerechnet wird je Teil.": "{*} different parts, {*} pieces. For viewing only; calculations are done per part.",
    "Teil öffnen": "Open part", "Auswahl aufheben": "Clear selection", "Ohne Modell.": "Without model.", "· 1 Stück": "· 1 pcs.", "Teil {*} von {*}: {*}": "Part {*} of {*}: {*}",
    "Baugruppe mit 12 Teilen aus 47 Körpern angelegt.": "Assembly with 12 parts from 47 bodies created.",
    "Baugruppe mit {*} Teilen aus {*} Körpern angelegt. Ohne Modell, weil nicht vernetzbar: {*}.": "Assembly with {*} parts from {*} bodies created. Without model because it cannot be meshed: {*}.",
    "Gesamtgewicht mindestens {*} kg; {*} Teile ohne Modell oder Werkstoff sind nicht mitgezählt.": "Total weight at least {*} kg; {*} parts without model or material are not counted.",
    "Die {*} aus der Datei eingelesenen Teile werden mit gelöscht. Modell, Lasten, Ergebnis und alle Berechnungen dieser Konstruktion gehen verloren. Historie und Berichte in der Ablage bleiben.":
        "The {*} parts read from the file are deleted as well. Model, loads, result and all calculations of this design are lost. History and reports in the storage folder remain.",
    "Das Einlesen hat länger als 30 Minuten gedauert und wurde abgebrochen. Die Datei ist zu groß oder zu verwickelt.": "Reading took longer than 30 minutes and was cancelled. The file is too large or too complex.",
    "aus Datei {*}: {*} Teile aus {*} Körpern": "from file {*}: {*} parts from {*} bodies",
    "aus Datei {*}: {*} Teile aus {*} Körpern, {*} ohne Modell": "from file {*}: {*} parts from {*} bodies, {*} without model",
    "mit {*} eingelesenen Teilen": "with {*} imported parts", "mit {*} Berechnungen, mit {*} eingelesenen Teilen": "with {*} calculations, with {*} imported parts",
    # ---- DFMEA: Seite
    "DFMEA": "DFMEA",
    "Öffne zuerst eine Konstruktion.": "Open a design first.",
    "Die App leitet die Zeilen aus deinen Rechnungen ab und schlägt Bewertungen vor.": "The app derives the rows from your calculations and suggests ratings.",
    "Kursiv heißt Vorschlag.": "Italics mean suggestion.",
    "Die Bedeutung (B) hängt von der Folge in deiner Maschine ab, die musst du selbst bewerten. Aufgabenpriorität nach AIAG-VDA.": "The severity (S) depends on the effect in your machine, you have to rate it yourself. Action priority according to AIAG-VDA.",
    "Zeilen der einzelnen Teile stehen mit ihrem Namen davor. Ändern kannst du sie im jeweiligen Teil, ein Klick auf den Namen öffnet es.": "Rows of the individual parts start with their name. You change them in the part itself, a click on the name opens it.",
    "Hohe Priorität": "High priority", "Mittlere Priorität": "Medium priority", "Niedrige Priorität": "Low priority",
    "Bedeutung noch nicht bewertet": "Severity not rated yet", "Besondere Merkmale": "Special characteristics", "Zeilen": "Rows",
    "Funktion der Konstruktion": "Function of the design", "Wozu dient das Teil?": "What is the part for?", "Team": "Team", "Wer hat bewertet?": "Who rated it?",
    "Verantwortlich": "Responsible", "Risikoanalyse": "Risk analysis", "+ Eigene Zeile": "+ Own row", "+ Eigenes Merkmal": "+ Own characteristic",
    "AP": "AP", "Element und Fehlerart": "Element and failure mode", "Fehlerfolge, Bedeutung B": "Failure effect, severity S", "Fehlerursache": "Failure cause",
    "Vermeidung, Auftreten A": "Prevention, occurrence O", "Entdeckung E": "Detection D", "Maßnahme": "Action",
    "Fehlerfolge": "Failure effect", "Vermeidung": "Prevention", "Entdeckung": "Detection", "Element": "Element", "Fehlerart": "Failure mode",
    "Bedeutung": "Severity", "Auftreten": "Occurrence", "Wer": "Who", "Bis wann": "Due date", "Zeile entfernen": "Remove row", "Zeile entfernen?": "Remove row?",
    "Die eigene Zeile mit ihren Bewertungen geht verloren.": "The own row with its ratings will be lost.", "Entfernen": "Remove",
    "vorläufig": "provisional", "{*} (Vorschlag)": "{*} (suggestion)", "kein (Vorschlag)": "none (suggestion)",
    "Hohe Priorität: Maßnahme nötig oder begründen": "High priority: action needed or justify", "Mittlere Priorität: Maßnahme sollte festgelegt werden": "Medium priority: an action should be defined",
    "Niedrige Priorität": "Low priority",
    "Noch keine Zeilen. Rechne die Statik oder lege im Rechner eine Berechnung mit Nachweis an, dann füllt sich die Tabelle von selbst.": "No rows yet. Calculate the statics or create a calculation with a check in the calculator, then the table fills itself.",
    "Maße und Werte, die einen kritischen Nachweis bestimmen. Vorschlag: CC bei Bedeutung 9 bis 10, SC bei Bedeutung 5 bis 8 und Auftreten ab 4. Auf der Zeichnung kennzeichnen und in der Prüfung erfassen.":
        "Dimensions and values that govern a critical check. Suggestion: CC for severity 9 to 10, SC for severity 5 to 8 and occurrence from 4. Mark them on the drawing and record them in the inspection.",
    "Merkmal": "Characteristic", "Jetzt": "Now", "Grenze": "Limit", "Klasse": "Class", "Wert": "Value", "Merkmal entfernen": "Remove characteristic",
    "CC, kritisch": "CC, critical", "SC, signifikant": "SC, significant", "kein besonderes Merkmal": "no special characteristic", "Noch keine.": "None yet.",
    "Annahmen, die gelten müssen": "Assumptions that must hold",
    "Lasten mit starkem Einfluss. Wird eine davon im Betrieb überschritten, gilt die Bewertung nicht mehr.": "Loads with a strong influence. If one of them is exceeded in operation, the rating no longer applies.",
    "So schlägt die App vor": "How the app suggests",
    "Auftreten (A)": "Occurrence (O)", "Entdeckung (E)": "Detection (D)", "Ursachen": "Causes",
    "aus der Auslastung: über 150 % 10, über 100 % 9, über 90 % 6, über 70 % 4, über 50 % 3, sonst 2. Nicht nachgewiesen 8. Je einen Punkt mehr für Richtwerte beim Werkstoff, ein Modell aus Scan oder Foto und netzabhängige Spannung. Ohne Versuch nie besser als 2.":
        "from the utilization: above 150 % 10, above 100 % 9, above 90 % 6, above 70 % 4, above 50 % 3, otherwise 2. Not verified 8. One point more each for guide values of the material, a model from a scan or photo and mesh-dependent stress. Never better than 2 without a test.",
    "aus der Nachweisart: Formel nach Norm oder FEM mit zwei Netzen 5, eigenes Rechenblatt oder netzabhängige FEM 6, nicht bewertbare Ecke 8, nicht gerechnet 9. Mit einem Versuch am Bauteil trag einen kleineren Wert selbst ein.":
        "from the type of verification: formula according to a standard or FEM with two meshes 5, own worksheet or mesh-dependent FEM 6, corner that cannot be rated 8, not calculated 9. With a test on the part, enter a smaller value yourself.",
    ": die Eingaben, auf die der Nachweis am stärksten reagiert. Bei Maßen steht die Grenze dabei, ab der der Nachweis nicht mehr erfüllt ist.": ": the inputs the check reacts to most strongly. For dimensions, the limit beyond which the check is no longer met is given.",
    "Vorschlag": "Suggestion", "Bewertet": "Rated", "ja": "yes",
    # ---- DFMEA: Inhalte vom Server
    "Ausknicken": "Buckling", "Bauteil knickt plötzlich aus, Last fällt herab oder Funktion fällt aus": "Part buckles suddenly, load falls or function fails",
    "Ermüdungsbruch": "Fatigue fracture", "Bruch ohne Vorwarnung nach vielen Lastwechseln": "Fracture without warning after many load cycles",
    "Anschlagmittel überlastet": "Lifting gear overloaded", "Last kann abstürzen": "Load can fall",
    "Strang zu flach, Kraft steigt": "Leg too flat, force increases", "Anschlagmittel überlastet, Last kann abstürzen": "Lifting gear overloaded, load can fall",
    "Abscheren": "Shearing off", "Verbindung trennt sich, Funktion fällt aus": "Joint separates, function fails",
    "Gewinde reißt aus": "Thread strips", "Verbindung löst sich, Teil fällt ab": "Joint comes loose, part falls off",
    "Schraube überlastet, reißt": "Bolt overloaded, breaks", "Verbindung rutscht oder klafft": "Joint slips or opens",
    "Teil verschiebt sich, Schraube lockert sich": "Part shifts, bolt loosens", "Verbindung rutscht durch": "Joint slips",
    "Drehmoment wird nicht übertragen, Funktion fällt aus": "Torque is not transmitted, function fails",
    "Werkstück rutscht in der Spannung": "Workpiece slips in the clamping", "Werkstück löst sich, Ausschuss oder Gefahr an der Maschine": "Workpiece comes loose, scrap or danger at the machine",
    "Gewinde dreht unter Last zurück": "Thread turns back under load", "Spindel oder Last bewegt sich ungewollt": "Spindle or load moves unintentionally",
    "Lager fällt vorzeitig aus": "Bearing fails early", "Laufgeräusch, Spiel, Stillstand": "Running noise, play, standstill",
    "Feder setzt auf Block": "Spring goes solid", "Federkraft fehlt, Feder bricht": "Spring force missing, spring breaks",
    "Zu große Durchbiegung": "Excessive deflection", "Maß- oder Formabweichung, Funktion eingeschränkt": "Dimensional or form deviation, function impaired",
    "Zu große Verdrehung": "Excessive twist", "Winkelfehler, Funktion eingeschränkt": "Angular error, function impaired",
    "Zu große Verschiebung": "Excessive displacement", "Eindrücken oder Verschleiß an der Kontaktfläche": "Indentation or wear at the contact face",
    "Spiel, Lageabweichung, Fressen": "Play, position deviation, seizing", "Bohrung weitet sich auf": "Hole widens",
    "Spiel in der Verbindung, Lageabweichung": "Play in the joint, position deviation", "Riss in der Schweißnaht": "Crack in the weld",
    "Verbindung versagt, Teil löst sich": "Joint fails, part comes loose", "Bleibende Verformung, danach Bruch": "Permanent deformation, then fracture",
    "Teil verbiegt sich oder bricht, Funktion fällt aus": "Part bends or breaks, function fails", "Bruch": "Fracture", "Teil bricht ohne Vorwarnung": "Part breaks without warning",
    "Nachweis „{*}“ nicht erfüllt": "Check “{*}” not met", "Funktion eingeschränkt": "Function impaired",
    "Auslastung 100 %, nicht nachgewiesen.": "Utilization 100 %, not verified.",
    "Auslastung 139 %, weit über der Grenze.": "Utilization 139 %, far above the limit.", "Auslastung 139 %, über der Grenze.": "Utilization 139 %, above the limit.",
    "Auslastung 95 %, knapp unter der Grenze.": "Utilization 95 %, just below the limit.", "Auslastung 80 %, mit Reserve.": "Utilization 80 %, with reserve.",
    "Auslastung 60 %, mit guter Reserve.": "Utilization 60 %, with good reserve.", "Auslastung 20 %, mit großer Reserve.": "Utilization 20 %, with large reserve.",
    "Nicht nachgewiesen.": "Not verified.", "Werkstoffwerte sind ungeprüfte Richtwerte.": "Material values are unchecked guide values.",
    "Modell aus Scan oder Foto, Maße unsicher.": "Model from a scan or photo, dimensions uncertain.", "Spannung noch netzabhängig.": "Stress still mesh-dependent.",
    "Frequenz am Rand des geprüften Bereichs.": "Frequency at the edge of the checked range.", "Spannung an der Ecke nicht bewertbar.": "Stress at the corner cannot be rated.",
    "Vorschlag aus der Fehlerart.": "Suggestion from the failure mode.",
    "Die Bedeutung hängt von der Folge in deiner Maschine ab, bitte selbst bewerten.": "The severity depends on the effect in your machine, please rate it yourself.",
    "{*} zu klein ({*})": "{*} too small ({*})", "{*} zu groß ({*})": "{*} too large ({*})", "{*} höher als angenommen ({*})": "{*} higher than assumed ({*})",
    "{*} des Werkstoffs geringer als angenommen": "{*} of the material lower than assumed",
    "Annahmen der Berechnung treffen nicht zu": "Assumptions of the calculation do not apply",
    "Nachweis „{*}“": "Check “{*}”", "Nachweis „{*}“ mit Soll-Sicherheit {*}": "Check “{*}” with target safety factor {*}",
    "Auslegung mit Soll-Sicherheit {*} gegen Streckgrenze, Werkstoff {*}": "Design with target safety factor {*} against yield strength, material {*}",
    "Auslegung mit Soll-Sicherheit {*} gegen Zugfestigkeit, Werkstoff {*}": "Design with target safety factor {*} against tensile strength, material {*}",
    "Abstand der Eigenfrequenzen zur Anregung": "Distance of the natural frequencies from the excitation",
    "Dauerfestigkeit mit Soll-Sicherheit {*}, Rauheit Rz {*} µm": "Fatigue strength with target safety factor {*}, roughness Rz {*} µm",
    "FEM-Rechnung mit zwei Netzen": "FEM calculation with two meshes", "FEM kann scharfe Ecken nicht bewerten": "FEM cannot rate sharp corners",
    "Modalanalyse mit FEM": "Modal analysis with FEM", "FEM, zeitabhängige Rechnung": "FEM, time-dependent calculation",
    "FEM mit Dauerfestigkeitsbewertung": "FEM with fatigue assessment", "Noch keine gültige Rechnung": "No valid calculation yet", "Nicht gerechnet": "Not calculated",
    "Eigenes Rechenblatt": "Own worksheet", "Eigene Formel": "Custom formula", "Rechnerischer Nachweis": "Verification by calculation",
    "Rechnerischer Nachweis nach Formel": "Verification by calculation with a formula", "Berechnung unvollständig": "Calculation incomplete",
    "FEM mit Kontrolle durch ein zweites Netz, Abweichung {*} %.": "FEM checked with a second mesh, deviation {*} %.",
    "FEM mit Kontrolle durch ein zweites Netz, Abweichung {*} %. Noch netzabhängig, deshalb schlechter.": "FEM checked with a second mesh, deviation {*} %. Still mesh-dependent, therefore worse.",
    "Die Spannung an einer scharfen Ecke hängt nur vom Netz ab.": "The stress at a sharp corner depends only on the mesh.",
    "Eigenfrequenzen aus der FEM-Modalanalyse.": "Natural frequencies from the FEM modal analysis.", "Spitzenwert aus der FEM-Schwingungsrechnung.": "Peak value from the FEM vibration calculation.",
    "Rechnerische Dauerfestigkeit, ohne Versuch.": "Calculated fatigue strength, without a test.", "Ergebnis fehlt oder ist veraltet.": "Result missing or outdated.",
    "Dafür gibt es noch keine Rechnung.": "There is no calculation for this yet.", "Eigene Rechnung, Formeln nicht von einer Norm geprüft.": "Own calculation, formulas not checked by a standard.",
    "Eigene Formel, nicht von einer Norm geprüft.": "Custom formula, not checked by a standard.", "Nachweis mit bekannter Formel.": "Check with a known formula.",
    "Für diesen Nachweis gibt es noch kein Ergebnis.": "There is no result for this check yet.",
    "Teil, Statik am Modell": "Part, statics on the model", "Teil, Dynamik": "Part, dynamics", "Teil, {*}": "Part, {*}", "Konstruktion": "Design",
    "Lasten aufnehmen und weiterleiten": "Take up and transmit loads", "Lage halten, höchstens {*} mm Verschiebung": "Hold position, at most {*} mm displacement",
    "Ruhig laufen, nicht mitschwingen": "Run smoothly, do not resonate", "Schwingung oder Stoß aushalten": "Withstand vibration or impact",
    "Wechsellast dauerhaft ertragen": "Endure alternating load permanently", "Vollständig nachgewiesen": "Fully verified",
    "Resonanz: {*}": "Resonance: {*}", "Starke Schwingung, Lärm, Maßabweichung, Ermüdung": "Strong vibration, noise, dimensional deviation, fatigue",
    "Eigenfrequenz {*} Hz nahe der Anregung {*} Hz": "Natural frequency {*} Hz close to the excitation {*} Hz",
    "Bruch oder bleibende Verformung beim Stoß": "Fracture or permanent deformation on impact", "Bleibende Verformung durch Schwingung": "Permanent deformation due to vibration",
    "Teil verbiegt sich oder bricht": "Part bends or breaks", "höchste Spannung": "highest stress", "höchste Wechselspannung": "highest alternating stress",
    "Versagen nicht ausgeschlossen": "Failure not excluded", "Teil verformt sich oder bricht": "Part deforms or breaks",
    "Verbindung oder Nachweis fehlt": "Joint or check missing", "Versagen an nicht gerechneter Stelle": "Failure at a location that was not calculated",
    "Anriss an scharfer Innenecke": "Crack initiation at a sharp inner corner", "Riss wächst, Teil bricht": "Crack grows, part breaks",
    "Scharfe Innenecke ohne Radius im Modell": "Sharp inner corner without radius in the model",
    "Scharfe Innenecke ohne Radius im Modell (Ecke {*})": "Sharp inner corner without radius in the model (corner {*})", "Steifigkeit zu gering ({*})": "Stiffness too low ({*})",
    "{*}, Stelle {*} (Zug)": "{*}, location {*} (tension)", "{*}, Stelle {*} (Druck)": "{*}, location {*} (compression)",
    "Echten Radius einzeichnen und neu rechnen.": "Draw the real radius and recalculate.", "Steifer bauen oder Masse ändern, damit die Eigenfrequenz wegrückt.": "Build stiffer or change the mass so that the natural frequency moves away.",
    "Neu berechnen.": "Recalculate.", "Fehlende Berechnung anlegen.": "Create the missing calculation.",
    "Wandstärke an Stelle {*}": "Wall thickness at location {*}", "mindestens {*}": "at least {*}", "höchstens {*}": "at most {*}", "genau {*}": "exactly {*}",
    "nicht kleiner als gezeichnet": "not smaller than drawn", "Lage und Randabstand wie gezeichnet": "Position and edge distance as drawn", "{*}, Stelle {*}": "{*}, location {*}",
    "Werkstoff {*}": "Material {*}", "Streckgrenze {*} MPa": "Yield strength {*} MPa", "Zugfestigkeit {*} MPa": "Tensile strength {*} MPa",
    "mit Zeugnis 3.1 nach EN 10204 belegen": "prove with inspection certificate 3.1 to EN 10204",
    "Oberflächenrauheit an der Stelle höchster Wechselspannung": "Surface roughness at the location of the highest alternating stress",
    "Rz {*} µm": "Rz {*} µm", "höchstens Rz {*} µm": "at most Rz {*} µm", "wie berechnet": "as calculated", "Annahme, im Betrieb nicht überschreiten": "Assumption, do not exceed in operation",
    # ---- DFMEA im Bericht
    "Funktion": "Function", "Aufgabenpriorität": "Action priority", "{*} hoch, {*} mittel, {*} niedrig": "{*} high, {*} medium, {*} low",
    "Noch nicht bewertet": "Not rated yet", "Bedeutung in {*} Zeilen nur vorgeschlagen": "Severity only suggested in {*} rows",
    "Element, Fehlerart": "Element, failure mode",
    "* Bedeutung nur vorgeschlagen, AP vorläufig. Aufgabenpriorität nach AIAG-VDA-Handbuch 2019.": "* Severity only suggested, AP provisional. Action priority according to the AIAG-VDA handbook 2019.",
    "Teile der Baugruppe": "Parts of the assembly", "Anzahl": "Quantity", "Stand": "Status", "Maßgebend": "Governing", "Gewicht": "Weight",
    "Gesamtgewicht {*} kg": "Total weight {*} kg", "Die Baugruppe hat noch keine Teile.": "The assembly has no parts yet.",
    "Körper und Fugen": "Bodies and joints", "Vorspannkraft": "Preload", "Fuge": "Joint", "Verbindung": "Connection", "Fest verbunden": "Firmly connected",
    "Kontakt, Reibwert {*}": "Contact, friction coefficient {*}",
    "Gerechnet wird mit elastischem Werkstoff und kleinen Verformungen. Fugen mit Kontakt können abheben und bis zur Reibgrenze rutschen, alle übrigen Körper gelten als fest verbunden.":
        "Calculated with elastic material and small deformations. Joints with contact can lift off and slip up to the friction limit, all other bodies count as firmly connected.",
    "Lager halten auch auf Zug und geben nicht nach. Abheben und Reibung an den Lagern sind nicht berücksichtigt.": "Supports also hold in tension and do not give. Lift-off and friction at the supports are not considered.",
    # ---- Baugruppe
    "Baugruppe": "Assembly", "Neue Baugruppe": "New assembly", "BG": "AS",
    "Eine Baugruppe fasst mehrere Konstruktionen zusammen: gemeinsames Urteil, DFMEA und Gewicht, dazu Rechnungen für die Verbindungen.": "An assembly combines several designs: common verdict, DFMEA and weight, plus calculations for the joints.",
    "Gehört zu {*}": "Belongs to {*}", "Gehört zu": "Belongs to", "und": "and", "Teile der Baugruppe": "Parts of the assembly", "Noch keine Teile.": "No parts yet.", "+ Teil hinzufügen": "+ Add part", "Teil hinzufügen": "Add part",
    "{*} (Baugruppe)": "{*} (assembly)", "Lege weitere Konstruktionen an, um sie hier aufzunehmen.": "Create more designs to add them here.",
    "Gesamtgewicht: nicht alle Teile haben ein Modell mit Werkstoff.": "Total weight: not all parts have a model with a material.",
    "Anzahl von {*}": "Quantity of {*}", "{*} aus der Baugruppe nehmen": "Remove {*} from the assembly", "Werkstoff für Verbindungen": "Material for joints",
    "Baugruppe aus 1 Teil, ohne eigenes 3D-Modell.": "Assembly of 1 part, without its own 3D model.", "Baugruppe aus 2 Teilen, ohne eigenes 3D-Modell.": "Assembly of 2 parts, without its own 3D model.",
    "Die Anzahl muss eine ganze Zahl ab 1 sein.": "The quantity must be a whole number from 1.",
    "Die Baugruppe hat noch keine Teile. Füge links die Konstruktionen hinzu, aus denen sie besteht.": "The assembly has no parts yet. Add the designs it consists of on the left.",
    "Verbindungen zwischen den Teilen, etwa Schrauben, Bolzen oder Schweißnähte, rechnest du im Rechner direkt in der Baugruppe.": "Joints between the parts, such as bolts, pins or welds, are calculated in the calculator directly in the assembly.",
    "In diesem Teil ist noch etwas offen": "Something is still open in this part", "Noch nichts gerechnet": "Nothing calculated yet",
    "Baugruppen sind zu tief verschachtelt.": "Assemblies are nested too deeply.", "Nur eine Baugruppe hat Teile.": "Only an assembly has parts.",
    "„{*}“ enthält diese Baugruppe schon selbst, das gäbe einen Kreis.": "“{*}” already contains this assembly itself, that would be a loop.",
    "{*} entfernt, weil gelöscht": "{*} removed because deleted", "Teile: {*}": "Parts: {*}", "{*} dazu": "{*} added", "{*} entfernt": "{*} removed",
    # ---- Körper und Fugen
    "Körper und Fugen": "Bodies and joints",
    "Werkstoff je Körper, leer heißt: wie die Konstruktion. Ein Klick auf den Namen zeigt den Körper im Modell.": "Material per body, empty means: as the design. A click on the name shows the body in the model.",
    "Werkstoff von {*}": "Material of {*}", "Wo zwei Körper aneinanderliegen:": "Where two bodies touch:", "{*} und {*}, {*} cm²": "{*} and {*}, {*} cm²",
    "Kontakt mit Reibung": "Contact with friction", "Kontakt": "Contact", "Name": "Name", "Reibwert": "Friction coefficient",
    "Schrauben: Kopfauflage und Mutter als Kontakt, das Gewinde fest verbunden, Vorspannkraft am Körper der Schraube eintragen. Sie wird zuerst aufgebracht, danach die Lasten.":
        "Bolts: head bearing and nut as contact, the thread firmly connected, enter the preload at the body of the bolt. It is applied first, then the loads.",
    "Fest verbunden heißt geschweißt, geklebt oder satt verspannt. Kontakt: Die Körper können abheben und bis zur Reibgrenze rutschen. Das rechnet in Schritten und dauert deutlich länger. Typische Reibwerte: Stahl auf Stahl trocken 0,15, geölt 0,1.":
        "Firmly connected means welded, glued or tightly clamped. Contact: the bodies can lift off and slip up to the friction limit. This is calculated in steps and takes considerably longer. Typical friction coefficients: steel on steel dry 0.15, oiled 0.1.",
    "Dieses Modell wurde vor der Baugruppenrechnung geladen. Lade die Datei noch einmal, dann kannst du je Körper einen Werkstoff und je Fuge die Verbindung wählen.":
        "This model was loaded before the assembly calculation existed. Load the file again, then you can choose a material per body and the connection per joint.",
    "2 Körper gefunden. Werkstoff je Körper und die Verbindung an den Fugen stellst du unter Statik ein.": "2 bodies found. You set the material per body and the connection at the joints under Statics.",
    "2 Körper gefunden. Sie werden wie ein Stück aus demselben Werkstoff gerechnet, also fest verbunden.": "2 bodies found. They are calculated as one piece of the same material, i.e. firmly connected.",
    "Vorspannkraft in N": "Preload in N", "keine": "none", "Vorspannkraft von {*} in N": "Preload of {*} in N",
    "Die Vorspannkraft muss größer als 0 sein.": "The preload must be greater than 0.", "Der Reibwert muss zwischen 0,05 und 0,8 liegen.": "The friction coefficient must be between 0.05 and 0.8.",
    "Fugen": "Joints", "mit Kontakt gerechnet": "calculated with contact", "Schrauben": "Bolts", "vorgespannt": "preloaded",
    "{*}, mit Kontakt": "{*}, with contact", "{*}, mit Vorspannung": "{*}, with preload",
    "Körper {*}": "Body {*}",
    "Die Dynamik rechnet Baugruppen bisher nur fest verbunden, ohne Vorspannung und aus einem Werkstoff. Stell dafür unter Statik alle Körper auf den Werkstoff der Konstruktion, alle Fugen auf fest und nimm die Vorspannkräfte heraus.":
        "So far the dynamics calculates assemblies only firmly connected, without preload and of one material. For that, set all bodies under Statics to the material of the design, all joints to fixed and remove the preloads.",
    "{*}: Den Werkstoff {*} gibt es nicht oder ihm fehlen Kennwerte.": "{*}: The material {*} does not exist or lacks values.",
    "{*}: Für {*} sind bei {*} mm Dicke keine Kennwerte hinterlegt.": "{*}: For {*} there are no values stored at {*} mm thickness.",
    "{*} hat keinen runden Schaft. Vorspannen lässt sich nur eine Schraube oder ein Bolzen.": "{*} has no round shank. Only a bolt or pin can be preloaded.",
    "Die Kontaktrechnung findet kein Gleichgewicht. Meist hält etwas nur über einen Kontakt ohne Reibung oder klafft ganz auf. Setze die Fuge auf fest verbunden oder ergänze ein Lager.":
        "The contact calculation finds no equilibrium. Usually something is held only by a contact without friction or opens completely. Set the joint to firmly connected or add a support.",
    "Die Kontrolle des Kräftegleichgewichts an den Kontaktfugen ist fehlgeschlagen. Wähle eine feinere Stufe oder setze die Fuge auf fest verbunden.":
        "The force equilibrium check at the contact joints failed. Choose a finer level or set the joint to firmly connected.",
    "Die Fuge zwischen zwei Körpern ließ sich nicht zuordnen. Rechne die Fuge als fest verbunden.": "The joint between two bodies could not be assigned. Calculate the joint as firmly connected.",
    "Die Schraube ließ sich in der Mitte des Schafts nicht trennen. Prüfe, ob der richtige Körper gewählt ist.": "The bolt could not be split in the middle of the shank. Check that the right body is selected.",
    # ---- DFMEA, einfache Liste
    "Neue Zeile": "New row", "vorläufig, die Bedeutung ist noch nicht bewertet": "provisional, the severity has not been rated yet", "Zuklappen": "Collapse", "Details": "Details",
    "Ändern im Teil": "Change it in the part", "Zeile entfernen": "Remove row", "Ohne Priorität": "No priority", "Anzeigen": "Show", "Ausblenden": "Hide",
    "Fehler und Ursache": "Failure and cause", "Bedeutung B": "Severity S", "Bedeutung S": "Severity S", "B, A": "S, O",
    "{*} hoch": "{*} high", "{*} mittel": "{*} medium", "{*} niedrig": "{*} low", "{*} noch zu bewerten": "{*} still to rate", "✓ alles bewertet": "✓ all rated", "{*} besondere Merkmale": "{*} special characteristics",
    "hoch": "high", "mittel": "medium", "niedrig": "low", "noch zu bewerten": "still to rate", "besondere Merkmale": "special characteristics",
    "Die App findet die Fehler in deinen Rechnungen und schlägt Bewertungen vor (kursiv). Du wählst je Zeile nur die": "The app finds the failures in your calculations and suggests ratings (italics). Per row you only choose the",
    "von 1 bis 10. Ein Klick auf eine Zeile zeigt Folge, Ursache und Maßnahme.": "from 1 to 10. A click on a row shows effect, cause and action.",
    "Zeilen der Teile stehen mit ihrem Namen davor und werden im Teil bewertet.": "Rows of the parts start with their name and are rated in the part.",
    "Noch keine Zeilen. Rechne die Statik oder lege im Rechner eine Berechnung mit Nachweis an, dann füllt sich die Liste von selbst.": "No rows yet. Calculate the statics or create a calculation with a check in the calculator, then the list fills itself.",
    "Auf der Zeichnung kennzeichnen und in der Prüfung erfassen.": "Mark them on the drawing and record them in the inspection.",
    "Angaben zur DFMEA": "DFMEA details", "Angaben zur DFMEA:": "DFMEA details:",
    "Besondere Merkmale: Vorschlag CC bei Bedeutung 9 bis 10, SC bei Bedeutung 5 bis 8 und Auftreten ab 4. Aufgabenpriorität nach AIAG-VDA.": "Special characteristics: suggestion CC for severity 9 to 10, SC for severity 5 to 8 and occurrence from 4. Action priority according to AIAG-VDA.",
    "Auslastung {*} %": "Utilization {*} %",
    # ---- Administration
    "Baugruppen": "Assemblies",
}


def schluessel(de, en):
    """Feste Texte: Zahlen in beiden Sprachen durch {0}, {1} ... ersetzen, in derselben Reihenfolge."""
    if "{*}" in de:
        return de, en
    zd = ZAHL.findall(de)
    for muster in (re.compile(r"\d+(?:[.,]\d+)*"), ZAHL):  # englische Zahl, sonst wie im Deutschen zerlegt (3.1 nach EN 10204)
        if len(muster.findall(en)) == len(zd):
            break
    else:
        sys.exit(f"Zahlen passen nicht zusammen: {de!r} / {en!r}")
    i = iter(range(len(zd)))
    de = ZAHL.sub(lambda m: f"{{{next(i)}}}", de)
    i = iter(range(len(zd)))
    return de, muster.sub(lambda m: f"{{{next(i)}}}", en)


def main():
    alt = json.loads(ZIEL.read_text())
    neu, geaendert = dict(alt), 0
    for de, en in NEU.items():
        k, v = schluessel(de, en)
        if k in alt and alt[k] != v:
            print(f"bleibt wie vorhanden: {k!r} -> {alt[k]!r} (hier: {v!r})")
            continue
        if neu.get(k) != v:
            geaendert += 1
            neu[k] = v
    ZIEL.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(neu.items())) + "\n}\n")
    print(f"{len(neu)} Einträge, {geaendert} neu oder geändert")


if __name__ == "__main__":
    main()
