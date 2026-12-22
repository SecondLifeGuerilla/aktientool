"""Ein Urteil je Aktie: Ist sie gerade ein Kandidat, und was spricht dafür und dagegen?

Die Kauf-Checkliste zählt Punkte. Dabei gleicht ein gutes Ergebnis an der einen Stelle ein schlechtes an der anderen aus:
lululemon kam im Dezember 2026 auf 10 von 12 Punkten, obwohl drei Warnzeichen vorlagen und die vorsichtig gerechnete
Rendite negativ war. Hier gibt es deshalb Pflichtkriterien, die alle erfüllt sein müssen, in dieser Reihenfolge:

1. Daten:       mindestens 5 Jahre Bilanzdaten, sonst gibt es kein Urteil
2. Qualität:    Gewinnstabilität ab 0,75, Kapitalrendite ab 8 % (nicht bei Banken und Versicherungen), je nach Strategie
                zusätzlich eine sichere Dividende (beim Dividendenertrag genügt dafür eine Gewinnstabilität ab 0,5)
3. Preis:       höchstens 10 % über dem fairen Wert, vorsichtig gerechnete Rendite ab 8 % pro Jahr
                (Dividendenertrag: ab 6 %), keine Value-Falle
4. Rückenwind:  Gewinnschätzungen fallen nicht, Kurs über der 200-Tage-Linie

Die erste Stufe, die scheitert, bestimmt das Urteil. Grundlage sind die Felder einer Zeile der Weltauswahl (deep.merge_into);
das Profil baut sich dieselbe Zeile aus seinen eigenen Werten. Liste, Profil und Checkliste sagen dadurch dasselbe.
"""

from __future__ import annotations

from .trap import REVISION_DROP

STRATEGIES = {"earnings_growth": "Gewinnwachstum", "dividend_growth": "Dividendenwachstum", "dividend_income": "Dividendenertrag"}
DEFAULT_STRATEGY = "earnings_growth"

MIN_YEARS = 4.8  # „5 Jahre“ mit Spielraum für verschobene Stichtage
MIN_STABILITY = 0.75
MIN_ROIC = 0.08
MAX_DEVIATION = 0.10
MIN_RETURN = 0.08
# Dividendenertrag: Versorger, Telekom und Konsum wachsen langsam. Mit den Schwellen für Wachstum bliebe weltweit
# eine einzige Aktie übrig; dafür kommen drei Bedingungen an die Dividende dazu
INCOME_STABILITY = 0.5
INCOME_RETURN = 0.06
MIN_REVISION = -0.02
MIN_DIV_YIELD = 0.03
MIN_DIV_GROWTH = 0.06
MAX_PAYOUT = 0.75
MIN_NO_CUT = 10
# Mehr Gewinnwachstum pro Jahr über viele Jahre gibt es fast nur, wenn der erste Gewinn nahe null lag (PTC: +155 %)
OUTLIER_GROWTH = 0.60
FINANCIALS = "Finanzen"
MAX_REASONS = 3
HIGH_PE = 35
WEAK_YEAR = -0.05  # Momentum 12-1; knapp unter null ist kein Gegenargument

LEVELS = {
    "kandidat": ("Kandidat", "good", "Alle Pflichtkriterien sind erfüllt. Jetzt das Geschäftsmodell verstehen, die Gegenargumente prüfen und mit Alternativen vergleichen."),
    "rueckenwind": ("Fast ein Kandidat, Rückenwind fehlt", "warning", "Qualität und Preis stimmen, aber die Gewinnschätzungen fallen oder der Kurs liegt unter der 200-Tage-Linie. Beobachten."),
    "preis": ("Gute Firma, aber der Preis passt (noch) nicht", "warning", "Auf die Watchlist setzen und einen Alarm „x % unter fairem Wert“ anlegen."),
    "falle": ("Günstig, aber mit Warnzeichen", "warning", "Erst klären, warum die Aktie so billig ist. Bricht das Wachstum ab, ist der faire Wert zu hoch angesetzt."),
    "nein": ("Derzeit kein Kandidat", "serious", "Die Firma erfüllt die Qualitätskriterien nicht."),
    "kurz": ("Nur begrenzt beurteilbar", "neutral", "Es liegen weniger als 5 Jahre Bilanzdaten vor. Gewinnstabilität und fairer Wert sind damit nicht belastbar."),
    "daten": ("Nicht beurteilbar, Daten fehlen", "neutral", "Für diese Aktie liegen derzeit keine Jahresabschlüsse vor. Das ist kein Urteil über das Unternehmen."),
}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _pct(x: float, digits: int = 0, sign: bool = False) -> str:
    text = f"{abs(x) * 100:.{digits}f}".replace(".", ",")
    lead = "−" if x < 0 else "+" if sign else ""
    return f"{lead}{text} %"


