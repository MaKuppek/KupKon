"""Übersetzung für den PDF-Bericht. Dieselben Regeln und dieselbe Wortliste wie i18n.js in der Oberfläche."""
import json
import re
from functools import lru_cache
from pathlib import Path

ZAHL = re.compile(r"\d{1,3}(?:[.\u202f]\d{3}(?!\d))+(?:,\d+)?|\d+(?:,\d+)?")


@lru_cache(1)
def woerter():
    fest, muster = {}, []
    for k, v in json.loads((Path(__file__).parent / "static" / "en.json").read_text()).items():
        if "{*}" in k:
            muster.append((re.compile("^" + "(.+?)".join(re.escape(x) for x in k.split("{*}")) + "$", re.S), v, len(k.replace("{*}", ""))))
        else:
            fest[k] = v
    muster.sort(key=lambda m: -m[2])  # genaue Muster (viel fester Text) vor allgemeinen
    return fest, muster


def englisch(z):
    g, _, d = z.partition(",")
    ganz = re.sub(r"[.\u202f]", ",", g)
    return f"{ganz}.{d}" if d else ganz


def uebersetzer(sprache):
    """Liefert t(text): für Deutsch unverändert, für Englisch übersetzt mit englischen Zahlen."""
    if sprache != "en":
        return lambda text: text
    fest, muster = woerter()

    def t(text):
        roh = str(text).strip()
        if not roh:
            return text
        aus = None
        eben = re.sub(r"[ \t\r\n]+", " ", roh)
        if re.search(r"[A-Za-zÄÖÜäöüß]", roh):
            zahlen = []
            schluessel = ZAHL.sub(lambda m: f"{{{len(zahlen) - 1 if zahlen.append(m.group()) is None else 0}}}", eben)
            if schluessel in fest:
                aus = re.sub(r"\{(\d+)\}", lambda m: englisch(zahlen[int(m.group(1))]), fest[schluessel])
            else:
                for re_, v, _ in muster:
                    if m := re_.match(eben):
                        teile = iter(m.groups())
                        aus = re.sub(r"\{\*\}", lambda _: t(next(teile)), v)
                        break
            if aus is None and ", " in eben:
                teile = [t(x) for x in eben.split(", ")]
                if teile != eben.split(", "):
                    aus = ", ".join(teile)
        if aus is None:
            aus = ZAHL.sub(lambda m: englisch(m.group()), roh)
        vorne = len(text) - len(text.lstrip())
        return text[:vorne] + aus + text[vorne + len(roh):]
    return t
