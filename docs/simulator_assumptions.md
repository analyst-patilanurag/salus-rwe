# Treatment simulator: assumptions

**Status: approved 2026-12-29. Built in `data/simulate_treatment.py`, with all values in
`data/treatment_params.toml`.**

Synthea has almost no add-on diabetes treatment, so we simulate it. Everything here is chosen by us.
The study tests whether the methods recover a known effect; it says nothing about the real drugs.

Basis is marked **[P]** published, **[C]** calibrated to published figures, or **[A]** our assumption.

## 1. Who starts an add-on, and when

| Assumption | Value | Basis |
| --- | --- | --- |
| Source patients | Metformin users with type 2 diabetes, age 18+ | Study design |
| Eligible from | Latest of: 2015-01-01, 90 days after first metformin, 365 days after first visit, first type 2 diabetes record, 18th birthday | [A] |
| Rate of starting an add-on | 25% per year | [A] |
| Last start date | 2024-12-31, so 12 months of data remain | [A] |
| Existing Synthea add-ons | Canagliflozin and liraglutide records removed (41 patients or fewer) | [A] |

## 2. Which drug they start

Relative odds of an SGLT2 inhibitor over a DPP-4 inhibitor. This creates the confounding that matching
must remove.

| Characteristic | Relative odds | Basis |
| --- | --- | --- |
| Age 45-64 / 65-74 / 75+ (vs under 45) | 0.88 / 0.73 / 0.42 | [P] McCoy 2021 |
| Female | 0.85 | [P] McCoy 2021 |
| Diabetic kidney disease | 0.57 | [P] McCoy 2021, nephropathy |
| Ischemic heart disease | 1.05 | [P] McCoy 2021, for myocardial infarction (not significant there) |
| Each year up to 2019 | 1.22 | [C] McCoy 2021: 2.17 for 2019 vs 2016 |
| After 2019 | No further change | [A] |
| Intercept (log odds) | 0.35, giving about 40% SGLT2 | [A] |

Within each class, patients get one of three products with equal chance [A]: canagliflozin 100 mg,
dapagliflozin 10 mg or empagliflozin 10 mg; linagliptin 5 mg, saxagliptin 5 mg or sitagliptin 100 mg.
Codes are looked up by name in the Athena RxNorm vocabulary.

## 3. How long they stay on it

| Assumption | Value | Basis |
| --- | --- | --- |
| **True hazard ratio for stopping, SGLT2 vs DPP-4** | **0.70** | [A], see below |
| Shape of stopping over time | Weibull, shape 0.8: stopping is most likely early | [A] |
| Baseline rate | 0.30 (time in years) | [C] |
| Hazard ratio, diabetic kidney disease | 1.42 | [A] |
| Hazard ratio, ischemic heart disease | 1.22 | [A] |
| Hazard ratio, female | 1.11 | [A] |
| Hazard ratio, per 10 years of age | 1.11 | [A] |

Published direction is mixed. In Stockholm, 50% of SGLT2 and 44% of DPP-4 users persisted (O'Hara 2024).
In Catalonia, SGLT2 users stopped more often: hazard ratio 1.43 (Vlacho 2021).

## 4. Refills

| Assumption | Value | Basis |
| --- | --- | --- |
| Days per fill | 30 or 90, half of patients each | [A] |
| Usual delay between fills | Averages 7 days, varies by patient | [C] |
| Long gap, then restart | 61-150 days, 1% chance per 30 days of supply | [A] |
| End of follow-up | Death, end of metformin, or 2025-12-31 | [A] |

Long gaps matter: the 60-day rule counts them as stopping even though the patient returns. That is a
realistic flaw in claims data and gives the 30-day and 90-day sensitivity analyses something to show.

## Feasibility check

80 simulated studies per row, about 1,395 starters and 490 matched pairs in each.

| True hazard ratio | Measured with the 60-day rule (benchmark) | Unmatched | Matched | Studies with p < 0.05 |
| --- | --- | --- | --- | --- |
| 0.70 | 0.83 | 0.75 | 0.81 | 81% |
| 0.80 | 0.87 | 0.81 | 0.86 | 56% |
| 1.00 (no effect) | 0.99 | 0.94 | 1.00 | 8% |

- **Correction, 2026-12-29:** each benchmark in this table came from one simulated group and is noisy. Ten
  large runs of the finished simulator (about 30,000 patients each) give **0.81** for the 60-day rule at
  a true ratio of 0.70, 0.83 for 30 days and 0.78 for 90 days. Use these in Phase 4.
- **Benchmark:** the same simulation with drug assigned at random to about 30,000 patients. The study
  should be judged against this, not the built-in 0.70, because long gaps and late refills blur the
  measured effect.
- **Matching works:** the largest imbalance fell from about 0.33 to 0.03, and every run was below 0.1.
  Unmatched results overstate the SGLT2 benefit.
- **Resulting 12-month figures at 0.70:** persistence 67% SGLT2, 62% DPP-4; PDC of 0.8 or more in 60%
  and 56%. Stockholm reported 57% and 53%, over a median of 2.8 years rather than 12 months.
- **Limits:** a rough prototype. With 80 runs, each percentage is uncertain by several points.

## Result of the actual run

1,379 starters (571 SGLT2, 808 DPP-4) and 30,072 fills. The hazard ratio was deliberately not
calculated at this stage.

| At start | SGLT2 | DPP-4 |
| --- | --- | --- |
| Mean age | 56.6 | 61.5 |
| Female | 55% | 51% |
| Diabetic kidney disease | 17% | 31% |
| Ischemic heart disease | 31% | 44% |

## Rules for honest use

- The random seed is fixed now, at 20261228. It is not changed after seeing results.
- All values live in one parameter file. A test checks that a true ratio of 1.0 gives no effect on
  average.
- The README, results page, app and assistant state that treatment is simulated with a known effect.

## Sources

- McCoy RG et al. Diabetes Care 2021;44(10):2302-2311. <https://pmc.ncbi.nlm.nih.gov/articles/PMC8929191>
  (reports relative risk ratios from multinomial regression, used here as odds ratios)
- O'Hara DV et al. Diabetes Res Clin Pract 2024 (abstract only read).
  <https://scholarlypublications.universiteitleiden.nl/handle/1887/4198398>
- Vlacho B et al. Front Endocrinol 2021;12:708372. <https://pmc.ncbi.nlm.nih.gov/articles/PMC8318034>
