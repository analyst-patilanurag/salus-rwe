"""Smoke tests: the installed stack works together on this machine."""

import duckdb
import pandas as pd
from lifelines import KaplanMeierFitter


def test_duckdb_returns_dataframe_for_parameterized_query():
    con = duckdb.connect(":memory:")
    df = con.execute("SELECT i FROM range(5) t(i) WHERE i >= ?", [3]).df()
    assert df["i"].tolist() == [3, 4]


def test_lifelines_kaplan_meier_matches_hand_calculation():
    # Events at t=1 and t=3, censored at t=2: S(3) = (1 - 1/3) * (1 - 1/1) = 0
    data = pd.DataFrame({"time": [1, 2, 3], "event": [1, 0, 1]})
    km = KaplanMeierFitter().fit(data["time"], data["event"])
    assert abs(km.predict(1) - 2 / 3) < 1e-9
    assert abs(km.predict(3)) < 1e-9