def _dec(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _at_least(value, limit: float) -> bool | None:
    return value >= limit if _num(value) else None


def criteria(row: dict, strategy: str = DEFAULT_STRATEGY) -> list[dict]:
    """Pflichtkriterien mit Ergebnis: ok = True, False oder None (nicht prüfbar, zählt als nicht erfüllt).
    `skip`: gilt für diese Aktie nicht (Kapitalrendite bei Banken)."""
    r = row.get
    out = []

    def add(group: str, label: str, ok: bool | None, value: str = "–", skip: bool = False) -> None:
        out.append({"group": group, "label": label, "ok": ok, "value": value, **({"skip": True} if skip else {})})

    years, stab, roic = r("d_years"), r("d_stab"), r("d_roic")
    income = strategy == "dividend_income"
    min_stab, min_return = (INCOME_STABILITY, INCOME_RETURN) if income else (MIN_STABILITY, MIN_RETURN)
    add("Daten", "Mindestens 5 Jahre Bilanzdaten", bool(_num(years) and years >= MIN_YEARS),
        f"{years:.0f} Jahre" if years else "keine")
    add("Qualität", f"Gewinnstabilität mindestens {_dec(min_stab)}", False if r("d_loss") else _at_least(stab, min_stab),
        "überwiegend Verluste" if r("d_loss") else _dec(stab) if _num(stab) else "–")
    bank = r("sector") == FINANCIALS and not _num(roic)
    add("Qualität", "Kapitalrendite mindestens 8 %", _at_least(roic, MIN_ROIC),
        "gilt nicht für Banken" if bank else _pct(roic) if _num(roic) else "–", skip=bank)
    if strategy != "earnings_growth":
        dy, grow, pay, nocut = r("div_yield"), r("d_div_growth"), r("d_payout"), r("d_nocut")
        if income:
            add("Qualität", "Dividendenrendite mindestens 3 %", _at_least(dy or 0.0, MIN_DIV_YIELD), _pct(dy or 0.0, 1))
        else:
            add("Qualität", "Dividende wächst mindestens 6 % pro Jahr", _at_least(grow, MIN_DIV_GROWTH) if dy else False,
                _pct(grow, 0, True) if _num(grow) else "keine Dividende" if not dy else "–")
        add("Qualität", "Ausschüttungsquote höchstens 75 %", 0 <= pay <= MAX_PAYOUT if _num(pay) else None, _pct(pay) if _num(pay) else "–")
        add("Qualität", "Mindestens 10 Jahre ohne Dividendenkürzung", _at_least(nocut, MIN_NO_CUT), f"{nocut} Jahre" if _num(nocut) else "–")
    dev, low = r("d_dev"), r("d_exp_lo")
    add("Preis", "Höchstens 10 % über dem fairen Wert", dev <= MAX_DEVIATION if _num(dev) else None, _pct(dev, 0, True) if _num(dev) else "nicht berechenbar")
    add("Preis", f"Vorsichtig gerechnete Rendite mindestens {_pct(min_return)} pro Jahr", _at_least(low, min_return), _pct(low, 1, True) if _num(low) else "–")
    warn = r("d_warn")
    add("Preis", "Keine Warnung vor einer Value-Falle", not r("d_trap"), f"{warn} Warnzeichen" if warn else "keine Warnzeichen")
    rev, mom = r("d_rev90"), r("momentum")
    add("Rückenwind", "Gewinnschätzungen fallen nicht", rev > MIN_REVISION if _num(rev) else None,
        f"{_pct(rev, 1, True)} in 90 Tagen" if _num(rev) else "keine Schätzungen")
    add("Rückenwind", "Kurs über der 200-Tage-Linie", mom > 0 if _num(mom) else None, _pct(mom, 0, True) if _num(mom) else "–")
    return out


def weakest(row: dict) -> str | None:
    """Der schwächste Punkt einer Aktie ohne echtes Gegenargument: das Kriterium, das sie am knappsten erfüllt.
    So steht bei jedem Kandidaten etwas, worauf man achten kann."""
    r = row.get
    stab, roic, dev, low, rev, mom = r("d_stab"), r("d_roic"), r("d_dev"), r("d_exp_lo"), r("d_rev90"), r("momentum")
    points = []  # (Abstand zur Schwelle, gemessen an dem, was als deutlich gilt; Text)
    if _num(stab):
        points.append(((stab - MIN_STABILITY) / 0.2, f"Gewinnstabilität {_dec(stab)} (verlangt {_dec(MIN_STABILITY)})"))
    if _num(roic):
        points.append(((roic - MIN_ROIC) / 0.12, f"Kapitalrendite {_pct(roic)} (verlangt {_pct(MIN_ROIC)})"))
    if _num(dev):
        points.append(((MAX_DEVIATION - dev) / 0.3, "kein Abschlag zum fairen Wert" if dev > -0.02 else f"nur {_pct(abs(dev))} Abschlag zum fairen Wert"))
    if _num(low):
        points.append(((low - MIN_RETURN) / 0.07, f"vorsichtige Rendite {_pct(low, 1)} pro Jahr (verlangt {_pct(MIN_RETURN)})"))
    if _num(rev):
        points.append(((rev - MIN_REVISION) / 0.06, "Analysten senken ihre Schätzungen leicht" if rev < -0.005 else "Schätzungen der Analysten bewegen sich kaum"))
    if _num(mom):
        points.append((mom / 0.12, f"Kurs nur {_pct(mom)} über der 200-Tage-Linie" if mom >= 0.005 else "Kurs knapp über der 200-Tage-Linie"))
    points = [p for p in points if 0 <= p[0] < 1]
    return min(points)[1] if points else None


def reasons(row: dict, numbers: bool = True) -> tuple[list[str], list[str]]:
    """Was dafür und was dagegen spricht, das Wichtigste zuerst. `numbers=False` lässt Abschlag und Rendite weg
    (die Kandidatenliste zeigt beide schon als Zahl)."""
    r = row.get
    pro, contra = [], []
    short = (r("d_years") or 0) < MIN_YEARS  # Gewinnreihe zu kurz: keine Aussagen über Stabilität und Wachstum
    dev, low, stab, growth, roic = r("d_dev"), r("d_exp_lo"), r("d_stab"), r("d_growth"), r("d_roic")
    pio = r("d_pio")
    rev, mom, mom121, shares = r("d_rev90"), r("momentum"), r("d_mom121"), r("d_shares")
    if numbers and _num(dev) and dev <= -0.10:
        pro.append(f"{_pct(abs(dev))} unter dem fairen Wert")
    if not short and _num(stab) and stab >= 0.9:
        pro.append(f"Gewinn steigt sehr gleichmäßig (Stabilität {_dec(stab)})")
    if _num(roic) and roic >= 0.15:
        pro.append(f"hohe Kapitalrendite ({_pct(roic) if roic < 1 else 'über 100 %'})")
    if _num(rev) and rev >= 0.02:
        pro.append(f"Analysten heben Schätzungen an ({_pct(rev, 0, True)})")
    if numbers and _num(low) and low >= 0.12:
        pro.append(f"vorsichtig gerechnet {_pct(low)} Rendite pro Jahr")
    if _num(shares) and shares <= -0.01:
        pro.append("kauft laufend eigene Aktien zurück")
    if not short and _num(growth) and 0.10 <= growth <= OUTLIER_GROWTH:
        pro.append(f"Gewinn wuchs im Schnitt {_pct(growth)} pro Jahr")
    if short and (r("score_value") or 0) >= 70:
        pro.append(f"günstiger bewertet als {r('score_value')} % ihres Sektors")
    if _num(pio) and pio >= 8:
        pro.append(f"starke Bilanz (Piotroski {pio} von 9)")
    if _num(r("div_yield")) and r("div_yield") >= 0.03:
        pro.append(f"{_pct(r('div_yield'), 1)} Dividendenrendite")

    # Warnzeichen einzeln benennen: Die Tiefenanalyse speichert nur ihre Zahl, zwei davon ergeben sich aus der Zeile
    signs = r("d_warn") or 0
    if _num(rev) and rev <= MIN_REVISION:
        contra.append(f"Gewinnschätzungen fallen ({_pct(rev, 0, True)})")
        signs -= rev <= REVISION_DROP
    if _num(mom) and mom < 0 and _num(mom121) and mom121 < 0:
        contra.append("Kurstrend zeigt nach unten")
        signs -= 1
    elif _num(mom) and mom <= 0:
        contra.append(f"Kurs {_pct(abs(mom))} unter der 200-Tage-Linie" if mom <= -0.005 else "Kurs knapp unter der 200-Tage-Linie")
    elif _num(mom121) and mom121 <= WEAK_YEAR:
        contra.append("Kurs über zwölf Monate gefallen")
    if signs > 0:
        contra.append("Analysten erwarten deutlich langsameres Wachstum als bisher")
    if short:
        pass
    elif _num(growth) and growth > OUTLIER_GROWTH:
        contra.append(f"Gewinnwachstum ({_pct(growth, 0, True)} pro Jahr) ist durch niedrige Startwerte verzerrt")
    elif _num(growth) and growth < 0.06:
        contra.append(f"Gewinn wächst nur {_pct(growth)} pro Jahr" if growth > 0 else "Gewinn schrumpft über die Jahre")
    if _num(dev) and dev > 0.03:
        contra.append(f"{_pct(dev)} über dem fairen Wert")
    debt = r("d_debt")
    if _num(debt) and debt > 4:
        contra.append("Schulden ohne freien Cashflow" if debt >= 99 else f"Schulden erst in rund {debt:.0f} Jahren tilgbar")
    if _num(pio) and pio < 5:
        contra.append(f"Bilanzqualität schwach (Piotroski {pio} von 9)")
    fpe = r("forward_pe")
    if _num(fpe) and fpe >= HIGH_PE:
        contra.append(f"hoch bewertet (erwartetes KGV {fpe:.0f})")
    dcf = r("d_dcf")
    if _num(dcf) and dcf >= 0.15:
        contra.append(f"Kurs setzt {_pct(dcf)} Cashflow-Wachstum pro Jahr voraus")
    if _num(shares) and shares >= 0.02:
        contra.append("gibt laufend neue Aktien aus")
    return pro[:MAX_REASONS], contra[:MAX_REASONS]


def level(row: dict, items: list[dict]) -> str:
    def passed(group: str) -> bool:
        return all(c["ok"] is True or c.get("skip") for c in items if c["group"] == group)

    if row.get("d_nodata") or (not row.get("d_years") and not row.get("d_loss")):
        return "daten"
    if not passed("Daten") and not row.get("d_loss"):
        return "kurz"
    if not passed("Daten") or not passed("Qualität"):
        return "nein"
    if row.get("d_trap"):
        return "falle"
    if not passed("Preis"):
        return "preis"
    return "kandidat" if passed("Rückenwind") else "rueckenwind"


def assess(row: dict, strategy: str = DEFAULT_STRATEGY) -> dict:
    """Urteil mit Pflichtkriterien und Gründen."""
    items = criteria(row, strategy)
    key = level(row, items)
    label, status, text = LEVELS[key]
    pro, contra = reasons(row)
    return {"level": key, "label": label, "status": status, "text": text, "criteria": items, "pro": pro, "contra": contra,
            "weak": None if contra else weakest(row)}


# ---------------------------------------------------------------- Listen für die Kandidatenseite

FIELDS = ["symbol", "name", "country", "sector", "industry", "market_cap", "div_yield", "themes", "tr",
          "d_dev", "d_exp_lo", "d_stab", "d_roic", "d_years", "score_total"]
WAIT_MAX = 60  # so viele Aktien höchstens unter „Warten“
SHORT_MAX = 150
SHORT_MIN_PIOTROSKI = 6
SHORT_MIN_VALUE = 50  # Bewertungs-Score: günstiger als die Hälfte des Sektors


def short_ok(row: dict) -> bool:
    """Vorauswahl bei kurzer Historie (die meisten deutschen und asiatischen Aktien): Es zählt nur, was sich ohne lange
    Gewinnreihe prüfen lässt. Der Preis wird am Sektor gemessen, nicht am eigenen fairen Wert."""
    r = row.get
    bank = r("sector") == FINANCIALS
    return bool(
        (bank or (_num(r("d_roic")) and r("d_roic") >= MIN_ROIC))
        and _num(r("d_pio")) and r("d_pio") >= SHORT_MIN_PIOTROSKI
        and (bank or (_num(r("d_debt")) and r("d_debt") <= 4))
        and _num(r("d_rev90")) and r("d_rev90") > MIN_REVISION
        and _num(r("momentum")) and r("momentum") > 0
        and (r("score_value") or 0) >= SHORT_MIN_VALUE
        and not r("d_trap") and (r("d_warn") or 0) < 2)


def _entry(row: dict, a: dict) -> dict:
    pro, contra = reasons(row, numbers=False)
    out = {**{k: row[k] for k in FIELDS if row.get(k) is not None}, "level": a["level"], "pro": pro, "contra": contra}
    if a["weak"] and a["level"] != "kurz":
        out["weak"] = a["weak"]
    return out


def build(rows: list[dict], strategy: str = DEFAULT_STRATEGY) -> dict:
    """Kandidaten, Warteliste und Vorauswahl bei kurzer Historie; dazu, wie viele Aktien jede Stufe übersteht."""
    lists: dict[str, list] = {"kandidat": [], "warten": [], "kurz": []}
    funnel = {k: 0 for k in ("alle", "daten", "qualitaet", "preis", "kandidat")}
    funnel_tr = dict(funnel)
    for row in rows:
        a = assess(row, strategy)
        lv = a["level"]
        steps = ["alle"]
        if lv in ("nein", "falle", "preis", "rueckenwind", "kandidat"):
            steps.append("daten")
        if lv in ("falle", "preis", "rueckenwind", "kandidat"):
            steps.append("qualitaet")
        if lv in ("rueckenwind", "kandidat"):
            steps.append("preis")
        if lv == "kandidat":
            steps.append("kandidat")
        for s in steps:
            funnel[s] += 1
            if row.get("tr"):
                funnel_tr[s] += 1
        if lv == "kandidat":
            lists["kandidat"].append((row, a))
        elif lv in ("preis", "rueckenwind"):
            lists["warten"].append((row, a))
        elif lv == "kurz" and short_ok(row):
            lists["kurz"].append((row, a))

    # wenigste Gegenargumente zuerst, dann die höhere vorsichtige Rendite
    lists["kandidat"].sort(key=lambda x: (len(x[1]["contra"]), -(x[0].get("d_exp_lo") or 0)))
    # am nächsten dran zuerst: nur der Rückenwind fehlt, dann der kleinste Abstand zum passenden Preis
    lists["warten"].sort(key=lambda x: (x[1]["level"] != "rueckenwind", _price_gap(x[0])))
    lists["kurz"].sort(key=lambda x: -(x[0].get("score_total") or 0))
    out = {k: [_entry(r, a) for r, a in v] for k, v in lists.items()}
    return {"strategy": strategy, "strategies": STRATEGIES, "funnel": funnel, "funnel_tr": funnel_tr,
            "kandidaten": out["kandidat"], "warten": _limit(out["warten"], WAIT_MAX), "kurz": _limit(out["kurz"], SHORT_MAX)}


def _price_gap(row: dict) -> float:
    """Wie weit der Kurs fallen müsste, grob: Überschreitung des fairen Werts plus fehlende Rendite."""
    dev, low = row.get("d_dev"), row.get("d_exp_lo")
    if not _num(dev) or not _num(low):
        return 9.0
    return max(0.0, dev - MAX_DEVIATION) + 5 * max(0.0, MIN_RETURN - low)


def _limit(items: list[dict], n: int) -> list[dict]:
    """Die ersten n handelbaren und die ersten n übrigen: Wer nur Trade Republic sieht, bekommt eine volle Liste."""
    seen = {True: 0, False: 0}
    out = []
    for it in items:
        key = bool(it.get("tr"))
        if seen[key] < n:
            seen[key] += 1
            out.append(it)
    return out
