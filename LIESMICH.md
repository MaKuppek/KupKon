# KupKon

Lokale Web-App zur Festigkeitsberechnung. Teil als STEP laden, Lager und Lasten setzen, Schwachstellen farbig sehen. Fertig sind Stufe 1 (Statik), Stufe 2 (Rechner und Gesamturteil), Stufe 3 (Scan und Zeichnung), Stufe 4 (Dynamik) und Stufe 5 (Bericht, Ablage, Historie).

## Starten

```
docker compose up -d --build
```

Dann http://localhost:8106 öffnen. Beenden mit `docker compose down`. Teile und Ergebnisse bleiben im Docker-Volume `kupkon_daten`; erst `docker compose down -v` löscht sie.

## Tests

```
docker run --rm --network none -m 4g --cpus 4 kupkon python -m pytest -q -p no:cacheprovider /tests
```

`tests/test_statik.py` vergleicht mit Lehrbuchlösungen, `tests/test_rechner.py` prüft Formeln und Vorlagen gegen bekannte Werte, `tests/test_dynamik.py` prüft Schwingung, Stoß und Wechsellast gegen bekannte Lösungen, `tests/test_scan.py` prüft Scans mit Rauschen und Löchern sowie Zeichnungen gegen bekannte Körper, `tests/test_web.py` vergleicht Formel und FEM am selben Teil und prüft Abläufe und Abwehr falscher Eingaben. `tests/test_gegenpruefung.py` rechnet unabhängig nach: ein eigener C3D10-Löser mit scipy gegen CalculiX (Verschiebungen und Eigenfrequenzen) und jede Rechner-Formel in jeder Auswahl über Python mit eigener Einheitentabelle. `tests/test_ablage.py` prüft auch, dass der englische Bericht kein deutsches Wort und kein Dezimalkomma enthält. `tests/test_admin.py` prüft das Änderungsprotokoll und den Umzug der Datenbank.

## Aufbau

| Datei | Aufgabe |
|---|---|
| `app/kern.py` | Geometrie, Netz (Gmsh), Rechnung (CalculiX), Auswertung |
| `app/main.py` | Webserver, Datenbank, Start und Abbruch der Rechnungen |
| `app/beispiele.py` | selbst erzeugte Beispielteile |
| `app/bericht.py` | PDF-Bericht |
| `app/ablage.py` | Ablageordner, Vergleich zweier Stände |
| `app/dynamik.py` | Eigenfrequenzen, Erregung, Stoß, Dauerfestigkeit |
| `app/scan.py` | Scans und Netze reparieren, ausrichten, in Flächen teilen |
| `app/kontur.py` | DXF, PDF und Foto lesen, Kontur zum Körper machen |
| `app/formel.py` | Formeln mit Einheiten: lesen, rechnen, anzeigen, nach einer Größe auflösen |
| `app/vorlagen.py` | mitgelieferte Berechnungen mit Quelle |
| `app/blatt.py` | Rechenblatt: getippte Zeilen werden zu einer Vorlage, damit Rechenweg, Suche, Bericht und Urteil dieselbe Rechnung nutzen; Varianten, Diagramme, Vorlage als Blatt |
| `app/normwerkstoffe.json` | mitgelieferte Normwerkstoffe (Nummer, Kurzname, Gruppe, Mindest-Zugfestigkeit, Zustand); weitere Kennwerte aus `richtwerte.py` |
| `app/tcm_werkstoffe.json` (optional, nicht im Repo) | eigene, lokale Werkstoffliste im selben Format; ergänzt oder ersetzt Einträge der Normliste |
| `werkzeuge/appimage/` | Bau der AppImage (`bauen.sh`, Start-Skript `AppRun`) |
| `app/werkstoffe.json` | Kennwerte mit Quelle; Stufen: bis Dicke, Streckgrenze, Zugfestigkeit |
| `app/static/` | Oberfläche; `vendor/` enthält three.js 0.187.0 |
| `app/static/i18n.js`, `app/i18n.py`, `app/static/en.json` | Sprache: Deutsch ist die Quelle, die Schicht übersetzt Angezeigtes und Bericht über `en.json` (Zahlen als `{0}`, eingesetzter Text als `{*}`) |
| `app/static/admin.js` | Administration: Änderungsprotokoll mit Filter und CSV |
| `app/dfmea.py`, `app/static/dfmea.js` | DFMEA: Zeilen, Vorschläge für B/A/E, Aufgabenpriorität nach AIAG-VDA, besondere Merkmale |
| `werkzeuge/uebersetzen.py` | trägt neue englische Texte in `en.json` ein (Zahlen werden zu `{0}`) |
| `werkzeuge/testdaten.py`, `werkzeuge/oberflaeche_pruefen.py` | Prüfdaten in einer Testinstanz anlegen; Browser-Durchlauf mit Fotos, Konsolenfehlern und deutschen Resten im englischen Modus |
| `app/static/auswahl.js` | Auswahllisten im Glas-Design statt `<select>` und `<datalist>` des Browsers |

