"""Rule-based chart selection + Plotly figure builder."""
import re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .llm import QueryPlan

MONEY_WORDS = {"revenue", "amount", "price", "sales", "income", "earning", "earnings", "spend", "spending"}
# "total_*" is money only when it is not a count (total_orders, total_customers, ...)
COUNT_WORDS = {"orders", "order", "count", "items", "item", "customers", "riders",
               "restaurants", "quantity", "number", "num", "payments", "ratings", "users"}


def _prettify(col: str) -> str:
    return col.replace("_", " ").title()


def _is_money_col(col: str) -> bool:
    tokens = set(col.lower().split("_"))
    if tokens & MONEY_WORDS:
        return True
    return "total" in tokens and not (tokens & COUNT_WORDS)


def _format_money(val):
    return f"PKR {val:,.0f}"


def _is_temporal(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    # Detect YYYY-MM or YYYY-MM-DD strings
    # object dtype (pandas 2) or the dedicated string dtype (pandas 3)
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        sample = series.dropna().head(5)
        return len(sample) > 0 and all(bool(re.match(r"^\d{4}-\d{2}", str(v))) for v in sample)
    return False


def build_chart(df: pd.DataFrame, plan: "QueryPlan") -> go.Figure | None:
    """Return the Plotly figure (None means: show a table instead)."""
    return build_chart_ex(df, plan)[0]


def build_chart_ex(df: pd.DataFrame, plan: "QueryPlan") -> tuple[go.Figure | None, str, bool]:
    """Like build_chart, but also returns (chart_kind, hint_overridden).

    chart_kind is what the rules chose ("stat", "line", "pie", "bar", "scatter", "table").
    hint_overridden is True when that differs from the LLM's chart_hint — the thesis
    statistic "% of chart hints overridden by rules".
    """
    if df is None or df.empty:
        return None, "table", False

    hint = plan.chart_hint
    title = plan.title
    cols = df.columns.tolist()
    ncols = len(cols)

    num_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
    temp_cols = [c for c in cols if _is_temporal(df[c])]

    # Rule 1: 1 row × 1 numeric → stat
    if len(df) == 1 and len(num_cols) == 1:
        val = df[num_cols[0]].iloc[0]
        fig = go.Figure(go.Indicator(
            mode="number",
            value=val,
            title={"text": title},
            number={"prefix": "PKR " if _is_money_col(num_cols[0]) else ""},
        ))
        return fig, "stat", hint != "stat"

    # Rule 2: temporal + numeric → line
    if temp_cols and num_cols:
        t_col = temp_cols[0]
        y_cols = num_cols
        series_col = cat_cols[0] if len(cat_cols) == 1 and cat_cols[0] != t_col else None
        if series_col:
            fig = px.line(df, x=t_col, y=y_cols[0], color=series_col,
                          title=title, labels={c: _prettify(c) for c in cols})
        else:
            fig = px.line(df, x=t_col, y=y_cols[0],
                          title=title, labels={c: _prettify(c) for c in cols})
        return fig, "line", hint != "line"

    # Rule 3: categorical + numeric, ≤6 rows, non-negative, hint pie → pie
    if cat_cols and num_cols and len(df) <= 6 and (df[num_cols[0]] >= 0).all() and hint == "pie":
        fig = px.pie(df, names=cat_cols[0], values=num_cols[0], title=title)
        return fig, "pie", False

    # Rule 4: categorical + numeric → bar
    if cat_cols and num_cols:
        orientation = "h" if len(df) > 8 else "v"
        sort_df = df.sort_values(num_cols[0], ascending=(orientation == "h"))
        if orientation == "h":
            fig = px.bar(sort_df, x=num_cols[0], y=cat_cols[0], orientation="h",
                         title=title, labels={c: _prettify(c) for c in cols})
        else:
            fig = px.bar(sort_df, x=cat_cols[0], y=num_cols[0],
                         title=title, labels={c: _prettify(c) for c in cols})
        return fig, "bar", hint != "bar"

    # Rule 5: two numeric columns, >20 rows → scatter
    if len(num_cols) >= 2 and len(df) > 20:
        fig = px.scatter(df, x=num_cols[0], y=num_cols[1],
                         title=title, labels={c: _prettify(c) for c in cols})
        return fig, "scatter", hint != "scatter"

    # Rule 6: fallback → table
    return None, "table", hint != "table"  # caller uses st.dataframe


# ---- interactive chart switching (user picks the chart type) ----
def _split_cols(df: pd.DataFrame):
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat = [c for c in df.columns if c not in num]
    return num, cat


def available_kinds(df: pd.DataFrame) -> list[str]:
    """Chart kinds that make sense for this result, 'table' always last."""
    if df is None or df.empty:
        return ["table"]
    num, cat = _split_cols(df)
    kinds = []
    if len(df) == 1 and len(num) == 1:
        kinds.append("stat")
    if cat and num and len(df) > 1:
        kinds += ["bar", "line"]
        if len(df) <= 12 and (df[num[0]] >= 0).all():
            kinds.append("pie")
    if len(num) >= 2 and len(df) > 1:
        kinds.append("scatter")
    return kinds + ["table"]


def build_chart_as(df: pd.DataFrame, kind: str, title: str = "") -> go.Figure | None:
    """Build a figure of the requested kind (None for 'table' or when the kind doesn't fit)."""
    if df is None or df.empty or kind not in available_kinds(df) or kind == "table":
        return None
    num, cat = _split_cols(df)
    labels = {c: _prettify(c) for c in df.columns}
    if kind == "stat":
        return go.Figure(go.Indicator(
            mode="number", value=df[num[0]].iloc[0], title={"text": title},
            number={"prefix": "PKR " if _is_money_col(num[0]) else ""}))
    if kind == "bar":
        horizontal = len(df) > 8
        d = df.sort_values(num[0], ascending=horizontal) if not any(_is_temporal(df[c]) for c in cat) else df
        if horizontal:
            return px.bar(d, x=num[0], y=cat[0], orientation="h", title=title, labels=labels)
        return px.bar(d, x=cat[0], y=num[0], title=title, labels=labels)
    if kind == "line":
        return px.line(df, x=cat[0], y=num[0], title=title, labels=labels, markers=True)
    if kind == "pie":
        return px.pie(df, names=cat[0], values=num[0], title=title)
    if kind == "scatter":
        return px.scatter(df, x=num[0], y=num[1], title=title, labels=labels)
    return None
