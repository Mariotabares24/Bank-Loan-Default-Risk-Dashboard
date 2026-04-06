"""
Exploratory Data Analysis — generates 10 publication-quality charts.

Charts are saved to reports/eda_charts/.
Most charts read aggregated data from kri_summary or run SQL aggregations
to avoid loading all 2.2M rows into memory at once.
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import DATABASE_URL, EDA_CHARTS_DIR

ENGINE = create_engine(DATABASE_URL)
SOURCE_NOTE = "Source: Lending Club Loan Data, 2007-2018"

# ---------------------------------------------------------------------------
# Global matplotlib style
# ---------------------------------------------------------------------------
sns.set_style("whitegrid")
plt.rcParams.update({
    "font.family": "sans-serif",
    "axes.titlesize": 16,
    "axes.labelsize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "figure.dpi": 150,
})

GRADE_PALETTE = {
    "A": "#2ecc71", "B": "#27ae60", "C": "#f1c40f",
    "D": "#e67e22", "E": "#e74c3c", "F": "#c0392b", "G": "#8e44ad",
}
GRADE_ORDER = list("ABCDEFG")


def save(fig, name, tight=True):
    path = EDA_CHARTS_DIR / name
    if tight:
        fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    else:
        fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)
    print(f"  Saved {name}")


# =========================================================================
# Chart 1 — Default Rate by Grade
# =========================================================================

def chart_default_rate_by_grade():
    df = pd.read_sql("""
        SELECT segment_value AS grade,
               kri_value AS default_rate
        FROM kri_summary
        WHERE kri_name = 'default_rate'
          AND segment_type = 'grade'
          AND time_period = 'ALL'
        ORDER BY segment_value
    """, ENGINE)

    fig, ax = plt.subplots(figsize=(10, 7))
    colors = [GRADE_PALETTE[g] for g in df["grade"]]
    bars = ax.barh(df["grade"], df["default_rate"] * 100, color=colors, edgecolor="white", height=0.6)

    for bar, val in zip(bars, df["default_rate"]):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2,
                f"{val * 100:.1f}%", va="center", fontsize=11, fontweight="bold")

    ax.axvline(x=10, color="#e74c3c", linestyle="--", linewidth=1.2, alpha=0.7, label="Amber threshold (10%)")
    ax.axvline(x=20, color="#c0392b", linestyle="--", linewidth=1.2, alpha=0.7, label="Red threshold (20%)")

    ax.set_xlabel("Default Rate (%)")
    ax.set_ylabel("Loan Grade")
    ax.set_title("Default Rate by Loan Grade")
    ax.legend(loc="lower right", fontsize=9)
    ax.invert_yaxis()
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "default_rate_by_grade.png")


# =========================================================================
# Chart 2 — Vintage Default Curves
# =========================================================================

def chart_vintage_curves():
    df = pd.read_sql("""
        SELECT segment_value AS vintage_year,
               time_period AS quarter,
               kri_value AS cum_default_rate
        FROM kri_summary
        WHERE kri_name = 'vintage_default_rate'
        ORDER BY segment_value, time_period
    """, ENGINE)

    fig, ax = plt.subplots(figsize=(14, 7))
    cmap = plt.cm.tab20(np.linspace(0, 1, df["vintage_year"].nunique()))

    for i, (year, grp) in enumerate(df.groupby("vintage_year")):
        grp = grp.sort_values("quarter").reset_index(drop=True)
        ax.plot(range(len(grp)), grp["cum_default_rate"] * 100,
                marker="o", markersize=3, label=year, color=cmap[i], linewidth=1.5)

    ax.set_xlabel("Quarters Since Origination")
    ax.set_ylabel("Cumulative Default Rate (%)")
    ax.set_title("Vintage Default Curves by Origination Year")
    ax.legend(title="Vintage", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "vintage_default_curves.png")


# =========================================================================
# Chart 3 — Correlation Heatmap (sampled data)
# =========================================================================

def chart_correlation_heatmap():
    df = pd.read_sql("""
        SELECT loan_amnt, int_rate, annual_inc, dti, fico_avg,
               CASE WHEN is_default THEN 1 ELSE 0 END AS is_default
        FROM loans
        TABLESAMPLE BERNOULLI(10)
    """, ENGINE)

    corr = df.corr()

    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="RdBu_r", center=0,
                square=True, linewidths=0.5, ax=ax,
                cbar_kws={"shrink": 0.8})
    ax.set_title("Feature Correlation Matrix")
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "correlation_heatmap.png")


# =========================================================================
# Chart 4 — Loan Amount Distribution by Default Status
# =========================================================================

def chart_loan_amount_distribution():
    df = pd.read_sql("""
        SELECT loan_amnt,
               CASE WHEN is_default THEN 'Charged Off / Default' ELSE 'Fully Paid / Current' END AS status
        FROM loans
        TABLESAMPLE BERNOULLI(10)
    """, ENGINE)

    fig, ax = plt.subplots(figsize=(10, 7))
    for label, color, alpha in [
        ("Fully Paid / Current", "#2ecc71", 0.6),
        ("Charged Off / Default", "#e74c3c", 0.6),
    ]:
        subset = df[df["status"] == label]["loan_amnt"]
        ax.hist(subset, bins=50, alpha=alpha, color=color, label=label, density=True, edgecolor="white")

    ax.set_xlabel("Loan Amount ($)")
    ax.set_ylabel("Density")
    ax.set_title("Loan Amount Distribution by Default Status")
    ax.legend(fontsize=11)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "loan_amount_distribution.png")


# =========================================================================
# Chart 5 — Geographic Default Heatmap (Plotly choropleth)
# =========================================================================

def chart_geographic_heatmap():
    df = pd.read_sql("""
        SELECT segment_value AS state, kri_value AS default_rate
        FROM kri_summary
        WHERE kri_name = 'default_rate'
          AND segment_type = 'state'
          AND time_period = 'ALL'
    """, ENGINE)

    fig = px.choropleth(
        df, locations="state", locationmode="USA-states",
        color="default_rate", color_continuous_scale="RdYlGn_r",
        scope="usa", title="Default Rate by State",
        labels={"default_rate": "Default Rate"},
    )
    fig.update_layout(
        title_font_size=18,
        geo=dict(bgcolor="white"),
        margin=dict(l=0, r=0, t=50, b=30),
        annotations=[dict(text=SOURCE_NOTE, showarrow=False,
                          xref="paper", yref="paper", x=1, y=-0.05,
                          font=dict(size=10, color="gray"))],
    )

    fig.write_image(str(EDA_CHARTS_DIR / "geographic_default_heatmap.png"), width=1200, height=700)
    fig.write_html(str(EDA_CHARTS_DIR / "geographic_default_heatmap.html"))
    print("  Saved geographic_default_heatmap.png + .html")


# =========================================================================
# Chart 6 — DTI vs Default Rate
# =========================================================================

def chart_dti_vs_default():
    df = pd.read_sql("""
        SELECT
            CASE
                WHEN dti < 5  THEN '0-5'
                WHEN dti < 10 THEN '5-10'
                WHEN dti < 15 THEN '10-15'
                WHEN dti < 20 THEN '15-20'
                WHEN dti < 25 THEN '20-25'
                WHEN dti < 30 THEN '25-30'
                WHEN dti < 35 THEN '30-35'
                WHEN dti < 40 THEN '35-40'
                ELSE '40+'
            END AS dti_band,
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE is_default) AS defaults
        FROM loans
        GROUP BY 1
        ORDER BY MIN(dti)
    """, ENGINE)
    df["default_rate"] = df["defaults"] / df["total"]

    # Maintain sort order
    band_order = ["0-5", "5-10", "10-15", "15-20", "20-25", "25-30", "30-35", "35-40", "40+"]
    df["dti_band"] = pd.Categorical(df["dti_band"], categories=band_order, ordered=True)
    df = df.sort_values("dti_band")

    fig, ax = plt.subplots(figsize=(10, 7))
    colors = plt.cm.YlOrRd(np.linspace(0.2, 0.9, len(df)))
    bars = ax.bar(df["dti_band"].astype(str), df["default_rate"] * 100, color=colors, edgecolor="white")

    for bar, val in zip(bars, df["default_rate"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                f"{val * 100:.1f}%", ha="center", fontsize=9, fontweight="bold")

    ax.set_xlabel("Debt-to-Income Ratio Band")
    ax.set_ylabel("Default Rate (%)")
    ax.set_title("Default Rate by Debt-to-Income Ratio Band")
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "dti_vs_default.png")


# =========================================================================
# Chart 7 — Portfolio Composition Treemap
# =========================================================================

def chart_treemap():
    df = pd.read_sql("""
        SELECT grade, purpose,
               COUNT(*) AS loan_count,
               COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) AS default_rate
        FROM loans
        GROUP BY grade, purpose
        HAVING COUNT(*) > 100
        ORDER BY grade, purpose
    """, ENGINE)

    fig = px.treemap(
        df, path=["grade", "purpose"], values="loan_count",
        color="default_rate", color_continuous_scale="RdYlGn_r",
        title="Portfolio Composition: Grade x Purpose",
        labels={"default_rate": "Default Rate", "loan_count": "Loan Count"},
    )
    fig.update_layout(
        title_font_size=18,
        margin=dict(l=10, r=10, t=50, b=30),
        annotations=[dict(text=SOURCE_NOTE, showarrow=False,
                          xref="paper", yref="paper", x=1, y=-0.03,
                          font=dict(size=10, color="gray"))],
    )
    fig.write_image(str(EDA_CHARTS_DIR / "portfolio_composition_treemap.png"), width=1200, height=800)
    fig.write_html(str(EDA_CHARTS_DIR / "portfolio_composition_treemap.html"))
    print("  Saved portfolio_composition_treemap.png + .html")


# =========================================================================
# Chart 8 — Interest Rate Boxplot by Grade and Default Status
# =========================================================================

def chart_interest_rate_boxplot():
    df = pd.read_sql("""
        SELECT grade, int_rate * 100 AS int_rate_pct,
               CASE WHEN is_default THEN 'Default' ELSE 'Paid' END AS default_status
        FROM loans
        TABLESAMPLE BERNOULLI(5)
    """, ENGINE)

    fig, ax = plt.subplots(figsize=(12, 7))
    sns.boxplot(
        data=df, x="grade", y="int_rate_pct", hue="default_status",
        order=GRADE_ORDER, palette={"Paid": "#2ecc71", "Default": "#e74c3c"},
        fliersize=1, linewidth=0.8, ax=ax,
    )
    ax.set_xlabel("Loan Grade")
    ax.set_ylabel("Interest Rate (%)")
    ax.set_title("Interest Rate Distribution by Grade and Default Status")
    ax.legend(title="Status", fontsize=10)
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "interest_rate_boxplot.png")


# =========================================================================
# Chart 9 — KRI Trend Dashboard (2x2 subplot)
# =========================================================================

def chart_kri_trend_dashboard():
    # Quarterly default rate + rolling
    dr = pd.read_sql("""
        SELECT time_period AS quarter, kri_value AS default_rate
        FROM kri_summary
        WHERE kri_name = 'default_rate' AND segment_type = 'overall' AND time_period != 'ALL'
        ORDER BY time_period
    """, ENGINE)
    dr_roll = pd.read_sql("""
        SELECT time_period AS quarter, kri_value AS rolling_4q
        FROM kri_summary
        WHERE kri_name = 'default_rate_rolling_4q'
        ORDER BY time_period
    """, ENGINE)

    # LGD by grade
    lgd = pd.read_sql("""
        SELECT segment_value AS grade, kri_value AS lgd
        FROM kri_summary
        WHERE kri_name = 'lgd' AND segment_type = 'grade'
        ORDER BY segment_value
    """, ENGINE)

    # Loan volume by quarter
    vol = pd.read_sql("""
        SELECT time_period AS quarter, kri_value AS volume
        FROM kri_summary
        WHERE kri_name = 'loan_volume'
        ORDER BY time_period
    """, ENGINE)

    # Delinquency rate by grade
    delinq = pd.read_sql("""
        SELECT segment_value AS grade, kri_value AS delinquency_rate
        FROM kri_summary
        WHERE kri_name = 'delinquency_rate' AND segment_type = 'grade'
        ORDER BY segment_value
    """, ENGINE)

    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    fig.suptitle("Key Risk Indicator Trends", fontsize=18, fontweight="bold", y=0.98)

    # --- (0,0) Default rate time series ---
    ax = axes[0, 0]
    ax.plot(range(len(dr)), dr["default_rate"] * 100, color="#3498db", linewidth=1, alpha=0.6, label="Quarterly")
    merged = dr.merge(dr_roll, on="quarter", how="left")
    ax.plot(range(len(merged)), merged["rolling_4q"] * 100, color="#e74c3c", linewidth=2, label="Rolling 4Q Avg")
    ax.axhline(y=10, color="orange", linestyle="--", linewidth=1, alpha=0.7, label="Amber (10%)")
    ax.axhline(y=20, color="red", linestyle="--", linewidth=1, alpha=0.7, label="Red (20%)")
    ax.set_title("Overall Default Rate by Quarter")
    ax.set_ylabel("Default Rate (%)")
    n_ticks = min(8, len(dr))
    tick_idx = np.linspace(0, len(dr) - 1, n_ticks, dtype=int)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(dr["quarter"].iloc[tick_idx], rotation=45, fontsize=8)
    ax.legend(fontsize=8, loc="upper right")

    # --- (0,1) LGD by grade ---
    ax = axes[0, 1]
    colors = [GRADE_PALETTE[g] for g in lgd["grade"]]
    bars = ax.bar(lgd["grade"], lgd["lgd"] * 100, color=colors, edgecolor="white")
    ax.axhline(y=60, color="orange", linestyle="--", linewidth=1, alpha=0.7)
    ax.axhline(y=80, color="red", linestyle="--", linewidth=1, alpha=0.7)
    ax.set_title("Loss Given Default by Grade")
    ax.set_ylabel("LGD (%)")
    for bar, val in zip(bars, lgd["lgd"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                f"{val * 100:.1f}%", ha="center", fontsize=8, fontweight="bold")

    # --- (1,0) Loan volume by quarter ---
    ax = axes[1, 0]
    ax.fill_between(range(len(vol)), vol["volume"] / 1000, color="#3498db", alpha=0.3)
    ax.plot(range(len(vol)), vol["volume"] / 1000, color="#2c3e50", linewidth=1.5)
    ax.set_title("Loan Origination Volume by Quarter")
    ax.set_ylabel("Loans (thousands)")
    tick_idx = np.linspace(0, len(vol) - 1, n_ticks, dtype=int)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(vol["quarter"].iloc[tick_idx], rotation=45, fontsize=8)

    # --- (1,1) Delinquency rate by grade ---
    ax = axes[1, 1]
    colors = [GRADE_PALETTE[g] for g in delinq["grade"]]
    bars = ax.bar(delinq["grade"], delinq["delinquency_rate"] * 100, color=colors, edgecolor="white")
    ax.axhline(y=5, color="orange", linestyle="--", linewidth=1, alpha=0.7, label="Amber (5%)")
    ax.axhline(y=10, color="red", linestyle="--", linewidth=1, alpha=0.7, label="Red (10%)")
    ax.set_title("Delinquency Rate by Grade")
    ax.set_ylabel("Delinquency Rate (%)")
    ax.legend(fontsize=8)
    for bar, val in zip(bars, delinq["delinquency_rate"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.1,
                f"{val * 100:.1f}%", ha="center", fontsize=8, fontweight="bold")

    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    plt.tight_layout(rect=[0, 0.02, 1, 0.96])
    save(fig, "kri_trend_dashboard.png", tight=False)


# =========================================================================
# Chart 10 — QoQ Variance Waterfall
# =========================================================================

def chart_variance_waterfall():
    # Get QoQ default rate change by grade for the latest available pair of quarters
    df = pd.read_sql("""
        SELECT segment_value AS grade,
               value_current, value_prior, absolute_change,
               period_current, period_prior
        FROM variance_tracking
        WHERE kri_name = 'default_rate'
          AND segment_type = 'grade'
          AND period_current = (
              SELECT MAX(period_current) FROM variance_tracking
              WHERE kri_name = 'default_rate' AND segment_type = 'grade'
          )
        ORDER BY segment_value
    """, ENGINE)

    if df.empty:
        print("  No variance data for waterfall chart — skipping")
        return

    period = f"{df['period_prior'].iloc[0]} -> {df['period_current'].iloc[0]}"

    # Build waterfall: grade contributions + net
    labels = list(df["grade"])
    values = list(df["absolute_change"] * 100)  # as percentage points

    # Add net total
    labels.append("Net")
    values.append(sum(values))

    colors = ["#e74c3c" if v > 0 else "#2ecc71" for v in values[:-1]]
    colors.append("#3498db")  # net bar color

    fig, ax = plt.subplots(figsize=(12, 7))

    # Waterfall: cumulative positioning
    cumulative = 0
    bottoms = []
    for v in values[:-1]:
        if v >= 0:
            bottoms.append(cumulative)
            cumulative += v
        else:
            cumulative += v
            bottoms.append(cumulative)
    bottoms.append(0)  # Net bar starts at 0

    bars = ax.bar(labels, [abs(v) for v in values], bottom=bottoms, color=colors,
                  edgecolor="white", width=0.6)

    for bar, val in zip(bars, values):
        y_pos = bar.get_y() + bar.get_height() + 0.05
        ax.text(bar.get_x() + bar.get_width() / 2, y_pos,
                f"{val:+.3f}pp", ha="center", fontsize=10, fontweight="bold")

    ax.set_title(f"Quarter-over-Quarter Default Rate Variance Decomposition\n({period})")
    ax.set_xlabel("Loan Grade")
    ax.set_ylabel("Change in Default Rate (percentage points)")
    ax.axhline(y=0, color="black", linewidth=0.8)
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=8, color="gray")
    save(fig, "qoq_variance_waterfall.png")


# =========================================================================
# Main
# =========================================================================

ALL_CHARTS = [
    ("1/10  Default Rate by Grade",         chart_default_rate_by_grade),
    ("2/10  Vintage Default Curves",        chart_vintage_curves),
    ("3/10  Correlation Heatmap",           chart_correlation_heatmap),
    ("4/10  Loan Amount Distribution",      chart_loan_amount_distribution),
    ("5/10  Geographic Default Heatmap",    chart_geographic_heatmap),
    ("6/10  DTI vs Default Rate",           chart_dti_vs_default),
    ("7/10  Portfolio Composition Treemap", chart_treemap),
    ("8/10  Interest Rate Boxplot",         chart_interest_rate_boxplot),
    ("9/10  KRI Trend Dashboard",           chart_kri_trend_dashboard),
    ("10/10 QoQ Variance Waterfall",        chart_variance_waterfall),
]


def main():
    EDA_CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 60)
    print("GENERATING EDA CHARTS")
    print("=" * 60)
    for label, fn in ALL_CHARTS:
        print(f"\n{label}")
        fn()
    print("\n" + "=" * 60)
    print(f"All charts saved to {EDA_CHARTS_DIR}")


if __name__ == "__main__":
    main()
