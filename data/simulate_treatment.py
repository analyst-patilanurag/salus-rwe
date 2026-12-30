"""Simulate add-on diabetes treatment for Synthea's metformin users.

Synthea has almost no SGLT2 or DPP-4 use, so starts, drug choice, stopping and refills are simulated
with a known true effect. Assumptions: data/treatment_params.toml and
docs/simulator_assumptions.md. Usage: python data/simulate_treatment.py
"""

import argparse
import tomllib
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent
PARAMS = DATA_DIR / "treatment_params.toml"

# One row per metformin user with type 2 diabetes: when they become eligible, when follow-up ends,
# and when each condition that affects treatment was first recorded.
ELIGIBLE_SQL = """
WITH metformin AS (
    SELECT PATIENT AS patient_id,
           min(CAST(left(START, 10) AS DATE)) AS first_metformin,
           max(coalesce(CAST(left(STOP, 10) AS DATE), $study_end)) AS last_metformin
    FROM read_csv($medications, header = true, all_varchar = true)
    WHERE CODE = $metformin
    GROUP BY 1
),
conditions AS (
    SELECT PATIENT AS patient_id,
           min(CAST(left(START, 10) AS DATE)) FILTER (CODE = $type_2_diabetes) AS diabetes_date,
           min(CAST(left(START, 10) AS DATE)) FILTER (CODE = $kidney_disease) AS kidney_date,
           min(CAST(left(START, 10) AS DATE)) FILTER (CODE = $heart_disease) AS heart_date
    FROM read_csv($conditions, header = true, all_varchar = true)
    GROUP BY 1
),
visits AS (
    SELECT PATIENT AS patient_id, min(CAST(left(START, 10) AS DATE)) AS first_visit
    FROM read_csv($encounters, header = true, all_varchar = true)
    GROUP BY 1
),
patients AS (
    SELECT Id AS patient_id, CAST(BIRTHDATE AS DATE) AS birth_date,
           CAST(DEATHDATE AS DATE) AS death_date, GENDER = 'F' AS female
    FROM read_csv($patients, header = true, all_varchar = true)
),
windows AS (
    SELECT patient_id, birth_date, female, kidney_date, heart_date,
           CAST(greatest($study_start,
                         first_metformin + CAST($days_after_metformin AS INTEGER),
                         first_visit + CAST($days_after_first_visit AS INTEGER),
                         diabetes_date,
                         birth_date + to_years(CAST($min_age AS INTEGER))
           ) AS DATE) AS eligible_from,
           least(coalesce(death_date, $study_end), last_metformin, $study_end) AS follow_up_end
    FROM metformin
    JOIN conditions USING (patient_id)
    JOIN visits USING (patient_id)
    JOIN patients USING (patient_id)
    WHERE diabetes_date IS NOT NULL
)
SELECT * FROM windows WHERE eligible_from < follow_up_end ORDER BY patient_id
"""

PRODUCT_SQL = """
SELECT concept_name AS product, concept_code AS code
FROM read_csv($concepts, delim = '\t', header = true, quote = '', all_varchar = true)
WHERE vocabulary_id = 'RxNorm' AND concept_class_id = 'Clinical Drug' AND standard_concept = 'S'
  AND list_contains($names, concept_name)
"""


def load_params(path: Path = PARAMS) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def load_eligible(con: duckdb.DuckDBPyConnection, synthea_dir: Path, params: dict) -> pd.DataFrame:
    rules, codes = params["eligibility"], params["source_codes"]
    names = ("medications", "conditions", "encounters", "patients")
    query_params = {name: f"{synthea_dir.as_posix()}/*/csv/{name}.csv" for name in names}
    query_params |= {k: v for k, v in rules.items() if k != "last_start"}
    query_params |= {k: v for k, v in codes.items() if k != "replaced_add_ons"}
    df = con.execute(ELIGIBLE_SQL, query_params).df()
    for column in ("birth_date", "kidney_date", "heart_date", "eligible_from", "follow_up_end"):
        df[column] = pd.to_datetime(df[column])
    return df


def lookup_products(con: duckdb.DuckDBPyConnection, concepts: Path, params: dict) -> dict[str, str]:
    """Map product name to RxNorm code, failing loudly if any name is missing or ambiguous."""
    names = params["products"]["sglt2"] + params["products"]["dpp4"]
    found = con.execute(PRODUCT_SQL, {"concepts": concepts.as_posix(), "names": names}).df()
    if sorted(found["product"]) != sorted(names):
        raise ValueError(f"Expected one RxNorm code per product, found: {found.to_dict('records')}")
    return dict(zip(found["product"], found["code"], strict=True))


def draw_starts(eligible: pd.DataFrame, params: dict, rng: np.random.Generator) -> pd.DataFrame:
    """Draw a start date for each patient; keep those in time. Covariates are as of then."""
    wait_years = rng.exponential(1 / params["start"]["rate_per_year"], len(eligible))
    df = eligible.copy()
    df["start_date"] = df["eligible_from"] + pd.to_timedelta(
        np.floor(wait_years * 365.25), unit="D"
    )
    last_start = pd.Timestamp(params["eligibility"]["last_start"])
    df = df[(df["start_date"] < df["follow_up_end"]) & (df["start_date"] <= last_start)]
    df = df.reset_index(drop=True)
    df["age"] = (df["start_date"] - df["birth_date"]).dt.days / 365.25
    df["kidney_disease"] = df["kidney_date"] <= df["start_date"]
    df["heart_disease"] = df["heart_date"] <= df["start_date"]
    return df


