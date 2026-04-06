# Methodology — Bank Loan Default Risk Dashboard

## 1. KRI Formulas

### 1.1 Default Rate (KRI-1)

$$
\text{Default Rate} = \frac{\text{COUNT}(\text{is\_default} = \text{TRUE})}{\text{COUNT}(*)}
$$

- **Computed for**: grade, term, purpose, state, FICO band, overall
- **Time granularity**: by quarter and all-time
- **Thresholds**: GREEN < 10%, AMBER 10%–20%, RED >= 20%

### 1.2 Loss Given Default — LGD (KRI-2)

$$
\text{LGD} = 1 - \frac{\sum \text{recoveries}}{\sum \text{funded\_amnt}} \quad \text{(where is\_default = TRUE)}
$$

- **Computed for**: by grade and overall (all-time)
- **Thresholds**: GREEN < 60%, AMBER 60%–80%, RED >= 80%
- **Interpretation**: Proportion of exposure lost after accounting for recoveries

### 1.3 Portfolio Concentration — HHI (KRI-3)

$$
\text{HHI} = \sum_{i=A}^{G} \left( \frac{\text{loans in grade}_i}{\text{total loans}} \right)^2
$$

- **Computed for**: overall portfolio (single value)
- **Thresholds**: GREEN < 0.15, AMBER 0.15–0.25, RED >= 0.25
- **Interpretation**: Herfindahl-Hirschman Index measures grade concentration; values closer to 1 indicate over-concentration

### 1.4 Expected Loss (KRI-4)

$$
\text{Expected Loss} = \text{PD} \times \text{LGD} \times \text{EAD}
$$

Where:
- PD = default rate for the segment
- LGD = loss given default for the grade
- EAD = average `funded_amnt` for the segment (Exposure at Default)

- **Computed for**: by grade (all-time)
- **Thresholds**: Informational (no threshold)

### 1.5 Average DTI (KRI-5)

$$
\text{Avg DTI} = \text{AVG}(\text{dti}) \quad \text{per segment}
$$

- **Computed for**: by grade (all-time)
- **Thresholds**: GREEN < 15, AMBER 15–25, RED >= 25
- **Interpretation**: Proxy for borrower leverage; higher DTI indicates greater debt burden

### 1.6 Delinquency Rate (KRI-6)

$$
\text{Delinquency Rate} = \frac{\text{COUNT(Late 31-120 + Late 16-30 + In Grace Period)}}{\text{COUNT}(*)}
$$

- **Computed for**: by grade (all-time)
- **Thresholds**: GREEN < 5%, AMBER 5%–10%, RED >= 10%
- **Interpretation**: Early warning indicator; delinquencies often precede defaults

### 1.7 Average Interest Rate (KRI-7)

$$
\text{Avg Interest Rate} = \text{AVG}(\text{int\_rate}) \quad \text{per grade}
$$

- **Computed for**: by grade (all-time)
- **Thresholds**: Informational (confirms risk-return alignment)

### 1.8 Loan Volume (KRI-8)

$$
\text{Loan Volume} = \text{COUNT}(*) \quad \text{per quarter}
$$

- **Computed for**: overall by quarter
- **Thresholds**: Informational (tracks origination trends)

---

## 2. Threshold Definitions and Rationale

| KRI | Green | Amber | Red | Rationale |
|---|---|---|---|---|
| Default Rate | < 10% | 10%–20% | >= 20% | 10% is a common industry threshold for consumer lending portfolios; above 20% signals severe credit deterioration |
| LGD | < 60% | 60%–80% | >= 80% | Aligned with Basel II/III loss severity benchmarks for unsecured consumer credit |
| HHI | < 0.15 | 0.15–0.25 | >= 0.25 | Regulatory convention: HHI < 0.15 = unconcentrated, 0.15–0.25 = moderately concentrated, >= 0.25 = highly concentrated |
| Avg DTI | < 15 | 15–25 | >= 25 | CFPB Qualified Mortgage threshold is 43%; 15–25 represents moderate borrower leverage |
| Delinquency Rate | < 5% | 5%–10% | >= 10% | Industry standard early-warning thresholds for consumer lending |

---

## 3. Data Cleaning Rules

Rules are applied **sequentially** (order matters for overlap handling):

| Rule | Check | Action | Rationale |
|---|---|---|---|
| 1 | `annual_inc IS NULL` | Quarantine | Cannot assess borrower capacity |
| 2 | `annual_inc <= 0` | Quarantine | Invalid for a lending product |
| 3 | `dti IS NULL` | Impute median by grade | Preserves records; median is robust to outliers |
| 4 | `dti > 60 OR dti < 0` | Quarantine | Below 0 is a data error; above 60% exceeds CFPB QM guidelines |
| 5 | `fico_avg IS NULL` | Quarantine | Cannot assess creditworthiness |
| 6 | `fico_avg < 300 OR > 850` | Quarantine | Outside valid FICO score range |
| 7 | `int_rate IS NULL` | Quarantine | Critical pricing field |
| 8 | `grade IS NULL` | Quarantine | Required for risk segmentation |
| 9 | Loan status not in target set | Quarantine | "Does not meet credit policy" records removed; stored for audit trail |
| 10 | `annual_inc > $1,000,000` | Flag (retain) | Outlier retained for analysis; flagged for awareness |

---

## 4. Vintage Cohort Analysis

Loans are grouped by their **origination year** (the "vintage"). For each vintage, the cumulative default rate is computed across subsequent quarters:

$$
\text{Cumulative Default Rate}_{vintage,q} = \frac{\sum_{t=0}^{q} \text{defaults}_{vintage,t}}{\sum_{t=0}^{q} \text{loans}_{vintage,t}}
$$

This produces "default curves" showing how each vintage's credit quality evolves over time, enabling comparison of underwriting quality across origination cohorts.

---

## 5. Rolling 4-Quarter Average

A 4-quarter (1-year) rolling average of the overall default rate smooths quarterly volatility:

$$
\text{Rolling 4Q}_q = \frac{1}{4} \sum_{i=q-3}^{q} \text{Default Rate}_i
$$

Requires a minimum of 4 quarters of data before the first value is produced.

---

## 6. Variance Decomposition

Quarter-over-quarter (QoQ) variance is computed for default rate and expected loss:

$$
\Delta_{\text{abs}} = \text{Value}_{\text{current}} - \text{Value}_{\text{prior}}
$$

$$
\Delta_{\%} = \frac{\Delta_{\text{abs}}}{\text{Value}_{\text{prior}}} \times 100
$$

- **Direction**: UP if $\Delta_{\text{abs}} > 0.001$, DOWN if $< -0.001$, FLAT otherwise
- Computed for: default rate by grade and overall, expected loss by grade

---

## 7. Assumptions

1. **Default definition**: A loan is considered defaulted if its `loan_status` is "Charged Off" or "Default." Loans currently in "Late" or "In Grace Period" are not treated as defaults but contribute to the delinquency rate.
2. **Point-in-time snapshot**: The dataset is a point-in-time snapshot; "Current" loans may eventually default. Default rates therefore represent a lower bound for incomplete vintages.
3. **EAD proxy**: `funded_amnt` is used as the Exposure at Default, which assumes full drawdown.
4. **LGD calculation**: Uses post-charge-off `recoveries` only; does not account for cure rates or workout costs.
5. **FICO score**: The average of `fico_range_low` and `fico_range_high` is used as a point estimate.
6. **Issue date**: Set to the first of the month since Lending Club only reports month and year.
