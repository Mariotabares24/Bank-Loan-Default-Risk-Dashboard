"""
Bank Loan Default Risk Dashboard — Interactive Plotly Dash Application.

3-tab dashboard reading from PostgreSQL (kri_summary, variance_tracking, loans).
Run: python src/dashboard.py  ->  http://localhost:8050
"""

import sys
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, html, dcc, dash_table, Input, Output, callback
import dash_bootstrap_components as dbc
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import DATABASE_URL

ENGINE = create_engine(DATABASE_URL)

# ---------------------------------------------------------------------------
# Data loaders (cached at startup)
# ---------------------------------------------------------------------------

def load_kri():
    return pd.read_sql("SELECT * FROM kri_summary", ENGINE)

def load_variance():
    return pd.read_sql("SELECT * FROM variance_tracking", ENGINE)

def load_summary_stats():
    with ENGINE.connect() as c:
        total_funded = float(c.execute(text("SELECT SUM(funded_amnt) FROM loans")).scalar() or 0)
        overall_dr = float(c.execute(text(
            "SELECT kri_value FROM kri_summary "
            "WHERE kri_name='default_rate' AND segment_type='overall' AND time_period='ALL'"
        )).scalar() or 0)
        hhi = float(c.execute(text(
            "SELECT kri_value FROM kri_summary WHERE kri_name='concentration_hhi'"
        )).scalar() or 0)
        total_defaults = int(c.execute(text(
            "SELECT COUNT(*) FROM loans WHERE is_default = TRUE"
        )).scalar() or 0)
        total_loans = int(c.execute(text("SELECT COUNT(*) FROM loans")).scalar() or 0)

        # Expected loss: sum(PD * LGD * EAD * count) per grade
        el_df = pd.read_sql("""
            SELECT k.segment_value AS grade, k.kri_value AS el_per_loan, g.cnt
            FROM kri_summary k
            JOIN (SELECT grade, COUNT(*) AS cnt FROM loans GROUP BY grade) g
              ON k.segment_value = g.grade
            WHERE k.kri_name = 'expected_loss' AND k.segment_type = 'grade'
        """, ENGINE)
        total_el = float((el_df["el_per_loan"] * el_df["cnt"]).sum()) if not el_df.empty else 0

    return {
        "total_funded": total_funded,
        "overall_dr": overall_dr,
        "hhi": hhi,
        "total_el": total_el,
        "total_defaults": total_defaults,
        "total_loans": total_loans,
    }

# Pre-load reference data
KRI_DF = load_kri()
VAR_DF = load_variance()
STATS = load_summary_stats()

GRADES = sorted(KRI_DF[KRI_DF["segment_type"] == "grade"]["segment_value"].dropna().unique())
QUARTERS = sorted(KRI_DF[(KRI_DF["time_period"] != "ALL") & (KRI_DF["kri_name"] == "default_rate")]["time_period"].dropna().unique())
PURPOSES = sorted(pd.read_sql("SELECT DISTINCT purpose FROM loans ORDER BY purpose", ENGINE)["purpose"].tolist())
STATES = sorted(pd.read_sql("SELECT DISTINCT addr_state FROM loans ORDER BY addr_state", ENGINE)["addr_state"].tolist())
TERMS = ["36 months", "60 months"]
FICO_BANDS = ["300-579", "580-669", "670-739", "740-799", "800-850"]

GRADE_COLORS = {"A": "#2ecc71", "B": "#27ae60", "C": "#f1c40f",
                "D": "#e67e22", "E": "#e74c3c", "F": "#c0392b", "G": "#8e44ad"}
