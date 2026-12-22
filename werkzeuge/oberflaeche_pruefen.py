"""Prüft die Oberfläche im Browser: Konsolenfehler, Bildschirmfotos, deutsche Reste im englischen Modus.

Läuft im Browser-Abbild (Playwright + Chromium) mit --network host gegen eine Testinstanz:
  docker run --rm --network host -v $PWD/werkzeuge:/w -v AUSGABE:/s kb-browser-test python /w/oberflaeche_pruefen.py 8121
Vorher in der Testinstanz Daten anlegen:  docker exec kb-t8121 python /app/../w/testdaten.py  (siehe testdaten.py)
"""
import json
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

PORT = sys.argv[1]
BREITEN = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "1440,390").split(",")]
DEUTSCH = re.compile(r"[äöüÄÖÜß]|\b(?:und|oder|der|die|das|mit|nicht|ist|Seite|bei|auf|Sicherheit|Spannung|Auslastung|Lager|Last|Kraft|Fläche|Werkstoff|Nachweis|Teil|Teile|Baugruppe|Körper|Fuge|Vorschlag|Zeile|Bedeutung|Auftreten|Entdeckung|Maßnahme|Merkmal|keine?|noch)\b")


def api(weg):
    return json.loads(urllib.request.urlopen(f"http://localhost:{PORT}/api/{weg}").read())


teile = {t["name"]: t["id"] for t in api("start")["teile"]}
ANSICHTEN = [("dfmea_teil", teile["DFMEA-Probe"], "dfmea"), ("baugruppe_urteil", teile["Probe-Baugruppe"], "urteil"),
             ("baugruppe_dfmea", teile["Probe-Baugruppe"], "dfmea"), ("koerper", teile["Zwei Körper"], "statik"), ("start", teile["DFMEA-Probe"], "teil")]

SAMMELN = """() => {
  const frei = (e) => !e.closest('[translate=no],script,style,textarea,#glasliste');
  const aus = new Set(), gang = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = gang.nextNode(); n; n = gang.nextNode()) { const e = n.parentElement; if (!e || !frei(e) || !e.offsetParent && getComputedStyle(e).position !== 'fixed') continue; const t = n.data.trim(); if (t) aus.add(t); }
  for (const e of document.querySelectorAll('[placeholder],[title],[aria-label]')) for (const a of ['placeholder', 'title', 'aria-label']) { const t = e.getAttribute(a); if (t && (frei(e) || a === 'placeholder' && !e.value)) aus.add(t); } // Platzhalter sind Texte der App, auch in Feldern für eigene Eingaben
  return [...aus];
}"""

fehler, reste = [], {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    for sprache in ("de", "en"):
        for breite in BREITEN:
            for schema in ("light", "dark"):
                pg = b.new_page(viewport={"width": breite, "height": 1000}, color_scheme=schema)
                pg.on("console", lambda m: m.type == "error" and fehler.append(m.text))
                pg.on("pageerror", lambda e: fehler.append(str(e)))
                pg.on("response", lambda r: r.status >= 400 and fehler.append(f"{r.status} {r.url}"))
                pg.goto(f"http://localhost:{PORT}/")
                pg.evaluate(f"localStorage.sprache='{sprache}'")
                for name, nr, bereich in ANSICHTEN:
                    pg.evaluate(f"localStorage.teil='{nr}'")
                    pg.reload()
                    pg.wait_for_timeout(2200)
                    if bereich != "statik":
                        pg.evaluate(f"document.querySelector('[data-bereich={bereich}]')?.click()")
                        pg.wait_for_timeout(1600)
                    if bereich == "dfmea":  # eine Zeile aufklappen
                        pg.evaluate("document.querySelector('[data-tat=dauf]')?.click()")
                        pg.wait_for_timeout(500)
                    if bereich == "statik":
                        pg.evaluate("document.querySelector('[data-tat=koerperzeigen]')?.click()")
                        pg.wait_for_timeout(500)
                    pg.screenshot(path=f"/s/{name}_{sprache}_{breite}_{schema}.png", full_page=breite < 500)
                    if sprache == "en" and schema == "light":
                        for t in pg.evaluate(SAMMELN):
                            if DEUTSCH.search(t):
                                reste.setdefault(t, name)
                pg.close()
    b.close()
print("FEHLER", sorted(set(x for x in fehler if "GPU stall" not in x)))
print("DEUTSCHE RESTE", len(reste))
for t, wo in sorted(reste.items()):
    print(f"  [{wo}] {t[:160]}")
