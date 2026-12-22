"""Datenlücken der kostenlosen Quellen: Ersatzwerte, ehrliche Texte und der Wächter im täglichen Workflow."""

import gzip
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from aktientool import deep, service
from aktientool.analysis import summary, valuation
from aktientool.sources import fx, yahoo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import datenpruefung  # noqa: E402


def statements(**extra):
    """Jahresabschlüsse, wie Yahoo sie im Dezember 2026 lieferte: ohne Gewinn je Aktie und Aktienzahl."""
    return {f"{y}-09-30": {"net_income": 100.0 + 10 * i, "ocf": 150.0, "shares_out": 50.0, **extra}
            for i, y in enumerate(range(2022, 2026))}


class TestFillPerShare:
    def test_missing_eps_and_shares_come_from_balance_sheet(self):
        annual = statements()
        assert service.merge_annual(statements(), "EUR", [], fx.Converter("EUR")) == []  # so fielen alle Jahre weg
        assert yahoo.fill_per_share(annual, []) == list(annual)
        rows = service.merge_annual(annual, "EUR", [], fx.Converter("EUR"))
        assert [r["eps"] for r in rows] == pytest.approx([2.0, 2.2, 2.4, 2.6])
        assert rows[0]["ocf_ps"] == pytest.approx(3.0)

    def test_reported_values_win(self):
        annual = statements(eps=9.0, shares=40.0)
        assert yahoo.fill_per_share(annual, []) == []
        assert all(f["eps"] == 9.0 and f["shares"] == 40.0 for f in annual.values())

    def test_older_balance_sheets_are_adjusted_for_a_later_split(self):
        annual = statements()
        annual["2024-09-30"]["shares_out"] = annual["2025-09-30"]["shares_out"] = 505.0
        yahoo.fill_per_share(annual, [["2024-06-10", 10.0]])
        assert annual["2022-09-30"]["shares"] == pytest.approx(500.0)
        assert annual["2022-09-30"]["eps"] == pytest.approx(0.2)

    def test_already_adjusted_balance_sheets_stay_unchanged(self):
        annual = statements()
        yahoo.fill_per_share(annual, [["2024-06-10", 10.0]])
        assert annual["2022-09-30"]["shares"] == pytest.approx(50.0)

    def test_without_balance_sheet_nothing_is_invented(self):
        annual = {"2025-12-31": {"net_income": 10.0, "ocf": 12.0}}
        assert yahoo.fill_per_share(annual, []) == [] and "eps" not in annual["2025-12-31"]


class TestNoData:
    close = pd.Series(100.0, index=pd.bdate_range("2020-01-01", "2026-12-01"))

    def test_missing_statements_are_not_called_losses(self):
        v = valuation.build(self.close, 100.0, [], {"eps": 5.0}, {})
        assert v["available"] is False and v["no_data"] is True
        assert "fehlen" in v["reason"] and "positiv" not in v["reason"]
        text = summary.build({"stability": None, "growth": None}, None, 0.05, [], None, True)["text"]
        assert "fehlen derzeit die Jahresabschlüsse" in text and "überwiegend positiv" not in text

    def test_real_losses_keep_their_reason(self):
        annual = [{"end": pd.Timestamp(year=2018 + i, month=12, day=31), "eps": -1.0, "eps_adj": None, "ocf_ps": None} for i in range(7)]
        v = valuation.build(self.close, 100.0, annual, {"eps": -1.0}, {})
        assert v["no_data"] is False and "positiv" in v["reason"]

    def test_list_shows_no_scores_without_statements(self):
        row = {"price": 10.0}
        deep.merge_into(row, {"years": 0.0, "src": "Yahoo", "sc_eg": 1, "sc_dg": 1, "sc_inc": 3, "pio": 7, "t": 1})
        assert row["d_nodata"] == 1 and row["d_pio"] == 7
        assert not {"d_sc_eg", "d_sc_dg", "d_sc_inc"} & row.keys()

    def test_loss_makers_keep_their_scores(self):
        row = {"price": 10.0}
        deep.merge_into(row, {"years": 3.0, "loss": True, "src": "Yahoo", "sc_eg": 1, "t": 1})
        assert "d_nodata" not in row and row["d_sc_eg"] == 1


class TestRefreshOrder:
    def test_entries_without_statements_are_renewed_first(self, monkeypatch):
        now = 1_000_000.0
        old = {"t": now, "v": 3, "years": 0.0}
        assert not deep._is_fresh(old, now)
        assert deep._is_fresh({"t": now, "v": 3, "years": 10.0}, now)  # vollständige Einträge gelten weiter
        assert deep._is_fresh({"t": now, "v": deep.VERSION, "years": 0.0}, now)  # nicht jede Nacht erneut
        seen = []
        monkeypatch.setattr(deep, "_load", lambda: store)
        monkeypatch.setattr(deep, "_run", lambda universe: seen.extend(u["symbol"] for u in universe))
        store = {"rows": {"GROSS": {"t": now, "v": 3, "years": 10.0}, "LUECKE": old}, "paused": False}
        monkeypatch.setattr(deep, "_store", store)
        deep.run_for([{"symbol": s} for s in ("GROSS", "MITTEL", "LUECKE")], 1)
        assert seen == ["MITTEL", "LUECKE", "GROSS"]


class TestWatchdog:
    def write(self, folder, day, with_stability):
        (folder / "snapshots").mkdir(exist_ok=True)
        stocks = [{"symbol": str(i), "price": 1.0, **({"d_stab": 0.8} if i < with_stability else {})} for i in range(100)]
        (folder / "snapshots" / f"{day}.json.gz").write_bytes(gzip.compress(json.dumps({"stocks": stocks}).encode()))

    def test_sudden_drop_is_reported(self, tmp_path):
        self.write(tmp_path, "2026-12-04", 87)
        self.write(tmp_path, "2026-12-05", 71)
        (problem,) = datenpruefung.check(tmp_path)
        assert "Gewinnstabilität" in problem and "71%" in problem

    def test_small_changes_and_recovery_are_fine(self, tmp_path):
        for day, n in (("2026-12-04", 87), ("2026-12-05", 84), ("2026-12-06", 95)):
            self.write(tmp_path, day, n)
        assert datenpruefung.check(tmp_path) == []

    def test_many_fresh_entries_without_statements(self):
        now = 1_000_000.0
        rows = {str(i): {"t": now, "years": 0.0 if i < 40 else 3.0} for i in range(100)}
        assert "40%" in datenpruefung.missing_statements(rows, now)
        assert datenpruefung.missing_statements(dict(list(rows.items())[40:]), now) is None
        assert datenpruefung.missing_statements(rows, now + 3 * 86400) is None  # nichts frisch analysiert