STATUS_COLORS = {"GREEN": "success", "AMBER": "warning", "RED": "danger", "INFO": "info"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def kri_card(title, value_str, status=None, subtitle=None):
    color = STATUS_COLORS.get(status, "light")
    return dbc.Card([
        dbc.CardBody([
            html.H6(title, className="text-muted mb-1", style={"fontSize": "0.85rem"}),
            html.H3(value_str, className="mb-0", style={"fontWeight": "700"}),
            html.Small(subtitle, className="text-muted") if subtitle else None,
        ])
    ], color=color, inverse=(status in ("RED", "GREEN")),
       className="shadow-sm h-100")


def status_badge(status):
    color_map = {"GREEN": "success", "AMBER": "warning", "RED": "danger", "INFO": "info"}
    return dbc.Badge(status, color=color_map.get(status, "secondary"), className="px-2 py-1")


def fmt_pct(v):
    return f"{v * 100:.2f}%"

def fmt_dollar(v):
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.1f}M"
    return f"${v:,.0f}"


# ---------------------------------------------------------------------------
# App layout
# ---------------------------------------------------------------------------

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.SLATE],
    suppress_callback_exceptions=True,
    title="Loan Risk Dashboard",
)

# Header
header = dbc.Navbar(
    dbc.Container([
        dbc.Row([
            dbc.Col(html.Div([
                html.H4("Bank Loan Default Risk Dashboard", className="mb-0 text-white"),
                html.Small("Credit Risk KRI Monitoring — Lending Club Portfolio (2007-2018)",
                           className="text-light opacity-75"),
            ]), width="auto"),
            dbc.Col(html.Small(
                f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                className="text-light opacity-50"
            ), width="auto", className="ms-auto d-flex align-items-center"),
        ], className="w-100", align="center"),
    ], fluid=True),
    color="dark", dark=True, className="mb-3 shadow",
)


# =========================================================================
# TAB 1 — Executive Summary
# =========================================================================

def build_tab1():
    # Top risk segments
    top_segs = KRI_DF[
        (KRI_DF["kri_name"] == "default_rate") &
        (KRI_DF["time_period"] == "ALL") &
        (~KRI_DF["segment_type"].isin(["overall"]))
    ].nlargest(10, "kri_value")

    top_seg_rows = []
    for _, r in top_segs.iterrows():
        top_seg_rows.append(html.Tr([
            html.Td(f"{r['segment_type']}: {r['segment_value']}"),
            html.Td(fmt_pct(r["kri_value"])),
            html.Td(status_badge(r["status"])),
        ]))

    dr_status = "GREEN" if STATS["overall_dr"] < 0.10 else "AMBER" if STATS["overall_dr"] < 0.20 else "RED"
    hhi_status = "GREEN" if STATS["hhi"] < 0.15 else "AMBER" if STATS["hhi"] < 0.25 else "RED"

    return dbc.Container([
        # Row 1 — KRI Cards
        dbc.Row([
            dbc.Col(kri_card("Total Portfolio Value", fmt_dollar(STATS["total_funded"]),
                             subtitle=f"{STATS['total_loans']:,} loans"), md=3),
            dbc.Col(kri_card("Overall Default Rate", fmt_pct(STATS["overall_dr"]),
                             status=dr_status,
                             subtitle=f"{STATS['total_defaults']:,} defaults"), md=3),
            dbc.Col(kri_card("Total Expected Loss", fmt_dollar(STATS["total_el"]),
                             subtitle="PD x LGD x EAD"), md=3),
            dbc.Col(kri_card("Portfolio HHI", f"{STATS['hhi']:.4f}",
                             status=hhi_status,
                             subtitle="Grade concentration"), md=3),
        ], className="mb-4 g-3"),

        # Row 2 — Top Risk Segments
        dbc.Row([
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H6("Top 10 Risk Segments by Default Rate", className="mb-0")),
                    dbc.CardBody(
                        dbc.Table([
                            html.Thead(html.Tr([html.Th("Segment"), html.Th("Default Rate"), html.Th("Status")])),
                            html.Tbody(top_seg_rows),
                        ], bordered=True, hover=True, size="sm", className="mb-0"),
                        style={"maxHeight": "380px", "overflowY": "auto"},
                    )
                ], className="shadow-sm")
            ], md=5),

            # Row 2 right — Default Rate by Grade bar chart
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(html.H6("Default Rate by Loan Grade", className="mb-0")),
                    dbc.CardBody(dcc.Graph(id="exec-dr-grade", config={"displayModeBar": False}))
                ], className="shadow-sm")
            ], md=7),
        ], className="mb-4 g-3"),

        # Row 3 — Geographic Heatmap
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(html.H6("Default Rate by State", className="mb-0")),
                dbc.CardBody(dcc.Graph(id="exec-geo-map", config={"displayModeBar": False}))
            ], className="shadow-sm"), md=12),
        ], className="mb-4"),
    ], fluid=True)