def sglt2_probability(starters: pd.DataFrame, params: dict) -> np.ndarray:
    p, age = params["choice"], starters["age"]
    age_odds = np.select(
        [age < 45, age < 65, age < 75], [1.0, p["age_45_64"], p["age_65_74"]], p["age_75_plus"]
    )
    year = np.minimum(starters["start_date"].dt.year, p["reference_year"])
    log_odds = (
        p["intercept_log_odds"]
        + np.log(age_odds)
        + np.log(p["female"]) * starters["female"]
        + np.log(p["kidney_disease"]) * starters["kidney_disease"]
        + np.log(p["heart_disease"]) * starters["heart_disease"]
        + p["log_odds_per_year"] * (year - p["reference_year"])
    )
    return (1 / (1 + np.exp(-log_odds))).to_numpy()


def draw_stop_days(starters: pd.DataFrame, params: dict, rng: np.random.Generator) -> np.ndarray:
    """Weibull survival, S(t) = exp(-rate * HR * t^shape), solved for t."""
    p = params["persistence"]
    log_hr = (
        np.log(p["true_hazard_ratio_sglt2"]) * starters["sglt2"]
        + p["log_hr_kidney_disease"] * starters["kidney_disease"]
        + p["log_hr_heart_disease"] * starters["heart_disease"]
        + p["log_hr_female"] * starters["female"]
        + p["log_hr_per_10_years"] * (starters["age"] - 60) / 10
    )
    hazard = p["baseline_rate"] * np.exp(log_hr)
    years = (rng.exponential(1, len(starters)) / hazard) ** (1 / p["shape"])
    return (years * 365.25).to_numpy()


def draw_fills(starters: pd.DataFrame, params: dict, rng: np.random.Generator) -> pd.DataFrame:
    """Refill until the patient stops or follow-up ends. The first fill is on the start date."""
    p = params["refills"]
    n = len(starters)
    supply = rng.choice(p["days_supply"], n)
    mean_delay = rng.exponential(p["mean_delay_days"], n)
    follow_up = (starters["follow_up_end"] - starters["start_date"]).dt.days.to_numpy()
    last_day = np.minimum(starters["stop_day"].to_numpy(), follow_up)
    low, high = p["long_gap_days"]

    rows, days = [], []
    for i in range(n):
        long_gap_chance = p["long_gap_chance_per_30_days"] * supply[i] / 30
        day = 0
        while day <= last_day[i]:
            rows.append(i)
            days.append(day)
            if rng.random() < long_gap_chance:
                gap = int(rng.integers(low, high, endpoint=True))
            else:
                gap = int(rng.exponential(mean_delay[i]))
            day += int(supply[i]) + gap

    fills = starters.loc[rows, ["patient_id", "drug_class", "product"]].reset_index(drop=True)
    start = starters["start_date"].to_numpy()[rows]
    fills["fill_date"] = pd.to_datetime(start) + pd.to_timedelta(days, unit="D")
    fills["days_supply"] = supply[rows]
    return fills


def simulate(
    eligible: pd.DataFrame, params: dict, randomize: bool = False
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (starters with their true stop day, fills).

    randomize=True assigns the drug by coin flip, which gives the benchmark the study is judged by.
    """
    rng = np.random.default_rng(params["seed"])
    starters = draw_starts(eligible, params, rng)
    chance = np.full(len(starters), 0.5) if randomize else sglt2_probability(starters, params)
    starters["sglt2"] = rng.random(len(starters)) < chance
    starters["drug_class"] = np.where(starters["sglt2"], "sglt2", "dpp4")
    pick = rng.random(len(starters))
    products = params["products"]
    starters["product"] = [
        products[c][int(u * len(products[c]))]
        for c, u in zip(starters["drug_class"], pick, strict=True)
    ]
    starters["stop_day"] = draw_stop_days(starters, params, rng)
    return starters, draw_fills(starters, params, rng)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthea", type=Path, default=DATA_DIR / "raw" / "synthea")
    parser.add_argument("--concepts", type=Path, default=DATA_DIR / "vocab" / "CONCEPT.csv")
    parser.add_argument("--out", type=Path, default=DATA_DIR / "raw" / "treatment")
    args = parser.parse_args()

    params = load_params()
    con = duckdb.connect()
    codes = lookup_products(con, args.concepts, params)
    starters, fills = simulate(load_eligible(con, args.synthea, params), params)
    fills["code"] = fills["product"].map(codes)

    args.out.mkdir(parents=True, exist_ok=True)
    fills.to_csv(args.out / "fills.csv", index=False)
    # The hidden truth, kept for checking the simulator. The study must never read it.
    starters.to_csv(args.out / "truth.csv", index=False)
    print(f"{len(starters)} starters, {len(fills)} fills written to {args.out}")
    print(starters["drug_class"].value_counts().to_string())


if __name__ == "__main__":
    main()
