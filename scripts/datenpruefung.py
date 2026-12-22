"""Wächter für die täglichen Daten: Fehlen plötzlich Kennzahlen, schlägt der Workflow fehl (GitHub schickt dann eine Mail).

Anlass: Im Dezember 2026 lieferte Yahoo Gewinn je Aktie und Aktienzahl leer. Der nächtliche Lauf blieb grün, während in
der Weltauswahl drei von vier Gewinnreihen verschwanden. Verglichen wird der jüngste Tagesstand mit den Tagen davor;
dazu der Anteil der Aktien ohne Jahresabschlüsse unter den zuletzt analysierten (zeigt eine Lücke schon am ersten Tag).
Der Schritt läuft nach dem Veröffentlichen: Die Daten sind dann schon online, die Warnung hält nichts auf.

    python scripts/datenpruefung.py --out out
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import sys
import tarfile
import time
from pathlib import Path

DAY = re.compile(r"^\d{4}-\d{2}-\d{2}\.json\.gz$")
COMPARE_DAYS = 7  # mit dem besten der letzten Tage vergleichen
MAX_DROP = 0.12  # so viel darf die Abdeckung einer Kennzahl gegenüber diesem Tag fallen
FIELDS = {
    "price": "Kurs", "pe": "KGV", "d_stab": "Gewinnstabilität", "d_dev": "Kurs vs. fairer Wert", "d_roic": "Kapitalrendite",
    "d_pio": "Piotroski", "d_rev90": "Revisionen", "d_mom121": "Momentum 12-1",
}
FRESH_HOURS = 24
MIN_FRESH = 50  # unter so vielen frisch analysierten Aktien sagt der Anteil nichts aus
MAX_NO_DATA = 0.25


def coverage(stocks: list[dict]) -> dict[str, float]:
    n = len(stocks) or 1
    return {k: sum(1 for r in stocks if r.get(k) is not None) / n for k in FIELDS}


def drops(latest: dict[str, float], earlier: list[dict[str, float]]) -> list[str]:
    out = []
    for key, label in FIELDS.items():
        best = max((c[key] for c in earlier), default=0.0)
        if best and latest[key] < best * (1 - MAX_DROP):
            out.append(f"{label}: nur noch {latest[key]:.0%} der Aktien, zuletzt {best:.0%}")
    return out


def missing_statements(rows: dict, now: float) -> str | None:
    fresh = [r for r in rows.values() if "err" not in r and now - r.get("t", 0) < FRESH_HOURS * 3600]
    if len(fresh) < MIN_FRESH:
        return None
    share = sum(1 for r in fresh if not r.get("years")) / len(fresh)
    if share <= MAX_NO_DATA:
        return None
    return f"{share:.0%} der {len(fresh)} zuletzt analysierten Aktien haben keine Jahresabschlüsse"


def _snapshot(path: Path) -> list[dict]:
    return json.loads(gzip.decompress(path.read_bytes()))["stocks"]


def _deep_rows(bundle: Path) -> dict:
    with tarfile.open(fileobj=io.BytesIO(bundle.read_bytes()), mode="r:gz") as tar:
        f = tar.extractfile("cache/tiefenanalyse.json")
        data = json.load(f)
    return data.get("data", data).get("rows", {})


def check(out: Path, now: float | None = None) -> list[str]:
    problems = []
    days = sorted(p for p in (out / "snapshots").glob("*.json.gz") if DAY.match(p.name))[-(COMPARE_DAYS + 1):]
    if len(days) >= 2:
        *earlier, latest = [coverage(_snapshot(p)) for p in days]
        problems += drops(latest, earlier)
    bundle = out / "bundle.tar.gz"
    if bundle.exists():
        try:
            note = missing_statements(_deep_rows(bundle), now or time.time())
        except (KeyError, OSError, ValueError, tarfile.TarError) as e:
            note = f"bundle.tar.gz nicht lesbar ({e})"
        if note:
            problems.append(note)
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path, help="Arbeitskopie des Branches data")
    problems = check(ap.parse_args().out)
    for p in problems:
        print(f"::error title=Datenlücke::{p}")
    if not problems:
        print("Datenprüfung: keine auffälligen Lücken.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