# =========================================================================
# TAB 2 — Trend Analysis
# =========================================================================

def build_tab2():
    grade_options = [{"label": "All Grades", "value": "ALL"}] + \
                    [{"label": g, "value": g} for g in GRADES]

    vintage_years = sorted(KRI_DF[KRI_DF["kri_name"] == "vintage_default_rate"]["segment_value"].unique())
    vintage_opts = [{"label": y, "value": y} for y in vintage_years]

    return dbc.Container([
        # Filters
        dbc.Row([
            dbc.Col([
                html.Label("Grade", className="fw-bold text-light"),
                dcc.Dropdown(id="trend-grade", options=grade_options, value="ALL",
                             clearable=False, className="text-dark"),
            ], md=3),
            dbc.Col([
                html.Label("Quarter Range", className="fw-bold text-light"),
                dcc.RangeSlider(
                    id="trend-qtr-range", min=0, max=len(QUARTERS) - 1,
                    value=[0, len(QUARTERS) - 1],
                    marks={i: q for i, q in enumerate(QUARTERS) if i % 8 == 0},
                    tooltip={"placement": "bottom"},
                ),
            ], md=9),
        ], className="mb-4 p-3 bg-dark rounded g-3"),

        # Default Rate Time Series
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(html.H6("Default Rate Time Series", className="mb-0")),
                dbc.CardBody(dcc.Loading(dcc.Graph(id="trend-dr-ts")))
            ], className="shadow-sm"), md=12),
        ], className="mb-4"),

        # Vintage Curves
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(dbc.Row([
                    dbc.Col(html.H6("Vintage Default Curves", className="mb-0"), width="auto"),
                    dbc.Col(dcc.Dropdown(
                        id="trend-vintages", options=vintage_opts,
                        value=vintage_years[:6] if len(vintage_years) >= 6 else vintage_years,
                        multi=True, className="text-dark", style={"minWidth": "300px"},
                    ), width="auto", className="ms-auto"),
                ], align="center")),
                dbc.CardBody(dcc.Loading(dcc.Graph(id="trend-vintage")))
            ], className="shadow-sm"), md=12),
        ], className="mb-4"),

        # QoQ Variance Table
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(html.H6("Quarter-over-Quarter Variance", className="mb-0")),
                dbc.CardBody(
                    dash_table.DataTable(
                        id="trend-variance-table",
                        columns=[
                            {"name": "KRI", "id": "kri_name"},
                            {"name": "Segment", "id": "segment_value"},
                            {"name": "Prior Qtr", "id": "period_prior"},
                            {"name": "Current Qtr", "id": "period_current"},
                            {"name": "Prior Value", "id": "value_prior", "type": "numeric",
                             "format": {"specifier": ".4f"}},
                            {"name": "Current Value", "id": "value_current", "type": "numeric",
                             "format": {"specifier": ".4f"}},
                            {"name": "Change", "id": "absolute_change", "type": "numeric",
                             "format": {"specifier": "+.4f"}},
                            {"name": "% Change", "id": "pct_change", "type": "numeric",
                             "format": {"specifier": "+.2f"}},
                            {"name": "Direction", "id": "direction"},
                        ],
                        data=VAR_DF.sort_values("pct_change", ascending=False,
                                                key=lambda x: x.abs()).head(50).to_dict("records"),
                        style_table={"overflowX": "auto", "maxHeight": "400px", "overflowY": "auto"},
                        style_header={"backgroundColor": "#2c3e50", "color": "white",
                                      "fontWeight": "bold", "fontSize": "12px"},
                        style_cell={"fontSize": "12px", "padding": "6px 10px",
                                    "backgroundColor": "#34495e", "color": "white",
                                    "border": "1px solid #4a6785"},
                        style_data_conditional=[
                            {"if": {"filter_query": "{direction} = 'UP'", "column_id": "direction"},
                             "color": "#e74c3c", "fontWeight": "bold"},
                            {"if": {"filter_query": "{direction} = 'DOWN'", "column_id": "direction"},
                             "color": "#2ecc71", "fontWeight": "bold"},
                        ],
                        sort_action="native", filter_action="native",
                        page_size=15,
                    )
                )
            ], className="shadow-sm"), md=12),
        ], className="mb-4"),
    ], fluid=True)


