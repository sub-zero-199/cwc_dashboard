import re
import subprocess
import time
from datetime import datetime

import pandas as pd
import streamlit as st

from config import *
from database import db


st.set_page_config(page_title="Live Ping Health", page_icon="📡", layout="wide")

# ===== Authentication =====
# Initialize unified session state for all pages
if 'app_authenticated' not in st.session_state:
    st.session_state.app_authenticated = False
if 'admin_authenticated' not in st.session_state:
    st.session_state.admin_authenticated = False

# Authentication check - Ping Health accepts DASHBOARD_PASSWORD
# Allow access if either dashboard authenticated OR admin authenticated (for single sign-on)
if not st.session_state.app_authenticated and not st.session_state.admin_authenticated:
    st.title("🔐 Login Required")
    password = st.text_input("Enter Dashboard Password", type="password")
    
    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("🔓 Login", type="primary"):
            # Ping Health accepts DASHBOARD_PASSWORD (part of dashboard)
            if password == DASHBOARD_PASSWORD:
                st.session_state.app_authenticated = True
                st.success("✅ Access granted!")
                time.sleep(1)
                st.rerun()
            else:
                st.error("❌ Incorrect password")
    st.stop()

# Logout button in sidebar
if st.sidebar.button("🚪 Logout"):
    st.session_state.app_authenticated = False
    st.session_state.admin_authenticated = False
    st.rerun()


def ping_host(ip_address: str, timeout_seconds: int = 1):
    """Ping host once and return (success, latency_ms)."""
    command = ["ping", "-c", "1", "-W", str(timeout_seconds), ip_address]
    start = time.perf_counter()

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return False, None

    success = completed.returncode == 0
    latency_ms = None

    if success:
        match = re.search(r"time[=<]\s*([0-9.]+)\s*ms", completed.stdout)
        if match:
            latency_ms = float(match.group(1))
        else:
            latency_ms = (time.perf_counter() - start) * 1000

    return success, latency_ms


def ping_color(latency_ms, success):
    """Match dashboard ping ranges for row highlighting."""
    if not success:
        return "#a52121"
    if latency_ms is None:
        return "#555555"
    if latency_ms < 50:
        return "#1f8f1f"
    if latency_ms <= 80:
        return "#b89b00"
    return "#a52121"


st.title("📡 Live Ping Health")
st.caption("Every refresh pings each enabled site once and logs the result for today’s uptime stats.")

AUTO_REFRESH_SECONDS = 30
PING_REFRESH_INTERVAL_SECONDS = 28

auto_refresh = st.toggle("Auto-refresh every 30 seconds", value=True)
refresh_now_clicked = st.button("🔁 Refresh now")

if auto_refresh:
    st.markdown(
        """
        <script>
        const timer = setTimeout(() => window.location.reload(), 30000);
        window.addEventListener('beforeunload', () => clearTimeout(timer));
        </script>
        """,
        unsafe_allow_html=True,
    )

if "ping_data" not in st.session_state:
    st.session_state["ping_data"] = []
if "ping_last_refresh" not in st.session_state:
    st.session_state["ping_last_refresh"] = 0.0

sites = db.get_all_sites(enabled_only=True)
if sites.empty:
    st.info("No enabled sites found. Ask an admin to add sites first.")
    st.stop()

today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
now_ts = time.time()
last_refresh = st.session_state.get("ping_last_refresh", 0.0)
refresh_due = (
    refresh_now_clicked
    or not st.session_state["ping_data"]
    or (auto_refresh and (now_ts - last_refresh) >= PING_REFRESH_INTERVAL_SECONDS)
)

if refresh_due:
    base_stats = db.get_ping_stats_since(today_start)
    rows = []
    online_count = 0

    with st.spinner("Pinging all sites..."):
        for _, site in sites.iterrows():
            ip_address = str(site["zerotier_ip"])
            success, latency_ms = ping_host(ip_address)
            db.log_ping_result(site_id=site["id"], success=success, latency_ms=latency_ms)

            stats_entry = base_stats.get(site["id"], {"success": 0, "total": 0})
            success_count = stats_entry["success"] + (1 if success else 0)
            total_count = stats_entry["total"] + 1
            base_stats[site["id"]] = {"success": success_count, "total": total_count}

            success_rate = success_count / total_count if total_count else 0.0
            color_hex = ping_color(latency_ms, success)
            status_text = "✅ Pinged" if success else "❌ Offline"
            latency_text = f"{latency_ms:.1f} ms" if latency_ms is not None else "—"

            if success:
                online_count += 1

            rows.append(
                {
                    "Site": site["site_name"],
                    "ZeroTier IP": site["zerotier_ip"],
                    "Latest Ping": status_text,
                    "Latency": latency_text,
                    "Success Rate": f"{success_rate * 100:.1f}% ({success_count}/{total_count})",
                    "_row_color": color_hex,
                }
            )

    rows.sort(key=lambda item: item["Site"].lower())
    st.session_state["ping_data"] = rows
    st.session_state["ping_last_refresh"] = now_ts
else:
    rows = st.session_state["ping_data"]
    online_count = sum(1 for row in rows if row["Latest Ping"].startswith("✅"))

rows_df = pd.DataFrame(rows)

st.markdown("### Summary")
col_a, col_b, col_c = st.columns(3)
with col_a:
    st.metric("Online right now", f"{online_count}/{len(sites)}")
with col_b:
    overall_rate = rows_df["Success Rate"].str.extract(r"([0-9.]+)%")[0].astype(float).mean()
    st.metric("Average success today", f"{overall_rate:.1f}%")
with col_c:
    last_sync_ts = st.session_state.get("ping_last_refresh", 0.0)
    last_sync_str = (
        datetime.fromtimestamp(last_sync_ts).strftime("%H:%M:%S")
        if last_sync_ts
        else "—"
    )
    st.metric("Last sync", last_sync_str)

st.markdown("### Color Scale")
legend_cols = st.columns(4)
legend_entries = [
    ("#1f8f1f", "Fast", "< 50 ms"),
    ("#b89b00", "Moderate", "50-80 ms"),
    ("#a52121", "Slow / Offline", "> 80 ms or ping failed"),
    ("#555555", "Unknown", "Latency not available"),
]
for idx, (color, title, desc) in enumerate(legend_entries):
    col = legend_cols[idx % len(legend_cols)]
    with col:
        st.markdown(
            f"""
            <div style="border-radius:6px;padding:8px;margin-bottom:8px;
                       background-color:{color}22;border-left:6px solid {color};">
                <strong style="color:{color};">{title}</strong><br/>
                <span style="color:#333;">{desc}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

search_value = st.text_input(
    "Search site or IP",
    placeholder="Type to filter",
    key="ping_search",
).strip().lower()

if search_value:
    mask = rows_df["Site"].str.contains(search_value, case=False, na=False, regex=False) | rows_df[
        "ZeroTier IP"
    ].str.contains(search_value, case=False, na=False, regex=False)
    filtered_df = rows_df[mask]
else:
    filtered_df = rows_df

if filtered_df.empty:
    st.warning("No sites matched your search.")
else:
    # Ensure filtered_df is a DataFrame and extract color series properly
    color_series = pd.Series(filtered_df["_row_color"]).reset_index(drop=True)
    visible_df = filtered_df.drop(columns=["_row_color"]).reset_index(drop=True)

    def highlight_row(row):
        color = color_series.iloc[row.name]
        return [f"background-color: {color}22" for _ in row]

    styled = visible_df.style.apply(highlight_row, axis=1)
    st.dataframe(styled, use_container_width=True, height=520)

