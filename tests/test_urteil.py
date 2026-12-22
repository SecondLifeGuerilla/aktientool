"""Kandidaten: Pflichtkriterien, Gründe und Listen (analysis/kandidat.py)."""

import pytest

from aktientool import server, world
from aktientool.analysis import kandidat

GOOD = {
    "symbol": "GUT", "name": "Gut AG", "country": "US", "sector": "Industrie", "tr": 1, "d_years": 10.0, "d_stab": 0.9, "d_growth": 0.12,
    "d_roic": 0.2, "d_dev": -0.15, "d_exp": 0.16, "d_exp_lo": 0.12, "d_warn": 0, "d_rev90": 0.01, "momentum": 0.05, "d_mom121": 0.1,
    "d_pio": 7, "d_debt": 1.0, "div_yield": 0.02, "score_total": 80, "score_value": 60,
}


def level(strategy="earnings_growth", **changes):
    return kandidat.assess({**GOOD, **changes}, strategy)["level"]


class TestLevel:
    def test_all_criteria_met(self):
        assert level() == "kandidat"

    @pytest.mark.parametrize("changes, expected", [
        ({"d_stab": 0.6}, "nein"), ({"d_roic": 0.05}, "nein"), ({"d_roic": None}, "nein"), ({"d_loss": 1, "d_stab": None}, "nein"),
        ({"d_dev": 0.2}, "preis"), ({"d_exp_lo": 0.05}, "preis"), ({"d_dev": None, "d_exp_lo": None}, "preis"),
        ({"d_trap": 1, "d_warn": 2}, "falle"), ({"d_rev90": -0.05}, "rueckenwind"), ({"momentum": -0.01}, "rueckenwind"),
        ({"d_years": 3.0}, "kurz"), ({"d_years": 0.0, "d_nodata": 1}, "daten"),
    ])
    def test_first_failing_step_decides(self, changes, expected):
        assert level(**changes) == expected

    def test_strengths_do_not_compensate_a_missing_return(self):
        # lululemon im Dezember 2026: 10 von 12 Punkten der Checkliste, aber drei Warnzeichen
        assert level(d_dev=-0.70, d_exp=0.26, d_exp_lo=-0.10, d_warn=3, d_trap=1) == "falle"

    def test_banks_are_judged_without_roic(self):
        assert level(sector="Finanzen", d_roic=None) == "kandidat"
        assert level(sector="Finanzen", d_roic=0.03) == "nein"

    def test_dividend_strategies_need_a_safe_dividend(self):
        paying = {"div_yield": 0.04, "d_div_growth": 0.08, "d_payout": 0.5, "d_nocut": 15}
        assert level("dividend_income", **paying) == level("dividend_growth", **paying) == "kandidat"
        assert level("dividend_income", **{**paying, "div_yield": 0.02}) == "nein"
        assert level("dividend_growth", **{**paying, "d_nocut": 4}) == "nein"
        assert level("dividend_income", **{**paying, "d_stab": 0.55, "d_exp_lo": 0.065}) == "kandidat"  # gelockerte Schwellen


class TestReasons:
    def test_warning_signs_are_named(self):
        _, contra = kandidat.reasons({**GOOD, "d_warn": 3, "d_rev90": -0.05, "momentum": -0.1, "d_mom121": -0.2})
        assert contra == ["Gewinnschätzungen fallen (−5 %)", "Kurstrend zeigt nach unten",
                          "Analysten erwarten deutlich langsameres Wachstum als bisher"]

    def test_growth_from_a_tiny_base_is_flagged(self):
        pro, contra = kandidat.reasons({**GOOD, "d_growth": 1.55})
        assert any("verzerrt" in c for c in contra) and not any("wuchs" in p for p in pro)

    def test_short_history_makes_no_claims_about_stability_and_growth(self):
        pro, contra = kandidat.reasons({**GOOD, "d_years": 3.0, "d_stab": 0.99, "d_growth": 0.3})
        assert not any("Stabilität" in t or "wuchs" in t for t in pro + contra)

    def test_a_candidate_without_objections_shows_its_weakest_point(self):
        a = kandidat.assess({**GOOD, "d_exp_lo": 0.081})
        assert a["contra"] == [] and "8,1 %" in a["weak"]


    def test_a_flat_year_is_no_objection(self):
        assert kandidat.reasons({**GOOD, "d_mom121": -0.003})[1] == []
        assert kandidat.reasons({**GOOD, "d_mom121": -0.08})[1] == ["Kurs über zwölf Monate gefallen"]


class TestLists:
    rows = [
        {**GOOD, "symbol": "A", "d_exp_lo": 0.10}, {**GOOD, "symbol": "B", "d_exp_lo": 0.14},
        {**GOOD, "symbol": "C", "d_exp_lo": 0.15, "d_pio": 3}, {**GOOD, "symbol": "TEUER", "d_dev": 0.2, "tr": 0},
        {**GOOD, "symbol": "TREND", "momentum": -0.02}, {**GOOD, "symbol": "KURZ", "d_years": 3.0},
        {**GOOD, "symbol": "KURZTEUER", "d_years": 3.0, "score_value": 20}, {**GOOD, "symbol": "SCHWACH", "d_stab": 0.2},
    ]

    def test_order_and_membership(self):
        out = kandidat.build(self.rows)
        assert [x["symbol"] for x in out["kandidaten"]] == ["B", "A", "C"]  # C hat ein Gegenargument
        assert [x["symbol"] for x in out["warten"]] == ["TREND", "TEUER"]
        assert [x["symbol"] for x in out["kurz"]] == ["KURZ"]

    def test_funnel_only_shrinks(self):
        out = kandidat.build(self.rows)
        assert out["funnel"] == {"alle": 8, "daten": 6, "qualitaet": 5, "preis": 4, "kandidat": 3}
        assert out["funnel_tr"]["alle"] == 7

    def test_limit_counts_tradable_and_others_separately(self):
        items = [{"symbol": str(i), "tr": i % 2} for i in range(10)]
        assert [x["symbol"] for x in kandidat._limit(items, 2)] == ["0", "1", "2", "3"]


def test_endpoint(monkeypatch):
    client = server.app.test_client()
    monkeypatch.setattr(world, "candidates", lambda s: {"strategy": s, "kandidaten": []})
    assert client.get("/api/kandidaten").get_json()["strategy"] == "earnings_growth"
    assert client.get("/api/kandidaten?strategie=dividend_income").get_json()["strategy"] == "dividend_income"
    assert client.get("/api/kandidaten?strategie=quatsch").status_code == 400
    monkeypatch.setattr(world, "candidates", lambda s: None)
    assert client.get("/api/kandidaten").status_code == 404