# =========================================================================
# TAB 3 — Segment Deep Dive
# =========================================================================

def build_tab3():
    return dbc.Container([
        # Filters
        dbc.Row([
            dbc.Col([
                html.Label("Grade", className="fw-bold text-light"),
                dcc.Dropdown(id="seg-grade", options=[{"label": g, "value": g} for g in GRADES],
                             value=["A", "B", "C", "D", "E", "F", "G"], multi=True, className="text-dark"),
            ], md=2),
            dbc.Col([
                html.Label("Purpose", className="fw-bold text-light"),
                dcc.Dropdown(id="seg-purpose", options=[{"label": p, "value": p} for p in PURPOSES],
                             value=PURPOSES[:5], multi=True, className="text-dark"),
            ], md=3),
            dbc.Col([
                html.Label("State", className="fw-bold text-light"),
                dcc.Dropdown(id="seg-state", options=[{"label": s, "value": s} for s in STATES],
                             placeholder="All states", multi=True, className="text-dark"),
            ], md=2),
            dbc.Col([
                html.Label("Term", className="fw-bold text-light"),
                dcc.Dropdown(id="seg-term", options=[{"label": t, "value": t} for t in TERMS],
                             placeholder="All terms", multi=True, className="text-dark"),
            ], md=2),
            dbc.Col([
                html.Label("FICO Band", className="fw-bold text-light"),
                dcc.Dropdown(id="seg-fico", options=[{"label": f, "value": f} for f in FICO_BANDS],
                             placeholder="All bands", multi=True, className="text-dark"),
            ], md=3),
        ], className="mb-4 p-3 bg-dark rounded g-3"),

        # Segment KRI Cards
        dbc.Row(id="seg-kri-cards", className="mb-4 g-3"),

        # Comparison chart + Scatter
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(html.H6("Default Rate by Selected Grades", className="mb-0")),
                dbc.CardBody(dcc.Loading(dcc.Graph(id="seg-comparison")))
            ], className="shadow-sm"), md=6),
            dbc.Col(dbc.Card([
                dbc.CardHeader(html.H6("PD vs Avg Loan Amount (by Grade)", className="mb-0")),
                dbc.CardBody(dcc.Loading(dcc.Graph(id="seg-scatter")))
            ], className="shadow-sm"), md=6),
        ], className="mb-4 g-3"),

        # Data Table + Download
        dbc.Row([
            dbc.Col(dbc.Card([
                dbc.CardHeader(dbc.Row([
                    dbc.Col(html.H6("KRI Detail Table", className="mb-0"), width="auto"),
                    dbc.Col(dbc.Button("Download CSV", id="seg-download-btn",
                                       color="primary", size="sm"), width="auto", className="ms-auto"),
                ], align="center")),
                dbc.CardBody([
                    dcc.Download(id="seg-download"),
                    dash_table.DataTable(
                        id="seg-detail-table",
                        style_table={"overflowX": "auto", "maxHeight": "400px", "overflowY": "auto"},
                        style_header={"backgroundColor": "#2c3e50", "color": "white",
                                      "fontWeight": "bold", "fontSize": "12px"},
                        style_cell={"fontSize": "12px", "padding": "6px 10px",
                                    "backgroundColor": "#34495e", "color": "white",
                                    "border": "1px solid #4a6785"},
                        sort_action="native", filter_action="native",
                        page_size=20, export_format="csv",
                    ),
                ])
            ], className="shadow-sm"), md=12),
        ], className="mb-4"),
    ], fluid=True)


