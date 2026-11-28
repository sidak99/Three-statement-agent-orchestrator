# Streamlit in Snowflake Dashboard Skill

## Overview

This skill enables building interactive data visualization dashboards deployed as **Streamlit in Snowflake (SiS)** apps. The methodology covers the full workflow: writing a Snowflake-compatible Streamlit app, uploading it to a stage, creating the Streamlit object, and handling the many gotchas unique to the SiS runtime.

**Applicable Data**: Any Snowflake-accessible dataset (Edison, Consumer Retail, etc.)

**Key Learnings From**:
- Running shoe market share dashboard (Dick's Sporting Goods, Consumer Retail data)
- Dark-theme Plotly charts with Streamlit
- Pandas/Plotly serialization issues in the Snowflake sandbox

---

## The Core Challenges

### Why Streamlit in Snowflake Is Different from Local Streamlit

1. **No local filesystem access** — cannot read local CSVs, key files, or config; all data must come from Snowflake queries
2. **No external network access** — cannot `pip install` at runtime or fetch external CDNs; only pre-installed packages are available
3. **Restricted Python environment** — only packages bundled in the Snowflake Anaconda channel are available (see package list below)
4. **Session-based auth** — use `get_active_session()` from Snowpark, not `snowflake.connector.connect()`
5. **Pandas serialization quirks** — Snowpark `.to_pandas()` may return types that Plotly/Streamlit cannot serialize directly
6. **Dark theme rendering** — Snowflake SiS uses a dark UI shell; default Plotly light themes produce invisible text

---

## Available Packages (Pre-installed)

The SiS runtime includes these key packages. Do **not** try to install others:

| Package | Use |
|---------|-----|
| `streamlit` | App framework |
| `pandas` | DataFrames |
| `plotly` | Interactive charts (`plotly.graph_objects`, `plotly.express`) |
| `snowflake-snowpark-python` | `get_active_session()` for queries |
| `altair` | Declarative charts (alternative to Plotly) |
| `matplotlib` / `seaborn` | Static charts |
| `numpy` | Numeric operations |

**NOT available**: `snowflake-connector-python`, `cryptography`, `requests`, `beautifulsoup4`, external JS/CDN libraries.

---

## Step-by-Step Deployment

### Phase 1: Write the Snowflake-Compatible App

Create a single `.py` file. Key differences from a local Streamlit app:

```python
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from snowflake.snowpark.context import get_active_session  # NOT snowflake.connector

# Get session (no credentials needed — runs inside Snowflake)
session = get_active_session()

@st.cache_data(ttl=3600)
def load_data():
    query = """
    SELECT ...
    FROM DATABASE.SCHEMA.VIEW
    WHERE ...
    """
    df = session.sql(query).to_pandas()
    df.columns = [c.lower() for c in df.columns]  # Snowflake returns UPPERCASE columns
    return df
```

### Phase 2: Upload to a Snowflake Stage

```sql
-- Create stage (once)
CREATE STAGE IF NOT EXISTS CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE
    DIRECTORY = (ENABLE = TRUE);

-- Upload the app file
PUT file:///path/to/your_dashboard.py
    @CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/your_app_folder/
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

From Python:
```python
cur.execute("""
    PUT file:///path/to/dashboard.py
    @CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_dashboard/
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE
""")
```

### Phase 3: Create the Streamlit Object

```sql
CREATE STREAMLIT IF NOT EXISTS CLAUDE_DATA_HUB.YIPITDATA.MY_DASHBOARD
    ROOT_LOCATION = '@CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_dashboard'
    MAIN_FILE = 'dashboard.py'
    QUERY_WAREHOUSE = 'YIPIT_RECEIPT_DATA'
    COMMENT = 'Description of what this dashboard shows'
    TITLE = 'My Dashboard Title';
```

### Phase 4: Update an Existing App

To redeploy after changes, re-upload the file and recreate:

```sql
-- Re-upload
PUT file:///path/to/dashboard.py
    @CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_dashboard/
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- Drop and recreate (required to pick up changes)
DROP STREAMLIT IF EXISTS CLAUDE_DATA_HUB.YIPITDATA.MY_DASHBOARD;
CREATE STREAMLIT CLAUDE_DATA_HUB.YIPITDATA.MY_DASHBOARD
    ROOT_LOCATION = '@CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_dashboard'
    MAIN_FILE = 'dashboard.py'
    QUERY_WAREHOUSE = 'YIPIT_RECEIPT_DATA'
    TITLE = 'My Dashboard Title';
```

---

## Critical Gotchas and Solutions

### 1. Pandas/Plotly Serialization Failures

**Problem**: Snowpark `.to_pandas()` returns NumPy types or pandas Timestamps that Plotly cannot serialize in the SiS sandbox. You get cryptic `TypeError` or blank charts.

**Solution**: Convert all data to plain Python types before passing to Plotly:

```python
def compute_share(df, metric):
    sub = df[df["metric_name"] == metric].copy()
    pivot = sub.pivot_table(index="period_start", columns="brand", values="value", aggfunc="sum").fillna(0)
    total = pivot.sum(axis=1)
    share = pivot.div(total, axis=0) * 100

    # CRITICAL: Convert to plain Python types for Plotly compatibility
    dates = [d.strftime("%Y-%m-%d") for d in pivot.index]
    share_dict = {col: [float(v) for v in share[col]] for col in share.columns}
    abs_dict = {col: [float(v) for v in pivot[col]] for col in pivot.columns}
    total_list = [float(v) for v in total]
    return dates, share_dict, abs_dict, total_list
```

**Key pattern**: Always use `float(v)` for numeric values, `.strftime()` for dates, and `list()` wrappers for Series before passing to `go.Scatter()` or `go.Bar()`.

### 2. Invisible Legend / Axis Text on Dark Background

**Problem**: `plotly_dark` template sets chart background dark, but Snowflake's iframe may override or reset font colors. Legend text appears black-on-dark and is unreadable.

**Solution**: Always explicitly set font colors — do not rely on the template alone:

```python
fig.update_layout(
    template="plotly_dark",
    paper_bgcolor="#0F172A",
    plot_bgcolor="#0F172A",
    font=dict(color="#E2E8F0"),  # Global: axes, labels, annotations
    legend=dict(
        orientation="h",
        yanchor="bottom", y=1.02,
        xanchor="center", x=0.5,
        font=dict(color="#E2E8F0"),  # Explicit legend font color
    ),
    yaxis=dict(gridcolor="#1E293B"),
    xaxis=dict(gridcolor="#1E293B"),
)
```

### 3. Column Names Are UPPERCASE

**Problem**: Snowflake returns column names in UPPERCASE by default. Pandas code expecting lowercase will fail silently or raise KeyError.

**Solution**: Normalize immediately after `.to_pandas()`:

```python
df = session.sql(query).to_pandas()
df.columns = [c.lower() for c in df.columns]
```

### 4. `snowflake.connector` Is Not Available in SiS

**Problem**: If you write a local Streamlit app using `snowflake.connector.connect()`, it will fail when deployed to Snowflake.

**Solution**: Maintain two versions or use a conditional pattern:

```python
try:
    from snowflake.snowpark.context import get_active_session
    session = get_active_session()
    IN_SNOWFLAKE = True
except Exception:
    IN_SNOWFLAKE = False
```

In practice, it's simpler to maintain **two separate files**: one for local development (using `snowflake.connector`) and one for SiS deployment (using `get_active_session()`).

### 5. `st.cache_resource` vs `st.cache_data`

| Decorator | Use For | In SiS |
|-----------|---------|--------|
| `@st.cache_data(ttl=3600)` | DataFrames, query results | Yes — use this for data |
| `@st.cache_resource` | Connections, ML models | Not needed for connections in SiS (session is pre-established) |

### 6. Large Query Results

**Problem**: SiS has memory limits. Very large queries may crash the app.

**Solution**: Always aggregate in SQL, not in Python. Push filters and GROUP BY to the query:

```python
# GOOD: Aggregate in SQL
query = """
SELECT brand, PERIOD_START, SUM(VALUE) AS value
FROM ...
WHERE ...
GROUP BY brand, PERIOD_START
"""

# BAD: Fetch all rows and aggregate in pandas
query = "SELECT * FROM ..."  # Millions of rows → OOM
```

---

## Dashboard Layout Pattern

A proven layout structure for market share dashboards:

```
+------------------------------------------+
|  Title (st.markdown with HTML)           |
|  Subtitle caption with date range        |
+------------------------------------------+
|  KPI Cards (st.columns)                  |
|  [Brand1: 45.2%] [Brand2: 12.3%] ...   |
|  [+2.1pp vs Jan]  [-0.5pp vs Jan]       |
+------------------------------------------+
|  Metric Toggle (st.radio, horizontal)    |
+------------------------------------------+
|  Main Line Chart (Plotly go.Scatter)     |
|  - Top brands as colored lines           |
|  - Year-boundary annotations             |
|  - Horizontal legend above chart         |
+------------------------------------------+
|  Expandable Data Table (st.expander)     |
+------------------------------------------+
|  Secondary Chart (Stacked Bar / etc.)    |
+------------------------------------------+
|  Footer with data source + freshness     |
+------------------------------------------+
```

### KPI Cards Pattern

```python
cols = st.columns(len(TOP_BRANDS))
for i, brand in enumerate(TOP_BRANDS):
    current = share_data[brand][-1]
    baseline = share_data[brand][0]
    delta = current - baseline
    color = BRAND_COLORS.get(brand, "#94A3B8")
    with cols[i]:
        st.markdown(
            f"<div style='text-align:center'>"
            f"<div style='font-size:12px;font-weight:600;color:{color}'>{brand}</div>"
            f"<div style='font-size:24px;font-weight:700'>{current:.1f}%</div>"
            f"<div style='font-size:12px;color:{'#4ADE80' if delta >= 0 else '#F87171'}'>"
            f"{'+'if delta>=0 else ''}{delta:.1f}pp vs baseline</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
```

### Year-Boundary Annotations

```python
for year_str, year_label in [("2025-01-01", "2025"), ("2026-01-01", "2026")]:
    fig.add_shape(
        type="line", x0=year_str, x1=year_str, y0=0, y1=1, yref="paper",
        line=dict(dash="dash", color="#475569", width=1),
    )
    fig.add_annotation(
        x=year_str, y=1, yref="paper", text=year_label, showarrow=False,
        font=dict(color="#64748B", size=11), yshift=10,
    )
```

---

## Dark Theme Color Palette

Consistent colors that work well on dark backgrounds:

| Element | Color | Hex |
|---------|-------|-----|
| Background | Slate 900 | `#0F172A` |
| Grid lines | Slate 800 | `#1E293B` |
| Year markers | Slate 600 | `#475569` |
| Annotation text | Slate 500 | `#64748B` |
| Body text / legends | Slate 200 | `#E2E8F0` |
| Positive delta | Green 400 | `#4ADE80` |
| Negative delta | Red 400 | `#F87171` |

### Brand Color Examples (High-Contrast on Dark)

```python
BRAND_COLORS = {
    "Brand A": "#F97316",  # Orange
    "Brand B": "#22D3EE",  # Cyan
    "Brand C": "#3B82F6",  # Blue
    "Brand D": "#10B981",  # Emerald
    "Brand E": "#8B5CF6",  # Violet
    "Brand F": "#EF4444",  # Red
    "Brand G": "#F59E0B",  # Amber
    "Brand H": "#EC4899",  # Pink
}
```

---

## Deployment Script Pattern

Automate the full upload + recreate cycle from Python:

```python
import snowflake.connector
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend

# Connect
with open('snowflake_key.pem', 'rb') as f:
    pk = serialization.load_pem_private_key(f.read(), password=None, backend=default_backend())
pkb = pk.private_bytes(
    encoding=serialization.Encoding.DER,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
)
conn = snowflake.connector.connect(
    account='YOUR_SNOWFLAKE_ACCOUNT', user='ssingh', private_key=pkb,
    warehouse='YIPIT_RECEIPT_DATA', database='CLAUDE_DATA_HUB',
    schema='YIPITDATA', role='CLAUDE_MCP_READONLY',
)
cur = conn.cursor()

# Upload
cur.execute("""
    PUT file:///path/to/snowflake_dashboard.py
    @CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_app/
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE
""")

# Recreate
cur.execute("DROP STREAMLIT IF EXISTS CLAUDE_DATA_HUB.YIPITDATA.MY_DASHBOARD")
cur.execute("""
    CREATE STREAMLIT CLAUDE_DATA_HUB.YIPITDATA.MY_DASHBOARD
        ROOT_LOCATION = '@CLAUDE_DATA_HUB.YIPITDATA.STREAMLIT_STAGE/my_app'
        MAIN_FILE = 'snowflake_dashboard.py'
        QUERY_WAREHOUSE = 'YIPIT_RECEIPT_DATA'
        TITLE = 'My Dashboard'
""")
```

---

## Local Development Workflow

For faster iteration, develop locally first, then deploy:

1. **Write a local version** using `snowflake.connector` + keypair auth
2. **Test with** `streamlit run dashboard.py`
3. **Port to SiS version** — swap connector for `get_active_session()`, remove credential handling
4. **Upload + create** the SiS version via the deployment script above

### Local Connection Pattern

```python
@st.cache_resource
def get_connection():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.backends import default_backend
    with open("snowflake_key.pem", "rb") as f:
        pk = serialization.load_pem_private_key(f.read(), password=None, backend=default_backend())
    pkb = pk.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return snowflake.connector.connect(
        account="YOUR_SNOWFLAKE_ACCOUNT", user="ssingh", private_key=pkb,
        warehouse="YIPIT_RECEIPT_DATA", database="YIPIT_RECEIPT_DATA",
        schema="YIPITDATA", role="CLAUDE_MCP_READONLY",
    )
```

---

## Checklist: Before Deploying

- [ ] Replace `snowflake.connector` with `get_active_session()`
- [ ] Remove all local file reads (keys, CSVs)
- [ ] Normalize column names to lowercase after `.to_pandas()`
- [ ] Convert all Plotly data to plain Python types (`float()`, `.strftime()`, `list()`)
- [ ] Set explicit `font=dict(color="#E2E8F0")` on all chart layouts
- [ ] Set explicit `legend=dict(font=dict(color="#E2E8F0"))` on all chart layouts
- [ ] Aggregate in SQL, not Python (avoid OOM)
- [ ] Use `@st.cache_data(ttl=3600)` for query results
- [ ] Test locally first with `streamlit run`
- [ ] Upload with `AUTO_COMPRESS=FALSE`
- [ ] Drop + recreate Streamlit object to pick up changes
