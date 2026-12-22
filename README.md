# KupKon

Festigkeitsberechnung für Konstrukteure, lokal auf dem eigenen Rechner. Teil als STEP laden, Lager und Lasten setzen, Schwachstellen farbig sehen. Dazu Rechner für Schrauben, Schweißnähte, Bolzen und mehr, eine DFMEA mit Vorschlägen und PDF-Berichte.

- **Statik mit FEM:** Gmsh vernetzt, CalculiX rechnet, KupKon prüft das Netz und das Gleichgewicht selbst nach
- **Dynamik:** Eigenfrequenzen, Stoß, Dauerfestigkeit
- **Rechner und Rechenblatt:** Formeln mit Einheiten, Varianten und Diagramme
- **Baugruppen:** große STEP-Baugruppen werden in Teile zerlegt, mit Stückliste und 3D-Gesamtansicht; kleine Baugruppen mit Kontakt und Schraubenvorspannung
- **DFMEA** nach AIAG-VDA, **PDF-Bericht**, Historie, Deutsch und Englisch

Die Daten bleiben auf deinem Rechner. KupKon braucht kein Internet.

## Herunterladen und starten (Linux)

1. Unter [Releases](../../releases) die Datei `KupKon-x86_64.AppImage` herunterladen.
2. Starten:
   - **Bazzite, Fedora und andere mit Gear Lever:** Datei mit Gear Lever öffnen und „Unlock“ bzw. „Integrate“ wählen. Danach steht KupKon im Startmenü.
   - **Ohne Gear Lever:** Rechtsklick › Eigenschaften › „Als Programm ausführen“ erlauben, dann doppelklicken. Im Terminal: `chmod +x KupKon-x86_64.AppImage && ./KupKon-x86_64.AppImage`
3. KupKon öffnet sich im Browser. Beenden über das Zahnrad oben rechts › „KupKon beenden“.

Startet die AppImage nicht und meldet etwas von FUSE, hilft `./KupKon-x86_64.AppImage --appimage-extract-and-run`.

| Was | Wo |
|---|---|
| Konstruktionen, Rechnungen | `~/.local/share/KupKon` |
| PDF-Berichte | `~/Dokumente/KupKon-Berichte` |

Andere Orte über die Umgebungsvariablen `DATEN` und `ABLAGE`.

Läuft auf x86-64-Linux ab etwa 2023 (glibc 2.36 oder neuer). Ein paar GB freier Arbeitsspeicher sind für feine Netze nötig.

## Wichtig: ohne Gewähr

KupKon ist ein Hilfsmittel. Die Ergebnisse ersetzen keinen Festigkeitsnachweis durch eine fachkundige Person. Werkstoffkennwerte sind zum Teil **Richtwerte** und in der App so gekennzeichnet; prüfe sie gegen Zeugnis oder Norm. Die Software wird ohne jede Gewährleistung bereitgestellt (siehe Lizenz).

## Für Entwickler

Technik, Aufbau und Tests stehen in [LIESMICH.md](LIESMICH.md). Kurz:

```sh
docker compose up -d --build          # App auf http://localhost:8106
docker run --rm -v "$PWD":/quelle -w /quelle python:3.13-slim-bookworm sh werkzeuge/appimage/bauen.sh   # AppImage nach dist/
```

Eine neue Version mit AppImage entsteht über GitHub Actions, sobald ein Tag `v…` hochgeladen wird.

## Lizenz

GPL-3.0-or-later, siehe [LICENSE](LICENSE). KupKon nutzt unter anderem Gmsh (GPL), CalculiX (GPL), three.js (MIT), NumPy und SciPy (BSD) und die DejaVu-Schriften. Die vollständige Liste mit Versionen und Lizenzen zeigt die App unter Zahnrad › „Über“.