# =========================================================================
# Full layout
# =========================================================================

app.layout = html.Div([
    header,
    dbc.Tabs([
        dbc.Tab(build_tab1(), label="Executive Summary", tab_id="tab-exec",
                active_label_class_name="fw-bold"),
        dbc.Tab(build_tab2(), label="Trend Analysis", tab_id="tab-trend",
                active_label_class_name="fw-bold"),
        dbc.Tab(build_tab3(), label="Segment Deep Dive", tab_id="tab-segment",
                active_label_class_name="fw-bold"),
    ], id="tabs", active_tab="tab-exec", className="mx-3"),
], style={"backgroundColor": "#1a1a2e", "minHeight": "100vh"})


# =========================================================================
# CALLBACKS — Tab 1
# =========================================================================

@callback(Output("exec-dr-grade", "figure"), Input("tabs", "active_tab"))
def update_exec_dr_grade(_):
    df = KRI_DF[
        (KRI_DF["kri_name"] == "default_rate") &
        (KRI_DF["segment_type"] == "grade") &
        (KRI_DF["time_period"] == "ALL")
    ].sort_values("segment_value")

    fig = go.Figure(go.Bar(
        y=df["segment_value"], x=df["kri_value"] * 100,
        orientation="h",
        marker_color=[GRADE_COLORS.get(g, "#888") for g in df["segment_value"]],
        text=[f"{v:.1f}%" for v in df["kri_value"] * 100],
        textposition="outside",
    ))
    fig.add_vline(x=10, line_dash="dash", line_color="#f39c12", annotation_text="Amber 10%")
    fig.add_vline(x=20, line_dash="dash", line_color="#e74c3c", annotation_text="Red 20%")
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis_title="Default Rate (%)", yaxis_title="",
        yaxis=dict(autorange="reversed"), height=350, margin=dict(l=30, r=30, t=20, b=40),
    )
    return fig


@callback(Output("exec-geo-map", "figure"), Input("tabs", "active_tab"))
def update_exec_geo(_):
    df = KRI_DF[
        (KRI_DF["kri_name"] == "default_rate") &
        (KRI_DF["segment_type"] == "state") &
        (KRI_DF["time_period"] == "ALL")
    ]
    fig = px.choropleth(
        df, locations="segment_value", locationmode="USA-states",
        color="kri_value", color_continuous_scale="RdYlGn_r",
        scope="usa", labels={"kri_value": "Default Rate", "segment_value": "State"},
    )
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        geo=dict(bgcolor="rgba(0,0,0,0)", lakecolor="rgba(0,0,0,0)"),
        height=400, margin=dict(l=0, r=0, t=10, b=10),
        coloraxis_colorbar=dict(title="Default Rate", tickformat=".1%"),
    )
    return fig


# =========================================================================
# CALLBACKS — Tab 2
# =========================================================================

@callback(
    Output("trend-dr-ts", "figure"),
    Input("trend-grade", "value"),
    Input("trend-qtr-range", "value"),
)
def update_trend_ts(grade, qtr_range):
    q_start, q_end = QUARTERS[qtr_range[0]], QUARTERS[qtr_range[1]]

    if grade == "ALL":
        raw = KRI_DF[
            (KRI_DF["kri_name"] == "default_rate") &
            (KRI_DF["segment_type"] == "overall") &
            (KRI_DF["time_period"] != "ALL") &
            (KRI_DF["time_period"] >= q_start) &
            (KRI_DF["time_period"] <= q_end)
        ].sort_values("time_period")
        roll = KRI_DF[
            (KRI_DF["kri_name"] == "default_rate_rolling_4q") &
            (KRI_DF["time_period"] >= q_start) &
            (KRI_DF["time_period"] <= q_end)
        ].sort_values("time_period")
        title_suffix = "Overall"
    else:
        raw = KRI_DF[
            (KRI_DF["kri_name"] == "default_rate") &
            (KRI_DF["segment_type"] == "grade") &
            (KRI_DF["segment_value"] == grade) &
            (KRI_DF["time_period"] != "ALL") &
            (KRI_DF["time_period"] >= q_start) &
            (KRI_DF["time_period"] <= q_end)
        ].sort_values("time_period")
        roll = pd.DataFrame()
        title_suffix = f"Grade {grade}"

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=raw["time_period"], y=raw["kri_value"] * 100,
        mode="lines+markers", name="Quarterly", line=dict(color="#3498db", width=1),
        marker=dict(size=4),
    ))
    if not roll.empty:
        fig.add_trace(go.Scatter(
            x=roll["time_period"], y=roll["kri_value"] * 100,
            mode="lines", name="Rolling 4Q Avg", line=dict(color="#e74c3c", width=2.5),
        ))
    fig.add_hline(y=10, line_dash="dash", line_color="#f39c12", annotation_text="Amber 10%")
    fig.add_hline(y=20, line_dash="dash", line_color="#e74c3c", annotation_text="Red 20%")
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        yaxis_title="Default Rate (%)", xaxis_title="Quarter",
        height=350, margin=dict(l=40, r=20, t=30, b=40),
        title=f"Default Rate — {title_suffix}", title_font_size=14,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


