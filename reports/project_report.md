# Bank Loan Default Risk Dashboard — Project Report

*Prepared for Risk Committee Review*

---

## 1. Executive Summary

This report presents the findings from a comprehensive credit risk analytics pipeline built on 2,247,943 Lending Club loan records spanning June 2007 to December 2018. The pipeline computes 8 key risk indicators (KRIs) across 6 risk dimensions, monitors threshold breaches using a red/amber/green framework, and delivers the results through an interactive dashboard and structured Excel reporting. The portfolio totals $33.78 billion in funded loans, with an overall default rate of 11.92% (AMBER status) and a portfolio concentration HHI of 0.2303 (AMBER), indicating moderate grade concentration risk.

---

## 2. Portfolio Overview

| Metric | Value |
|---|---|
| Total Loans (post-cleaning) | 2,247,943 |
| Total Funded Amount | $33.78 billion |
| Date Range | June 2007 — December 2018 |
| Default Count | 268,037 |
| Overall Default Rate | 11.92% |
| Loan Grades | A through G (7 grades) |
| Loan Purposes | 14 categories |
| U.S. States Covered | 51 (50 states + DC) |
| Loan Terms | 36 months and 60 months |

The portfolio is moderately concentrated in grades B and C, which together represent the largest share of originations. Grade A loans carry the lowest risk (3.3% default rate) while grades F and G exhibit default rates exceeding 35%.

---

## 3. Key Findings

### Finding 1: Steep Risk Gradient Across Grades
Default rates escalate sharply from Grade A (3.3%) to Grade G (38.2%) — a disparity exceeding 10x. Grade F loans default at 35.0%, more than 10 times the rate of Grade A. This confirms that Lending Club's letter-grade system is a strong predictor of credit outcomes, but the magnitude of the gap between investment-grade (A–B) and sub-prime (F–G) tiers signals significant tail risk in lower grades.

### Finding 2: High Loss Severity on Defaults
The overall Loss Given Default stands at 92.2% (RED status), indicating that once a loan defaults, nearly all funded principal is lost. LGD remains consistently high across all grades (ranging from 91% to 96%), suggesting limited recovery capacity regardless of the original risk tier. This amplifies the impact of every incremental increase in default probability.

### Finding 3: Portfolio Concentration in Mid-Grades
The Herfindahl-Hirschman Index is 0.2303 (AMBER), driven by heavy concentration in grades B and C. While this is below the RED threshold of 0.25, it is materially above the GREEN threshold of 0.15. Any deterioration in mid-grade performance would disproportionately impact overall portfolio health.

### Finding 4: Vintage Quality Variation
Vintage cohort analysis reveals that loans originated during 2007–2011 exhibit significantly higher cumulative default rates than post-2012 vintages, reflecting the impact of the financial crisis and subsequent tightening of underwriting standards. The 2007 vintage shows default rates exceeding 20%, while 2017–2018 vintages remain below 6% (though these are still maturing).

### Finding 5: Geographic Risk Concentration
Default rates vary meaningfully by state, with Mississippi (16.5%), Nebraska (15.3%), and Iowa (15.1%) exhibiting the highest rates, while states like Maine (9.1%) and Vermont (8.0%) remain in the GREEN zone. This geographic dispersion suggests regional economic conditions materially influence borrower repayment behavior.

---

## 4. KRI Performance

### Threshold Status Summary

| Status | Count | Percentage |
|---|---|---|
| GREEN | 141 | 20.3% |
| AMBER | 312 | 44.9% |
| RED | 181 | 26.0% |
| INFO | 61 | 8.8% |
| **Total** | **695** | **100%** |

### KRI Dashboard (All-Time, Overall)

| KRI | Value | Status |
|---|---|---|
| Default Rate | 11.92% | AMBER |
| Loss Given Default | 92.2% | RED |
| Portfolio HHI | 0.2303 | AMBER |
| Average DTI (Grade A) | 14.0 | GREEN |
| Average DTI (Grade G) | 20.8 | AMBER |
| Delinquency Rate (Grade A) | 0.5% | GREEN |
| Delinquency Rate (Grade G) | 5.1% | AMBER |

Over 70% of KRI readings fall in AMBER or RED status, indicating that this portfolio requires active monitoring. The RED concentration is driven primarily by default rates in grades D–G and the high LGD across all segments.

---

## 5. Trend Analysis

- **Default rate trajectory**: Overall default rates peaked during 2008–2011 (reflecting the financial crisis) at approximately 20% quarterly, then declined steadily to approximately 5% by 2017–2018 as Lending Club tightened underwriting standards.
- **Rolling 4-quarter average**: The rolling average smooths quarterly noise and confirms the structural improvement in portfolio quality post-2012, with the trailing 4Q average falling below the 10% GREEN threshold by 2017.
- **Origination volume**: Loan volume grew substantially from ~5,000 per quarter in 2007 to over 100,000 per quarter by 2016–2018, indicating rapid portfolio expansion.
- **QoQ variance**: 363 quarter-over-quarter variance records were computed. The largest movements occurred in early vintages with small sample sizes; mature quarters show relatively stable QoQ changes.

---

## 6. Recommendations

1. **Enhance grade G exposure limits**: With a 38.2% default rate and 95%+ LGD, grade G loans destroy significant capital. Recommend implementing hard exposure caps or requiring additional collateral/guarantees for sub-prime originations.

2. **Implement early-warning triggers on delinquency migration**: Delinquency rates in grades E–G range from 2.8% to 5.1%. Establishing automated alerts when delinquency rates breach 3% would provide earlier intervention opportunities before loans migrate to default.

3. **Diversify grade concentration**: The HHI of 0.2303 sits in the AMBER zone. Consider portfolio rebalancing strategies to reduce reliance on grade B–C originations and shift toward a more evenly distributed risk profile.

4. **Stress test recent vintages**: Post-2016 vintages show low default rates (< 6%), but many of these loans are still in their repayment window. Recommend conducting stress scenarios assuming a macroeconomic downturn to estimate potential vintage deterioration.

---

## 7. Methodology & Data Quality

The pipeline applies 10 sequential data quality rules, quarantining 12,725 records (0.56% of the original dataset) that failed validation checks including null income, extreme DTI values (> 60%), and invalid loan statuses. All cleaning decisions are logged in a governance table with rationale. DTI nulls (52 records) were imputed using median values stratified by grade. Full methodology documentation, including KRI formulas and threshold rationale, is available in [docs/methodology.md](../docs/methodology.md).

---

## 8. Appendix

| Resource | Location |
|---|---|
| Interactive Dashboard | `python src/dashboard.py` → http://localhost:8050 |
| Excel KRI Reference | `reports/kri_reference.xlsx` |
| EDA Charts | `reports/eda_charts/` (10 PNGs + 2 interactive HTMLs) |
| Data Dictionary | `docs/data_dictionary.md` |
| Data Lineage | `docs/data_lineage.md` |
| Full Methodology | `docs/methodology.md` |
| Database Schema | `sql/01_create_schema.sql` |
| KRI Queries | `sql/03_kri_queries.sql` |