## Rechenblatt
Freie Zeilen wie `F = 12,5 kN`, `sigma = F/A -> MPa`, `sigma <= Re/S`. Zahlen mit Einheit werden zu `Zahl*u__Einheit` (zwei Unterstriche kann niemand tippen), eigene Namen haben Vorrang vor Einheiten. Fehler gelten je Zeile, der Rest rechnet weiter. Varianten (`b = 20; 30 mm`) und Diagramme (`diagramm(y; x; von; bis)`) rechnen das ganze Blatt je Wert neu. Regelgewinde (`gewinde_As`) nach ISO 261/898-1 und Profile (`IPE_Wy`, `HEA_…`, `HEB_…`) aus den Maßen nach EN 10365 samt Ausrundung, gegen Tabellenwerte getestet. `tests/test_blatt.py` schreibt jede Vorlage in jeder Auswahl als Blatt und verlangt dieselben Werte.

## Gesamturteil

„Passt“ erscheint nur, wenn alle angelegten Berechnungen und die Statik erfüllt, vollständig und aktuell sind. Fehlende Werte, geänderte Eingaben, scharfe Innenecken oder ein zu grobes Netz führen zu „Noch offen“.

## Kraft an einer Koordinate

- **An einer genauen Stelle:** Die Kraft verteilt sich auf eine runde Druckstelle, ihre Wirkungslinie geht exakt durch die Koordinate. Das Netz wird dort feiner.
- **Abseits, über Hebelarm:** Kraft neben dem Teil, übertragen über die gewählten Flächen, samt Moment.
- Koordinaten beziehen sich auf den Nullpunkt der CAD-Datei, wie die Skala im Bild.

## Scan und Zeichnung

- **Scan (STL, OBJ, PLY, 3MF):** In der Scan-App exportieren und auf den Rechner übertragen, die App ist nur auf diesem Rechner erreichbar. Dann Einheit wählen, an einer bekannten Strecke nachmessen, ausrichten, „Körper erzeugen“. Löcher werden geschlossen, lose Stücke entfernt. Das Teil muss rundum gescannt sein, nur die Auflagefläche darf fehlen.
- **Pinsel:** Bei Scans lassen sich Flächen für Lager und Lasten selbst anmalen.
- **DXF:** Geschlossene Umrisse anklicken, Dicke eingeben oder um eine Achse drehen. Maße, Texte, Mittellinien und verdeckte Kanten werden übergangen.
- **PDF und Foto (JPG, PNG, WEBP, HEIC):** gerade ziehen, Maßstab an einem Maß setzen, Kontur nachzeichnen. Maße werden nicht automatisch gelesen.
- Scans und Fotos gelten als Grobeinschätzung.

## Dynamik

Eigenformen und statische Antworten werden einmal gerechnet und in `basis.npz` abgelegt. Drehzahl, Dämpfung, Rauheit und Stoßdauer setzen sich daraus neu zusammen und kosten nur Sekunden. Jede Eigenfrequenz wird mit einer eigenen Massen- und Steifigkeitsrechnung kontrolliert. Beiwerte der Dauerfestigkeit stehen mit Quelle in `app/dynamik.py`.

## Ablage

Berichte landen im Ordner `Ablage` neben dieser Datei, als PDF mit Modell und Daten. Anderer Ort: Datei `.env` mit `ABLAGE=/pfad/zum/ordner` anlegen (der Ordner muss existieren und dir gehören), dann `docker compose up -d`. Die Historie selbst liegt in der Datenbank im Docker-Volume.

## DFMEA

