#!/usr/bin/env python3
"""Übernimmt den Bestand des früheren Fontify: Schriften aus GitHub-Projekten holen, alles als Favorit merken.

  tools/altbestand.py https://fontify.example --github rsms/inter --github tonsky/FiraCode "Barlow" "Open Sans"

Ohne --los zeigt es nur, was geschähe. Was schon da ist, bleibt unverändert; ein zweiter Lauf legt nichts doppelt an.
Verlangt der Dienst eine Anmeldung, kommt der Schlüssel aus der Umgebung (FONTIFY_SCHLUESSEL)."""

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

FRIST_S = 600                                # ein großes Projekt darf so lange laden


class Dienst:
    def __init__(self, adresse: str) -> None:
        self.wurzel = adresse.rstrip("/") + "/api/v1"
        self.kopf = {"content-type": "application/json"}
        if schluessel := os.environ.get("FONTIFY_SCHLUESSEL"):
            self.kopf["authorization"] = f"Bearer {schluessel}"

    def __call__(self, weg: str, art: str = "GET", inhalt: object = None):
        daten = None if inhalt is None else json.dumps(inhalt).encode()
        with urllib.request.urlopen(urllib.request.Request(self.wurzel + weg, daten, self.kopf, method=art), timeout=120) as a:
            text = a.read()
        return json.loads(text) if text else None

    def suchen(self, **filter_: str) -> list[dict]:
        return self("/schriften?" + urllib.parse.urlencode({"ausgeblendet": "auch", "anzahl": 200, **filter_}))["treffer"]

    def finden(self, name: str) -> str | None:
        """Kennung der Schrift mit genau diesem Namen; Eigenes geht der Sammlung vor."""
        treffer = [t for t in self.suchen(q=name) if t["name"].casefold() == name.casefold()]
        return max(treffer, key=lambda t: t["eigen"])["kennung"] if treffer else None


def holen(dienst: Dienst, projekt: str) -> list[str]:
    """Lädt die bestpassende Datei des Projekts und übernimmt alle Schriften darin."""
    angebot = dienst("/eigene/github?" + urllib.parse.urlencode({"adresse": projekt}))
    vorher = {b["familie"]["kennung"] for b in dienst("/eigene/bereit")["schriften"]}
    auftrag = dienst("/eigene/github", "POST", {"adresse": angebot["projekt"], "datei": angebot["dateien"][0]["name"]})
    ende = time.monotonic() + FRIST_S
    while (stand := dienst(f"/auftraege/{auftrag['id']}"))["zustand"] not in ("fertig", "fehler", "abgebrochen"):
        if time.monotonic() > ende:
            raise TimeoutError(projekt)
        time.sleep(2)
    if stand["zustand"] != "fertig":
        raise RuntimeError(f"{projekt}: {stand.get('fehler') or stand['zustand']}")
    neu = [b["familie"] for b in dienst("/eigene/bereit")["schriften"] if b["familie"]["kennung"] not in vorher]
    dienst("/eigene/uebernehmen", "POST", [{"kennung": f["kennung"], "lizenz": None} for f in neu])
    print(f"  geholt       {projekt} {angebot['version']}: {', '.join(f['name'] for f in neu)}")
    return [f["kennung"] for f in neu]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("adresse")
    p.add_argument("namen", nargs="*", help="Namen von Schriften, die Favoriten werden")
    p.add_argument("--github", action="append", default=[], metavar="NAME/PROJEKT")
    p.add_argument("--los", action="store_true", help="wirklich ausführen")
    a = p.parse_args()
    dienst, merken, offen = Dienst(a.adresse), [], []
    da: dict[str, list[str]] = {}
    for t in dienst.suchen(meine="eigen"):
        projekt = (dienst(f"/schriften/{t['kennung']}")["familie"]["eigen"] or {}).get("projekt", "")
        da.setdefault(projekt.casefold(), []).append(t["kennung"])
    for projekt in a.github:
        if projekt.casefold() in da:
            print(f"  schon da     {projekt}")
            merken += da[projekt.casefold()]
        elif a.los:
            merken += holen(dienst, projekt)
        else:
            angebot = dienst("/eigene/github?" + urllib.parse.urlencode({"adresse": projekt}))
            print(f"  würde holen  {projekt} {angebot['version']}, {angebot['dateien'][0]['name']}")
    for name in a.namen:
        if kennung := dienst.finden(name):
            merken.append(kennung)
        else:
            offen.append(name)
    for kennung in merken:
        if a.los:
            dienst(f"/schriften/{kennung}/favorit", "PUT")
        print(f"  {'Favorit     ' if a.los else 'würde merken'} {kennung}")
    if offen:
        print("  nicht gefunden: " + ", ".join(offen), file=sys.stderr)
    return 1 if offen else 0


if __name__ == "__main__":
    sys.exit(main())