@callback(Output("trend-vintage", "figure"), Input("trend-vintages", "value"))
def update_vintage(selected):
    if not selected:
        return go.Figure().update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)")

    df = KRI_DF[
        (KRI_DF["kri_name"] == "vintage_default_rate") &
        (KRI_DF["segment_value"].isin(selected))
    ].sort_values(["segment_value", "time_period"])

    fig = go.Figure()
    colors = px.colors.qualitative.Set2
    for i, (year, grp) in enumerate(df.groupby("segment_value")):
        grp = grp.reset_index(drop=True)
        fig.add_trace(go.Scatter(
            x=list(range(len(grp))), y=grp["kri_value"] * 100,
            mode="lines+markers", name=str(year),
            line=dict(color=colors[i % len(colors)], width=2), marker=dict(size=4),
        ))
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis_title="Quarters Since Origination", yaxis_title="Cumulative Default Rate (%)",
        height=350, margin=dict(l=40, r=20, t=20, b=40),
        legend=dict(title="Vintage", orientation="v"),
    )
    return fig


# =========================================================================
# CALLBACKS — Tab 3
# =========================================================================

@callback(
    Output("seg-kri-cards", "children"),
    Output("seg-comparison", "figure"),
    Output("seg-scatter", "figure"),
    Output("seg-detail-table", "data"),
    Output("seg-detail-table", "columns"),
    Input("seg-grade", "value"),
    Input("seg-purpose", "value"),
    Input("seg-state", "value"),
    Input("seg-term", "value"),
    Input("seg-fico", "value"),
)
def update_segment(grades, purposes, states, terms, fico_bands):
    grades = grades or GRADES
    purposes = purposes or PURPOSES

    # Build WHERE clause for loans query
    filters = [f"grade IN ({','.join(repr(g) for g in grades)})"]
    if purposes:
        filters.append(f"purpose IN ({','.join(repr(p) for p in purposes)})")
    if states:
        filters.append(f"addr_state IN ({','.join(repr(s) for s in states)})")
    if terms:
        filters.append(f"term IN ({','.join(repr(t) for t in terms)})")
    where = " AND ".join(filters)

    # Query aggregated stats
    sql = f"""
        SELECT
            COUNT(*) AS total_loans,
            COUNT(*) FILTER (WHERE is_default) AS defaults,
            AVG(dti) AS avg_dti,
            AVG(funded_amnt) AS avg_funded,
            SUM(funded_amnt) AS total_funded
        FROM loans WHERE {where}
    """
    stats = pd.read_sql(sql, ENGINE).iloc[0]

    dr = float(stats["defaults"]) / float(stats["total_loans"]) if stats["total_loans"] > 0 else 0
    dr_status = "GREEN" if dr < 0.10 else "AMBER" if dr < 0.20 else "RED"
    dti_val = float(stats["avg_dti"]) if stats["avg_dti"] else 0
    dti_status = "GREEN" if dti_val < 15 else "AMBER" if dti_val < 25 else "RED"

    cards = [
        dbc.Col(kri_card("Default Rate", fmt_pct(dr), status=dr_status,
                         subtitle=f"{int(stats['defaults']):,} / {int(stats['total_loans']):,}"), md=3),
        dbc.Col(kri_card("Avg Loan Amount", fmt_dollar(float(stats["avg_funded"] or 0)),
                         subtitle=f"Portfolio: {fmt_dollar(float(stats['total_funded'] or 0))}"), md=3),
        dbc.Col(kri_card("Avg DTI", f"{dti_val:.1f}", status=dti_status), md=3),
        dbc.Col(kri_card("Loan Count", f"{int(stats['total_loans']):,}"), md=3),
    ]

    # Comparison bar chart: default rate by selected grades
    comp_df = KRI_DF[
        (KRI_DF["kri_name"] == "default_rate") &
        (KRI_DF["segment_type"] == "grade") &
        (KRI_DF["time_period"] == "ALL") &
        (KRI_DF["segment_value"].isin(grades))
    ].sort_values("segment_value")

    comp_fig = go.Figure(go.Bar(
        x=comp_df["segment_value"], y=comp_df["kri_value"] * 100,
        marker_color=[GRADE_COLORS.get(g, "#888") for g in comp_df["segment_value"]],
        text=[f"{v:.1f}%" for v in comp_df["kri_value"] * 100], textposition="outside",
    ))
    comp_fig.add_hline(y=10, line_dash="dash", line_color="#f39c12")
    comp_fig.add_hline(y=20, line_dash="dash", line_color="#e74c3c")
    comp_fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        yaxis_title="Default Rate (%)", height=350, margin=dict(l=40, r=20, t=20, b=40),
    )

    # Scatter: PD vs Avg Loan Amount by grade
    scatter_sql = f"""
        SELECT grade,
               COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) AS pd,
               AVG(funded_amnt) AS avg_loan,
               COUNT(*) AS loan_count
        FROM loans WHERE {where}
        GROUP BY grade ORDER BY grade
    """
    scatter_df = pd.read_sql(scatter_sql, ENGINE)

    scatter_fig = go.Figure(go.Scatter(
        x=scatter_df["pd"] * 100, y=scatter_df["avg_loan"],
        mode="markers+text", text=scatter_df["grade"], textposition="top center",
        marker=dict(
            size=scatter_df["loan_count"] / scatter_df["loan_count"].max() * 40 + 10,
            color=[GRADE_COLORS.get(g, "#888") for g in scatter_df["grade"]],
            line=dict(width=1, color="white"),
        ),
    ))
    scatter_fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis_title="Default Rate (%)", yaxis_title="Avg Loan Amount ($)",
        height=350, margin=dict(l=50, r=20, t=20, b=40),
        yaxis=dict(tickformat="$,.0f"),
    )

    # Detail table: KRI summary for selected grades
    detail = KRI_DF[
        (KRI_DF["segment_type"] == "grade") &
        (KRI_DF["segment_value"].isin(grades)) &
        (KRI_DF["time_period"] == "ALL")
    ][["kri_name", "segment_value", "kri_value", "status"]].copy()
    detail["kri_value"] = detail["kri_value"].apply(lambda v: round(float(v), 6))
    detail = detail.sort_values(["segment_value", "kri_name"])

    cols = [{"name": c, "id": c} for c in detail.columns]
    data = detail.to_dict("records")

    return cards, comp_fig, scatter_fig, data, cols


@callback(
    Output("seg-download", "data"),
    Input("seg-download-btn", "n_clicks"),
    Input("seg-detail-table", "data"),
    prevent_initial_call=True,
)
def download_csv(n_clicks, table_data):
    if not n_clicks:
        return None
    df = pd.DataFrame(table_data)
    return dcc.send_data_frame(df.to_csv, "kri_segment_export.csv", index=False)


# =========================================================================
# Entry point
# =========================================================================

if __name__ == "__main__":
    print("Starting Bank Loan Default Risk Dashboard ...")
    print("Open http://localhost:8050 in your browser")
    app.run(debug=True, host="0.0.0.0", port=8050)