Reiter „DFMEA“. Die Zeilen entstehen aus dem Stand der Konstruktion: je Schwachstelle der Statik, scharfe Ecke, Resonanz, Dauerfestigkeit, je Nachweis einer Berechnung und je Lücke aus dem Urteil. Vorschläge:
- **Bedeutung B** aus der Fehlerart (Knicken 9, Bruch 8, Durchbiegung 5 …). Sie ist immer nur Vorschlag, die Aufgabenpriorität gilt bis zur eigenen Bewertung als vorläufig.
- **Auftreten A** aus der Auslastung (über 150 % 10, über 100 % 9, über 90 % 6, über 70 % 4, über 50 % 3, sonst 2, nicht nachgewiesen 8), je +1 für Richtwerte, Scan/Foto, netzabhängige Spannung.
- **Entdeckung E** aus der Nachweisart (Norm-Formel oder FEM mit zwei Netzen 5, eigenes Blatt 6, scharfe Ecke 8, nicht gerechnet 9).
- **Ursachen** aus der Empfindlichkeit: jede Eingabe +5 %, die stärksten Einflüsse werden genannt. Maße mit großem Einfluss werden **besondere Merkmale** mit Grenze (dieselbe Suche wie „Mindestmaß“ im Rechner). Klasse CC bei B 9–10, SC bei B 5–8 und A ≥ 4. Lasten mit großem Einfluss stehen als Annahmen darunter.

Eingaben des Anwenders liegen in der Tabelle `dfmea` (je Konstruktion), Schlüssel der Zeilen sind stabil (z. B. `r12:Biegespannung`), beim Wiederherstellen eines Stands ziehen sie auf die neuen Nummern der Berechnungen um. Die DFMEA steht im gesicherten Stand, im PDF-Bericht (abwählbar) und als CSV.

## Baugruppen

Stufe 1: „Neue Baugruppe“ auf der Teil-Seite. Eine Baugruppe ist eine Konstruktion mit `art = 'baugruppe'` und einer Stückliste (`glieder`: Teil und Anzahl, auch Unterbaugruppen, Kreise werden abgewiesen). Urteil, Gewicht und DFMEA fassen die Teile zusammen; eigene Berechnungen der Baugruppe sind die Verbindungen. Wird ein Teil gelöscht, verschwindet es aus der Stückliste (protokolliert).

Stufe 2 und 3 gelten für ein Modell mit mehreren Körpern (STEP-Baugruppe). Beim Laden werden Körper (`koerper_liste`) und Fugen zwischen ihnen (`fugen`) erkannt; ältere Modelle müssen dafür neu geladen werden. Unter Statik:
- **Werkstoff je Körper** (`fall.koerper`): eigene Element-Sets in CalculiX, Gewicht je Körper, Bewertung je Knoten mit seinem Werkstoff, an Fugen zählt der höher ausgelastete.
- **Kontakt an einer Fuge** (`fall.fugen`, Reibwert 0,05–0,8): das Netz wird an der Fuge aufgetrennt, CalculiX rechnet Fläche-zu-Fläche-Kontakt mit Strafsteifigkeit 10·E/h und Reibung, in Laststufen. Dauert deutlich länger.
- **Schraubenvorspannung** (`fall.schrauben`, Kraft in N, nur Körper mit rundem Schaft): Der Schaft wird in der Mitte getrennt, alle gemeinsamen Knoten verdoppelt und über Gleichungen mit einem Hilfsknoten gekoppelt. Schritt 1 bringt die Kraft auf, Schritt 2 hält die Schnittlänge fest und bringt die Lasten auf. Geprüft an einem beidseitig eingespannten Zylinder: Spannung genau F/A.

Die Gleichgewichtskontrolle schließt Knoten an Kontaktfugen und Schnitten von der knotenweisen Prüfung aus, verlangt dort aber, dass sich die Kräfte beider Seiten aufheben. Die Dynamik rechnet Baugruppen weiterhin nur fest verbunden, aus einem Werkstoff und ohne Vorspannung und sagt das.

**Große STEP-Baugruppen** (mehr als `kern.GROSS` = 40 Körper) werden nicht als ein Modell geladen: Das Verschneiden aller Körper (`occ.fragment`) dauerte bei einer Baugruppe mit rund 900 Körpern über 10 Minuten, und das Netz wäre ohnehin zu groß. Stattdessen `kern.zerlegen`: gleiche Teile über einen Fingerabdruck aus Volumen, Oberfläche und Flächenzahl gruppieren (Gmsh liefert nur für einen Teil der Körper Namen; der Name kommt aus dem STEP-Pfad, `kern.teilname`), je Teil die erste Einbaulage als BREP herausschreiben (`Geometry.OCCExportOnlyVisible`) und wie ein Einzelteil vorbereiten. Der Server legt daraus je Teil eine Konstruktion mit `teil_von` = Baugruppe an und die Baugruppe mit der Stückliste. Solche Teile stehen nicht einzeln in „Deine Konstruktionen“ und werden mit der Baugruppe gelöscht. Teile, die sich nicht vernetzen lassen, bleiben ohne Modell in der Stückliste. Zeitgrenze fürs Einlesen von STEP/IGES 30 Minuten (`ZEIT_CAD`), Fortschritt über `GET /api/einlesen`. Eine STEP-Datei mit 25 MB braucht etwa 3 Minuten. Die Originaldatei und `zerlegt.json` (Körpernummern je Teil) bleiben im Ordner der Baugruppe für das spätere gemeinsame Rechnen ausgewählter Teile.

