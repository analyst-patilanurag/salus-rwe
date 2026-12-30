import copy

import duckdb
import numpy as np
import pandas as pd
import pytest
from lifelines import CoxPHFitter

from data import simulate_treatment as st

PARAMS = st.load_params()
COVARIATES = ["sglt2", "kidney_disease", "heart_disease", "female", "decades"]


def make_eligible(n, seed=1):
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2015-01-01")
    sick = lambda share: pd.Series(np.where(rng.random(n) < share, start, pd.NaT))  # noqa: E731
    return pd.DataFrame(
        {
            "patient_id": [f"p{i:06d}" for i in range(n)],
            "birth_date": start - pd.to_timedelta(rng.integers(30 * 365, 85 * 365, n), unit="D"),
            "female": rng.random(n) < 0.5,
            "kidney_date": pd.to_datetime(sick(0.2)),
            "heart_date": pd.to_datetime(sick(0.3)),
            "eligible_from": start,
            "follow_up_end": pd.Timestamp("2025-12-31"),
        }
    )


@pytest.fixture(scope="module")
def simulated():
    return st.simulate(make_eligible(3000), PARAMS)


@pytest.mark.parametrize("true_hr", [1.0, 0.7])
def test_true_effect_is_recovered_from_stop_times(true_hr):
    params = copy.deepcopy(PARAMS)
    params["persistence"]["true_hazard_ratio_sglt2"] = true_hr
    rng = np.random.default_rng(7)
    df = st.draw_starts(make_eligible(20_000), params, rng)
    df["sglt2"] = rng.random(len(df)) < st.sglt2_probability(df, params)
    df["stop_day"] = st.draw_stop_days(df, params, rng)
    df["decades"] = df["age"] / 10
    df["stopped"] = 1
    model = CoxPHFitter().fit(
        df[[*COVARIATES, "stop_day", "stopped"]].astype(float), "stop_day", "stopped"
    )
    assert model.params_["sglt2"] == pytest.approx(np.log(true_hr), abs=0.05)
    assert model.params_["kidney_disease"] == pytest.approx(0.35, abs=0.06)


def test_same_seed_gives_same_data(simulated):
    starters, fills = st.simulate(make_eligible(3000), PARAMS)
    pd.testing.assert_frame_equal(starters, simulated[0])
    pd.testing.assert_frame_equal(fills, simulated[1])


def test_start_dates_and_fills_stay_inside_their_limits(simulated):
    starters, fills = simulated
    assert (starters["start_date"] >= starters["eligible_from"]).all()
    assert (starters["start_date"] <= pd.Timestamp("2024-12-31")).all()
    first = fills.groupby("patient_id")["fill_date"].min()
    truth = starters.set_index("patient_id")
    assert (first == truth["start_date"]).all()
    joined = fills.join(truth[["start_date", "stop_day", "follow_up_end"]], on="patient_id")
    assert (joined["fill_date"] <= joined["follow_up_end"]).all()
    assert ((joined["fill_date"] - joined["start_date"]).dt.days <= joined["stop_day"]).all()


def test_each_patient_has_one_class_product_and_supply_without_overlap(simulated):
    _, fills = simulated
    per_patient = fills.groupby("patient_id")[["drug_class", "product", "days_supply"]].nunique()
    assert (per_patient == 1).all().all()
    ends = fills["fill_date"] + pd.to_timedelta(fills["days_supply"], unit="D")
    gap = (fills.groupby("patient_id")["fill_date"].shift(-1) - ends).dt.days.dropna()
    assert gap.min() >= 0
    assert 0.005 < (gap > 60).mean() < 0.05


def test_choice_follows_published_odds():
    base = {"age": 40.0, "female": False, "kidney_disease": False, "heart_disease": False}
    base["start_date"] = pd.Timestamp("2019-06-01")
    rows = [base, base | {"kidney_disease": True}, base | {"age": 80.0}]
    rows += [base | {"start_date": pd.Timestamp("2023-06-01")}]
    p = st.sglt2_probability(pd.DataFrame(rows), PARAMS)
    odds = p / (1 - p)
    assert odds[1] / odds[0] == pytest.approx(0.57)
    assert odds[2] / odds[0] == pytest.approx(0.42)
    assert odds[3] == pytest.approx(odds[0])  # flat after 2019


def write_synthea(folder):
    csv = folder / "batch_000" / "csv"
    csv.mkdir(parents=True)
    (csv / "patients.csv").write_text(
        "Id,BIRTHDATE,DEATHDATE,GENDER\n"
        "ok,1960-01-01,,F\ndied,1960-01-01,2014-06-01,M\nyoung,2005-01-01,,M\nnodm,1960-01-01,,M\n"
    )
    ids = ("ok", "died", "young", "nodm")
    t = "2010-01-01T00:00:00Z"
    (csv / "encounters.csv").write_text("PATIENT,START\n" + "".join(f"{i},{t}\n" for i in ids))
    (csv / "medications.csv").write_text(
        "PATIENT,START,STOP,CODE\n" + "".join(f"{i},{t},,860975\n" for i in ids)
    )
    (csv / "conditions.csv").write_text(
        "PATIENT,START,CODE\n"
        + "".join(f"{i},2010-01-01,44054006\n" for i in ids[:3])
        + "ok,2018-01-01,127013003\nnodm,2010-01-01,414545008\n"
    )


def test_load_eligible_applies_entry_rules(tmp_path):
    write_synthea(tmp_path)
    df = st.load_eligible(duckdb.connect(), tmp_path, PARAMS).set_index("patient_id")
    assert list(df.index) == ["ok", "young"]  # one died before 2015, one has no diabetes
    assert df.loc["ok", "eligible_from"] == pd.Timestamp("2015-01-01")
    assert df.loc["ok", "kidney_date"] == pd.Timestamp("2018-01-01")
    assert df.loc["young", "eligible_from"] == pd.Timestamp("2023-01-01")  # 18th birthday


def test_lookup_products_rejects_missing_names(tmp_path):
    concepts = tmp_path / "CONCEPT.csv"
    header = "concept_name\tvocabulary_id\tconcept_class_id\tstandard_concept\tconcept_code\n"
    names = PARAMS["products"]["sglt2"] + PARAMS["products"]["dpp4"]
    rows = [f"{n}\tRxNorm\tClinical Drug\tS\t{i}\n" for i, n in enumerate(names)]
    concepts.write_text(header + "".join(rows))
    codes = st.lookup_products(duckdb.connect(), concepts, PARAMS)
    assert codes[names[0]] == "0"
    concepts.write_text(header + "".join(rows[1:]))
    with pytest.raises(ValueError, match="one RxNorm code"):
        st.lookup_products(duckdb.connect(), concepts, PARAMS)