**Gesamtansicht** (`ansicht.json/.bin` im Ordner der Baugruppe): Für jedes weitere Exemplar eines Teils berechnet `kern.einbaulage` Drehung und Verschiebung gegenüber dem ersten (Kabsch über die CAD-Eckpunkte, die bei gleichen Teilen in gleicher Reihenfolge kommen; sonst nur Schwerpunktverschiebung). `kern.ansicht_bauen` setzt die Anzeigen der Teile in alle Einbaulagen und vergröbert sie per Vertex-Clustering je CAD-Fläche, bis höchstens 1,5 Mio. Dreiecke übrig sind (bei rund 900 Körpern: Raster 5–7 mm, 0,9–1,5 Mio. Dreiecke, 28–45 MB). `flaeche` ist dort die Nummer des Teils in der Stückliste; ein Klick wählt das Teil, Überfahren zeigt den Namen. Ein eigenes Oberflächennetz der ganzen Baugruppe mit Gmsh scheiterte an periodischen Flächen und am Speicher.

## Administration

Zahnrad oben rechts › „Administration“: Protokoll aller Anlagen, Änderungen und Löschungen (Konstruktionen, Berechnungen, Werkstoffe, eigene Formeln, gesicherte Stände, Berichte), filterbar und als CSV. Mehrere Änderungen am selben Eintrag innerhalb von 15 Minuten werden zu einer Zeile mit Anzahl. Tabelle `protokoll` in der Datenbank, Bestand von vor dem Protokoll wurde einmal übernommen. Das Protokoll lässt sich in der App nicht löschen.

## Name

Das Programm heißt KupKon. Datenbank `kupkon.db` im Volume `kupkon_daten` (eine alte `kraefte.db` wird beim Start einmal umbenannt). Oben links steht der Name als normale Schrift, ein eigenes Logo gibt es nicht.

## Schnittansicht

Knopf „Schnitt“ in der Statik, dann den Balken nach unten ziehen. Im Ergebnis zeigt die Schnittfläche die Spannung im Inneren (Ergebnisse von vor dieser Funktion einmal neu berechnen).

## Wichtig zu wissen

- **Nötige Stärke an einer Schwachstelle** ist eine Faustregel (Biegung: Dicke², sonst einfach). Danach neu rechnen.

- **Werkstoffe** bearbeitest du in der App unter „Werkstoffe“. Änderungen liegen nur in der Datenbank der App, gehen beim Auffrischen der Listen nicht verloren und lassen sich zurücksetzen.
- **Die Listen nennen oft nur die Zugfestigkeit.** Lücken füllt `app/richtwerte.py` mit üblichen Mindestwerten. Sie sind nur in Stichproben mit Quellen verglichen, in der App als „Richtwert, ungeprüft“ markiert und bleiben im Gesamturteil offen, bis du sie bestätigst. Wo kein seriöser Wert möglich ist, steht der Grund.
- **Zahlen:** 210.000 wird als zweihundertzehntausend gelesen, Nachkommastellen brauchen das Komma.

- **CalculiX läuft absichtlich mit nur einem Kern.** Mit mehreren liefert der Löser SPOOLES 2.2 aus dem Debian-Paket gelegentlich falsche Werte ohne Fehlermeldung (gemessen: 1354 statt 99,5 MPa). Zusätzlich prüft `gleichgewicht()` jedes Ergebnis unabhängig nach, knotenweise und über die Arbeit der Restkräfte.
- **Rechnerische Spitzen** an scharfen Innenecken und Rändern der Befestigung zählen nicht zur Sicherheit. Ausgenommen wird ein Streifen von 0,4 × mittlerer Wandstärke, mindestens zwei Elemente.
- **Annahmen:** kleine Verformungen, elastischer Werkstoff, Baugruppen fest verbunden, Lager halten auch auf Zug. Schrauben, Nähte, Knicken und Wechsellast werden nicht geprüft.
- Die Verbesserungsvorschläge sind Faustregeln. Die Werkstoffwerte stammen aus Datenblättern von Händlern und Herstellern, nicht aus den Normen selbst.
