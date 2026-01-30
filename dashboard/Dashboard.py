from dotenv import load_dotenv
load_dotenv()

import streamlit as st
import pandas as pd
from pathlib import Path
from html import escape
from datetime import datetime

import subprocess
import sys

from config import *
from database import db, parse_camera_config
from daily_scheduler import start_scheduler, get_scheduler_status
from utils import format_timestamp_ist

JSON_SYNC_STATE_KEY = "json_sync_last_mtime_app"
JSON_FEEDBACK_STATE_KEY = "json_sync_feedback_auto_app"

# Initialize daily scheduler (only once per session)
if "scheduler_started" not in st.session_state:
    try:
        start_scheduler()
        st.session_state["scheduler_started"] = True
    except Exception as e:
        # Log error but don't crash the app
        import logging
        logging.getLogger(__name__).error(f"Failed to start daily scheduler: {e}", exc_info=True)


def get_site_camera_labels(site_row):
    labels = parse_camera_config(site_row.get("camera_config"))
    if labels:
        return labels
    count = int(site_row.get("camera_count") or 0)
    return CAMERA_NAMES[:count] if count else []


def ping_color(ping_ms):
    if ping_ms is None:
        return "#555"
    try:
        if pd.isna(ping_ms):
            return "#555"
    except (TypeError, ValueError):
        pass
    try:
        ping_val = float(ping_ms)
        if ping_val < 50:
            return "#1f8f1f"
        if ping_val <= 80:
            return "#b89b00"
        return "#a52121"
    except (TypeError, ValueError):
        return "#555"


def download_color(mbps):
    if mbps is None:
        return "#555"
    try:
        if pd.isna(mbps):
            return "#555"
    except (TypeError, ValueError):
        pass
    try:
        mbps_val = float(mbps)
        if mbps_val < 20:
            return "#a52121"
        if mbps_val <= 49:
            return "#b89b00"
        return "#1f8f1f"
    except (TypeError, ValueError):
        return "#555"


def upload_color(mbps):
    if mbps is None:
        return "#555"
    try:
        if pd.isna(mbps):
            return "#555"
    except (TypeError, ValueError):
        pass
    try:
        mbps_val = float(mbps)
        if mbps_val < 10:
            return "#a52121"
        if mbps_val <= 50:
            return "#b89b00"
        return "#1f8f1f"
    except (TypeError, ValueError):
        return "#555"


def get_status_color(value):
    """
    Determine text color for status values like YES/NO/ACCESSIBLE/NOT ACCESSIBLE.
    Returns color string or empty string if not a status value.
    """
    if value is None:
        return ""
    value_str = str(value).strip().upper()
    if value_str in ("YES", "ACCESSIBLE"):
        return "color:#4caf50"  # Green
    elif value_str in ("NO", "NOT ACCESSIBLE"):
        return "color:#f44336"  # Red
    return ""


def render_tile_grid(items):
    """
    Render a responsive grid of info tiles.
    items: list of tuples -> (label, value, optional_style, optional_icon)
    If style contains 'color:', it applies to text. If 'background-color:', applies to background.
    Automatically applies text colors for YES/NO/ACCESSIBLE/NOT ACCESSIBLE values.
    """
    cards = ['<div class="info-grid">']
    for item in items:
        if len(item) == 2:
            label, value = item
            extra_style = ""
            icon = ""
            value_style = ""
        elif len(item) == 3:
            label, value, extra_style = item
            icon = ""
            # Check if style is for text color or background
            if extra_style.startswith("color:"):
                value_style = extra_style
                extra_style = ""
            elif extra_style.startswith("background-color:"):
                value_style = ""
            else:
                value_style = ""
        else:
            label, value, extra_style, icon = item
            # Check if style is for text color or background
            if extra_style.startswith("color:"):
                value_style = extra_style
                extra_style = ""
            elif extra_style.startswith("background-color:"):
                value_style = ""
            else:
                value_style = ""
        
        display_value = value if value not in (None, "", "None") else "N/A"
        
        # Auto-detect status colors if no explicit color style is set
        if not value_style:
            status_color = get_status_color(value)
            if status_color:
                value_style = status_color
        
        style_attr = f' style="{extra_style}"' if extra_style else ""
        value_style_attr = f' style="{value_style}"' if value_style else ""
        # Apply color to icon if value has color styling
        icon_color = f"; {value_style}" if value_style else ""
        icon_html = f'<span style="font-size: 14px; margin-right: 4px{icon_color}">{icon}</span>' if icon else ""
        cards.append(
            f'<div class="info-box"{style_attr}>'
            f'<span class="info-label">{escape(str(label))}</span> '
            f'<span class="info-value"{value_style_attr}>{icon_html}{escape(str(display_value))}</span></div>'
        )
    cards.append("</div>")
    st.markdown("".join(cards), unsafe_allow_html=True)

st.set_page_config(
    page_title="Site Monitoring Dashboard",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inject JavaScript to change sidebar navigation "app" to "Dashboard"
# Using both markdown and components for maximum compatibility
st.markdown("""
<script>
(function() {
    function updateNavText() {
        // Method 1: Find by href containing Dashboard.py
        document.querySelectorAll('a[href*="app"]').forEach(link => {
            if (link.textContent.trim().toLowerCase() === 'app') {
                link.textContent = 'Dashboard';
            }
            link.querySelectorAll('*').forEach(el => {
                if (el.textContent && el.textContent.trim().toLowerCase() === 'app') {
                    el.textContent = 'Dashboard';
                }
            });
        });
        
        // Method 2: Find all links and check text content
        document.querySelectorAll('a').forEach(link => {
            const text = (link.textContent || '').trim();
            if (text.toLowerCase() === 'app') {
                const href = link.getAttribute('href') || '';
                if (href.includes('app') || href === '' || !href.includes('Ping')) {
                    link.textContent = 'Dashboard';
                }
            }
        });
        
        // Method 3: Target navigation specifically
        const navSelectors = [
            '[data-testid="stSidebarNav"]',
            'nav[aria-label*="navigation"]',
            '.css-1d391kg'
        ];
        navSelectors.forEach(sel => {
            const nav = document.querySelector(sel);
            if (nav) {
                nav.querySelectorAll('a').forEach(link => {
                    if (link.textContent.trim().toLowerCase() === 'app') {
                        link.textContent = 'Dashboard';
                    }
                });
            }
        });
    }
    
    // Run immediately and repeatedly
    updateNavText();
    const intervals = [50, 100, 200, 500, 1000, 2000];
    intervals.forEach(delay => setTimeout(updateNavText, delay));
    
    // Watch for changes
    if (window.MutationObserver) {
        new MutationObserver(updateNavText).observe(document.body, {
            childList: true,
            subtree: true,
            characterData: true
        });
    }
    
    // Also run on navigation
    window.addEventListener('load', updateNavText);
})();
</script>
""", unsafe_allow_html=True)

# Also use components.v1.html as backup
try:
    import streamlit.components.v1 as components
    components.html("""
    <script>
    setInterval(function() {
        document.querySelectorAll('a').forEach(function(link) {
            if (link.textContent && link.textContent.trim().toLowerCase() === 'app') {
                link.textContent = 'Dashboard';
            }
        });
    }, 500);
    </script>
    """, height=0)
except:
    pass

# ===== Authentication =====
# Initialize unified session state for all pages
if 'app_authenticated' not in st.session_state:
    st.session_state.app_authenticated = False
if 'admin_authenticated' not in st.session_state:
    st.session_state.admin_authenticated = False

# Authentication check - Dashboard ONLY accepts DASHBOARD_PASSWORD
# Allow access if either dashboard authenticated OR admin authenticated (for single sign-on)
if not st.session_state.app_authenticated and not st.session_state.admin_authenticated:
    st.title("🔐 Dashboard Login")
    password = st.text_input("Enter Dashboard Password", type="password")
    
    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("🔓 Login", type="primary"):
            # Dashboard ONLY accepts DASHBOARD_PASSWORD
            if password == DASHBOARD_PASSWORD:
                st.session_state.app_authenticated = True
                st.success("✅ Access granted!")
                import time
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

# ===== Main Dashboard Content =====
def run_manual_refresh(site_name):
    """Run manual monitoring refresh for a specific site"""
    try:
        script_path = BASE_DIR / "manual_refresh.py"
        if not script_path.exists():
            return False, f"Script not found: {script_path}"
        
        result = subprocess.run(
            [sys.executable, str(script_path), "--site", site_name],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(BASE_DIR),  # Ensure we're in the correct directory
            timeout=300,  # 5 minute timeout
        )
        output = result.stdout + "\n" + result.stderr if result.stderr else result.stdout
        return result.returncode == 0, output
    except subprocess.TimeoutExpired:
        return False, "Monitoring refresh timed out after 5 minutes"
    except FileNotFoundError:
        return False, f"Python executable not found: {sys.executable}"
    except Exception as exc:
        return False, f"Error running monitoring refresh: {str(exc)}"


def run_camera_capture_for_site(site_name):
    """Run camera capture for a specific site"""
    try:
        script_path = BASE_DIR / "camera_capture.py"
        if not script_path.exists():
            return False, f"Script not found: {script_path}"
        
        result = subprocess.run(
            [sys.executable, str(script_path), "--site", site_name],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(BASE_DIR),  # Ensure we're in the correct directory
            timeout=600,  # 10 minute timeout for camera capture
        )
        output = result.stdout + "\n" + result.stderr if result.stderr else result.stdout
        return result.returncode == 0, output
    except subprocess.TimeoutExpired:
        return False, "Camera capture timed out after 10 minutes"
    except FileNotFoundError:
        return False, f"Python executable not found: {sys.executable}"
    except Exception as exc:
        return False, f"Error running camera capture: {str(exc)}"

# Custom CSS - Professional Modern Design
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    
    /* Global Streamlit overrides */
    .block-container {
        padding-top: 0.5rem !important;
        padding-bottom: 0.25rem !important;
        max-height: 100vh !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }
    
    /* Main Header with gradient - All main headers same size */
    .main-header {
        background: linear-gradient(135deg, #1a1a1a 0%, #2d2d2d 100%);
        padding: 6px 16px;
        border-radius: 6px;
        text-align: center;
        color: #ffffff;
        font-size: 22px;
        font-weight: 700;
        margin-bottom: 4px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.3);
        letter-spacing: 0.5px;
        border: 1px solid #404040;
    }
    
    /* Info boxes with modern card design */
    .info-box {
        background: linear-gradient(145deg, #2a2a2a 0%, #242424 100%);
        padding: 4px 8px;
        border-radius: 5px;
        margin: 0;
        min-height: 42px;
        display: flex;
        flex-direction: column;
        justify-content: center;
        border: 1px solid #3a3a3a;
        box-shadow: 0 1px 3px rgba(0,0,0,0.2);
        transition: all 0.2s ease;
        position: relative;
        overflow: hidden;
    }
    
    .info-box:hover {
        transform: translateY(-1px);
        box-shadow: 0 3px 6px rgba(0,0,0,0.3);
        border-color: #4a4a4a;
    }
    
    .info-box::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 2px;
        background: linear-gradient(90deg, transparent, rgba(255,255,255,0.1), transparent);
    }
    
    /* All labels/sub-headings same size */
    .info-label {
        color: #b0b0b0;
        font-weight: 600;
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.4px;
        margin-bottom: 1px;
    }
    
    /* All content/values same size */
    .info-value {
        color: #ffffff;
        font-size: 14px;
        font-weight: 500;
    }
    
    /* Section headers with modern styling - All section headers same size */
    .section-header {
        background: linear-gradient(135deg, #0a0a0a 0%, #1a1a1a 100%);
        color: #e0e0e0;
        padding: 3px 8px;
        text-align: left;
        font-weight: 700;
        font-size: 13px;
        border-radius: 4px;
        margin: 3px 0 2px 0;
        border-left: 3px solid #666;
        box-shadow: 0 1px 3px rgba(0,0,0,0.2);
        text-transform: uppercase;
        letter-spacing: 0.6px;
    }
    
    /* Status colors are now applied as text colors via render_tile_grid function */
    
    /* Grid layout */
    .info-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 4px;
        margin-bottom: 3px;
    }
    
    .info-grid .info-box {
        height: 100%;
    }
    
    /* Camera status section container */
    .camera-status-container {
        margin-bottom: 0 !important;
        padding: 0 !important;
    }
    
    /* Reduce spacing around camera status elements */
    div:has(> .camera-status-container),
    div:has(.stTable) {
        margin-bottom: 0 !important;
        padding-bottom: 0 !important;
    }
    
    /* Ensure table wrapper has no extra spacing */
    .stTable > div {
        margin: 0 !important;
        padding: 0 !important;
    }
    
    /* Camera status table styling - All table headers same as labels, cells same as content */
    .stTable {
        font-size: 12px !important;
        margin-bottom: 0 !important;
        margin-top: 0 !important;
    }
    
    .stTable table {
        margin-bottom: 0 !important;
        margin-top: 0 !important;
        background-color: #1a1a1a !important;
        border-radius: 4px !important;
        overflow: hidden !important;
        border-spacing: 0 !important;
        border-collapse: collapse !important;
    }
    
    /* Table headers same size as labels/sub-headings */
    .stTable th {
        background-color: #0a0a0a !important;
        color: #e0e0e0 !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        font-size: 11px !important;
        letter-spacing: 0.3px !important;
        padding: 3px 5px !important;
        line-height: 1.3 !important;
        height: 24px !important;
    }
    
    /* Table cells same size as content values */
    .stTable td {
        background-color: #242424 !important;
        color: #d0d0d0 !important;
        padding: 3px 5px !important;
        border-bottom: 1px solid #333 !important;
        font-size: 12px !important;
        line-height: 1.3 !important;
        height: 24px !important;
    }
    
    .stTable tbody tr {
        height: 24px !important;
    }
    
    /* Image cards */
    .stImage {
        margin-bottom: 1px !important;
        border-radius: 4px !important;
        overflow: hidden !important;
        box-shadow: 0 1px 4px rgba(0,0,0,0.3) !important;
        border: 1px solid #333 !important;
    }
    
    .stImage img {
        transition: transform 0.2s ease !important;
    }
    
    .stImage:hover img {
        transform: scale(1.02) !important;
    }
    
    /* Camera labels - Same size as labels/sub-headings */
    .camera-label {
        background: linear-gradient(135deg, #1a1a1a 0%, #242424 100%);
        padding: 2px 6px;
        border-radius: 3px;
        font-weight: 600;
        font-size: 11px;
        color: #e0e0e0;
        margin-bottom: 2px;
        display: inline-block;
        border: 1px solid #3a3a3a;
        text-transform: uppercase;
        letter-spacing: 0.4px;
    }
    
    /* Remarks textarea - Same size as content */
    .stTextArea textarea {
        background-color: #1a1a1a !important;
        border: 1px solid #3a3a3a !important;
        border-radius: 4px !important;
        color: #d0d0d0 !important;
        font-size: 14px !important;
        font-family: 'Inter', sans-serif !important;
        padding: 4px 6px !important;
    }
    
    /* Sidebar styling - Compact */
    section[data-testid="stSidebar"] {
        background-color: #1a1a1a !important;
        border-right: 1px solid #333 !important;
    }
    
    section[data-testid="stSidebar"] .stMarkdown h4 {
        color: #e0e0e0 !important;
        font-weight: 600 !important;
        font-size: 11px !important;
        text-transform: uppercase !important;
        letter-spacing: 0.3px !important;
        margin-bottom: 2px !important;
        margin-top: 4px !important;
    }
    
    /* Sidebar spacing - Compact */
    section[data-testid="stSidebar"] .element-container {
        margin-bottom: 0.25rem !important;
    }
    
    section[data-testid="stSidebar"] hr {
        margin: 0.25rem 0 !important;
    }
    
    /* Sidebar buttons - Compact */
    section[data-testid="stSidebar"] .stButton button {
        padding: 0.25rem 0.5rem !important;
        font-size: 11px !important;
        height: auto !important;
        min-height: 28px !important;
    }
    
    /* Sidebar text - Compact */
    section[data-testid="stSidebar"] .stMarkdown {
        font-size: 11px !important;
        margin-bottom: 0.1rem !important;
    }
    
    section[data-testid="stSidebar"] .stMarkdown p {
        font-size: 11px !important;
        margin-bottom: 0.1rem !important;
    }
    
    /* Sidebar captions - Compact */
    section[data-testid="stSidebar"] .stCaption {
        font-size: 9px !important;
        margin-top: 0.1rem !important;
        margin-bottom: 0.1rem !important;
    }
    
    /* Sidebar success/info/warning boxes - Compact */
    section[data-testid="stSidebar"] .stSuccess,
    section[data-testid="stSidebar"] .stInfo,
    section[data-testid="stSidebar"] .stWarning,
    section[data-testid="stSidebar"] .stError {
        font-size: 10px !important;
        padding: 0.3rem 0.5rem !important;
        margin-bottom: 0.2rem !important;
    }
    
    /* Sidebar selectbox - Compact */
    section[data-testid="stSidebar"] .stSelectbox {
        margin-bottom: 0.25rem !important;
    }
    
    section[data-testid="stSidebar"] .stSelectbox label {
        font-size: 10px !important;
    }
    
    /* Buttons */
    .stButton button {
        background: linear-gradient(135deg, #2d2d2d 0%, #242424 100%) !important;
        color: #ffffff !important;
        border: 1px solid #404040 !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
        font-size: 13px !important;
        transition: all 0.2s ease !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.2) !important;
    }
    
    .stButton button:hover {
        background: linear-gradient(135deg, #3a3a3a 0%, #2d2d2d 100%) !important;
        border-color: #505050 !important;
        box-shadow: 0 4px 8px rgba(0,0,0,0.3) !important;
        transform: translateY(-1px) !important;
    }
    
    /* Selectbox */
    .stSelectbox div[data-baseweb="select"] {
        background-color: #242424 !important;
        border: 1px solid #3a3a3a !important;
        border-radius: 6px !important;
    }
    
    /* Info messages - Same size as content */
    .stInfo {
        background: linear-gradient(135deg, #1a3a52 0%, #153448 100%) !important;
        border-left: 3px solid #3a7ca5 !important;
        border-radius: 6px !important;
        color: #d0e8f2 !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.2) !important;
        font-size: 14px !important;
    }
    
    /* Fade-in animation */
    @keyframes fadeIn {
        from {
            opacity: 0;
            transform: translateY(10px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    
    @keyframes pulse {
        0%, 100% {
            opacity: 1;
        }
        50% {
            opacity: 0.7;
        }
    }
    
    .info-grid {
        animation: fadeIn 0.3s ease-out;
    }
    
    .section-header {
        animation: fadeIn 0.4s ease-out;
    }
    
    /* Pulse animation for status emojis */
    .stTable td:has(🟢), .stTable td:has(🔴) {
        animation: pulse 2s ease-in-out infinite;
    }
    
    /* Footer - Same size as content */
    .footer-text {
        color: #888 !important;
        font-size: 12px !important;
        text-align: center !important;
        margin-top: 2px !important;
    }
    
    /* All markdown text - Same size as content */
    .stMarkdown {
        font-size: 14px !important;
    }
    
    .stMarkdown p {
        font-size: 14px !important;
        margin-bottom: 0 !important;
    }
    
    /* Compact Streamlit elements */
    .element-container {
        margin-bottom: 0 !important;
    }
    
    .stMarkdown p {
        margin-bottom: 0 !important;
    }
    
    /* Reduce column gaps */
    [data-testid="column"] {
        padding: 0 0.25rem !important;
    }
    
    /* Make everything fit in viewport */
    .main .block-container {
        max-width: 100% !important;
        overflow: hidden !important;
    }
    
    /* Scrollbar styling */
    ::-webkit-scrollbar {
        width: 8px;
        height: 8px;
    }
    
    ::-webkit-scrollbar-track {
        background: #1a1a1a;
    }
    
    ::-webkit-scrollbar-thumb {
        background: #404040;
        border-radius: 4px;
    }
    
    ::-webkit-scrollbar-thumb:hover {
        background: #505050;
    }
    
    /* Change sidebar navigation "app" to "Dashboard" */
    div[data-testid="stSidebarNav"] ul[data-testid="stSidebarNavItems"] li a[href*="app"],
    nav[data-testid="stSidebarNav"] ul li a[href*="app"] {
        font-size: 0 !important;
    }
    
    div[data-testid="stSidebarNav"] ul[data-testid="stSidebarNavItems"] li a[href*="app"]::after,
    nav[data-testid="stSidebarNav"] ul li a[href*="app"]::after {
        content: "Dashboard";
        font-size: 16px !important;
        display: inline-block;
    }
    
</style>
""", unsafe_allow_html=True)


# Header
st.markdown('<div class="main-header">🏢 SITE MONITORING DASHBOARD</div>', unsafe_allow_html=True)

# Get all sites
sites = db.get_all_sites(enabled_only=True)

if sites.empty:
    st.markdown("""
        <div style="background: linear-gradient(135deg, #3d3d1f 0%, #332e18 100%);
                    padding: 30px; border-radius: 8px; text-align: center;
                    border: 1px solid #5a5230; color: #f0e68c; margin-top: 40px;">
            <h3 style="color: #f0e68c; margin-bottom: 10px;">📝 No Sites Configured</h3>
            <p style="color: #d4c57a;">Contact your administrator to add sites to the monitoring system.</p>
        </div>
    """, unsafe_allow_html=True)
    st.stop()

with st.sidebar:
    st.markdown("#### 🔧 Dashboard Controls")
    reload_clicked = st.button("🔄 Reload Dashboard", use_container_width=True)
    st.markdown("---")
    
    # Daily Scheduler Status - Compact
    st.markdown("#### Daily Scheduler")
    try:
        scheduler_status = get_scheduler_status()
        
        # Status indicator - Compact single line
        status_text = ""
        if scheduler_status.get("running", False):
            if scheduler_status.get("refresh_in_progress", False):
                status_text = "● Running (refresh)"
            else:
                status_text = "● Running"
        else:
            status_text = "● Stopped"
        
        st.caption(status_text)
        
        # Last run info - Compact
        if scheduler_status.get("has_run_today", False):
            last_run = scheduler_status.get("last_run_date")
            if last_run:
                st.caption(f"✓ {last_run.strftime('%Y-%m-%d')}")
        else:
            st.caption("○ Not run today")
        
        # Time info - Compact
        if scheduler_status.get("within_window", False):
            remaining = scheduler_status.get("remaining_time")
            if remaining is not None:
                st.caption(f"⏱ {remaining:.0f}m left")
        else:
            time_until = scheduler_status.get("time_until_11am", 0)
            if time_until and time_until > 0:
                hours = int(time_until // 3600)
                minutes = int((time_until % 3600) // 60)
                if hours > 0:
                    st.caption(f"⏰ {hours}h {minutes}m")
                else:
                    st.caption(f"⏰ {minutes}m")
            else:
                st.caption("⏰ Outside window")
        
        st.caption("11 AM - 5 PM")
        
    except Exception as e:
        st.caption("● Status unavailable")
        import logging
        logging.getLogger(__name__).error(f"Scheduler status error: {e}", exc_info=True)
    
    st.markdown("---")
    st.markdown("#### 🏢 Select Site")
    selected_site_name = st.selectbox(
        "Select Site",
        sites['site_name'].tolist(),
        label_visibility="collapsed",
    )
    st.markdown("---")
    st.markdown("#### ⚡ Quick Actions")
    trigger_monitor_refresh = st.button("📡 Refresh Monitoring", use_container_width=True)
    trigger_camera_refresh = st.button("📸 Refresh Cameras", use_container_width=True)

if reload_clicked:
    st.session_state.pop(JSON_SYNC_STATE_KEY, None)
    st.session_state.pop(JSON_FEEDBACK_STATE_KEY, None)
    st.rerun()

# Get selected site
site_data = db.get_site_by_name(selected_site_name)
if site_data is None:
    st.error(f"Site '{selected_site_name}' not found.")
    st.stop()

camera_labels = get_site_camera_labels(site_data)
camera_count = len(camera_labels)

if trigger_monitor_refresh:
    with st.spinner(f"Refreshing monitoring for {selected_site_name}..."):
        monitor_ok, monitor_log = run_manual_refresh(selected_site_name)
    # Store feedback with site-specific key
    # Store timestamp in IST timezone for consistency
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
    monitor_key = f"monitor_refresh_feedback_{selected_site_name}"
    st.session_state[monitor_key] = {
        "ok": monitor_ok,
        "log": monitor_log,
        "timestamp": datetime.now(IST),  # Store with IST timezone
        "source": "Manual",  # Mark as manual update
    }
    if monitor_ok:
        st.success(f"✅ Monitoring refresh completed for {selected_site_name}")
    else:
        st.error(f"❌ Monitoring refresh failed for {selected_site_name}")
        if monitor_log:
            with st.expander("Error Details", expanded=False):
                st.text(monitor_log)
    st.rerun()

if trigger_camera_refresh:
    with st.spinner(f"Refreshing cameras for {selected_site_name}..."):
        capture_ok, capture_log = run_camera_capture_for_site(selected_site_name)
    
    # Parse the output to determine if images were actually captured
    images_captured = "Successfully captured" in capture_log or "Images updated" in capture_log
    no_cameras = "No cameras configured" in capture_log
    all_failed = "Failed to capture any images" in capture_log
    
    # Store feedback with site-specific key
    # Store timestamp in IST timezone for consistency
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
    camera_key = f"camera_refresh_feedback_{selected_site_name}"
    st.session_state[camera_key] = {
        "ok": capture_ok,
        "log": capture_log,
        "timestamp": datetime.now(IST),  # Store with IST timezone
        "source": "Manual",  # Mark as manual update
        "images_captured": images_captured,
        "all_failed": all_failed,
    }
    
    if no_cameras:
        st.warning(f"⚠️ No cameras configured for {selected_site_name}. Please configure cameras via Admin panel.")
    elif images_captured:
        st.success(f"✅ Camera capture completed for {selected_site_name} - Fresh images captured!")
    elif all_failed:
        st.warning(f"⚠️ Failed to capture fresh images for {selected_site_name}. Showing old images (if available).")
    elif capture_ok:
        st.success(f"✅ Camera capture completed for {selected_site_name}")
    else:
        st.error(f"❌ Camera capture failed for {selected_site_name}")
    
    if capture_log:
        with st.expander("Capture Details", expanded=False):
            st.text(capture_log)
    st.rerun()


# site_data is guaranteed to be a Series (not None) at this point
stored_status_text = (site_data.get("ssh_status_manual") or "").strip()
router_val = "YES" if site_data.get("router_configured") else "NO"
type_val = site_data.get('type', 'UNKNOWN')
latest_code = (site_data.get("latest_code_update") or "NO").upper()

latest_result = db.get_latest_result(site_data['id'])
ping_value = download_value = upload_value = None
checked_at_value = "Never"
latest_ssh_status = ""
if latest_result is not None:
    if pd.notna(latest_result.get("ping_ms")):
        ping_value = float(latest_result["ping_ms"])
    if pd.notna(latest_result.get("download_mbps")):
        download_value = float(latest_result["download_mbps"])
    if pd.notna(latest_result.get("upload_mbps")):
        upload_value = float(latest_result["upload_mbps"])
    if pd.notna(latest_result.get("checked_at")):
        checked_at_value = latest_result["checked_at"]
    status_val = latest_result.get("ssh_status")
    if isinstance(status_val, str) and status_val.strip():
        latest_ssh_status = status_val.strip()

if latest_ssh_status:
    manual_status_display = latest_ssh_status
elif stored_status_text:
    manual_status_display = stored_status_text
else:
    manual_status_display = "NOT SET"

# site_data is guaranteed to be a Series (not None) at this point
site_name_for_folder = str(site_data.get('site_name', selected_site_name))
site_folder = Path(IMAGE_BASE_DIR) / site_name_for_folder
old_image_flag = (site_folder / ".old_images").exists()
old_image_note = None
if old_image_flag:
    try:
        old_image_note = (site_folder / ".old_images").read_text(encoding="utf-8").strip()
    except OSError:
        old_image_note = None

left_col, right_col = st.columns(2, gap="small")

with left_col:
    # Get site-specific feedback keys
    monitor_key = f"monitor_refresh_feedback_{selected_site_name}"
    camera_key = f"camera_refresh_feedback_{selected_site_name}"
    monitor_feedback = st.session_state.get(monitor_key)
    camera_feedback = st.session_state.get(camera_key)
    
    # Get camera status map once and reuse it
    # site_data is guaranteed to be a Series (not None) at this point
    camera_status_map = db.get_latest_camera_statuses(site_data['id'])

    st.markdown('<div class="section-header">📋 Site Information</div>', unsafe_allow_html=True)
    # site_data is guaranteed to be a Series (not None) at this point
    site_info_tiles = [
        ("Site Name", site_data["site_name"]),
        ("SSH Status", manual_status_display),
        ("Zero Tier ID", site_data["zerotier_ip"]),
        ("Router Configured", router_val),
        ("Latest Code Update", latest_code),
    ]
    render_tile_grid(site_info_tiles)

    st.markdown('<div class="section-header">🌐 Internet Status</div>', unsafe_allow_html=True)
    
    # Get monitoring timestamp - prioritize button feedback, then database value
    mf = monitor_feedback
    if mf and mf.get("timestamp"):
        # Manual update from button click
        monitor_last = format_timestamp_ist(mf.get("timestamp"), source=mf.get("source", "Manual"))
    else:
        # Database timestamp - assume from scheduler (Auto)
        monitor_last = format_timestamp_ist(checked_at_value, source="Auto")
    
    # Get camera timestamp - prioritize button feedback, then database value
    camera_last = "Never"
    if camera_feedback and camera_feedback.get("timestamp"):
        # Manual update from button click
        camera_last = format_timestamp_ist(camera_feedback.get("timestamp"), source=camera_feedback.get("source", "Manual"))
    else:
        # Get latest camera check timestamp from database (using already fetched camera_status_map)
        if camera_status_map:
            # Find the most recent checked_at timestamp from all cameras
            latest_timestamps = []
            for status_info in camera_status_map.values():
                if status_info and status_info.get("checked_at"):
                    checked_at = status_info.get("checked_at")
                    if checked_at:
                        latest_timestamps.append(checked_at)
            
            if latest_timestamps:
                # Sort to get the most recent (handle both string and datetime types)
                try:
                    # Try sorting as strings first
                    latest_timestamps.sort(key=lambda x: str(x), reverse=True)
                    most_recent = latest_timestamps[0]
                except:
                    most_recent = latest_timestamps[0] if latest_timestamps else None
                
                if most_recent:
                    # Database timestamp - assume from scheduler (Auto)
                    camera_last = format_timestamp_ist(most_recent, source="Auto")
    
    internet_tiles = [
        ("Type", type_val),
        ("Last Checked (Monitoring)", monitor_last),
        ("Last Checked (Cameras)", camera_last),
    ]
    render_tile_grid(internet_tiles)

    ping_val = f"{ping_value:.0f} ms" if ping_value is not None else "N/A"
    download_val = f"{download_value:.1f} Mbps" if download_value is not None else "N/A"
    upload_val = f"{upload_value:.1f} Mbps" if upload_value is not None else "N/A"
    metric_tiles = [
        ("Ping", ping_val, f"color:{ping_color(ping_value)}", "⚡"),
        ("Download Speed", download_val, f"color:{download_color(download_value)}", "⬇️"),
        ("Upload Speed", upload_val, f"color:{upload_color(upload_value)}", "⬆️"),
    ]
    render_tile_grid(metric_tiles)

    st.markdown('<div class="section-header">📹 Camera Status</div>', unsafe_allow_html=True)
    if not camera_labels:
        st.markdown("""
            <div style="background: linear-gradient(135deg, #2a2a2a 0%, #242424 100%);
                        padding: 6px; border-radius: 4px; text-align: center;
                        border: 1px solid #3a3a3a; color: #888; font-size: 14px; margin-bottom: 0;">
                📹 No cameras configured • Update via Admin panel
            </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown('<div class="camera-status-container">', unsafe_allow_html=True)
        # camera_status_map already fetched earlier, reusing it
        camera_rows = []
        for idx, cam in enumerate(camera_labels, 1):
            ip = CAMERA_IP_MAP.get(cam, "N/A")
            status_info = camera_status_map.get(cam)
            if status_info is None:
                status_text = "⚪ Unknown"
            else:
                status_text = "🟢 Online" if status_info["success"] else "🔴 Offline"
            camera_rows.append({"S.No.": idx, "Camera": cam, "IP": ip, "Status": status_text})
        df = pd.DataFrame(camera_rows)
        df = df.set_index("S.No.")
        st.table(df)
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="section-header">📝 Remarks</div>', unsafe_allow_html=True)
    st.text_area(
        "Remarks",
        # site_data is guaranteed to be a Series (not None) at this point
        value=(site_data.get("remarks") or ""),
        height=45,
        disabled=True,
        label_visibility="collapsed"
    )

with right_col:
    st.markdown('<div class="section-header">📸 Camera Images</div>', unsafe_allow_html=True)
    if not camera_labels:
        st.markdown("""
            <div style="background: linear-gradient(135deg, #2a2a2a 0%, #242424 100%);
                        padding: 20px; border-radius: 6px; text-align: center;
                        border: 1px solid #3a3a3a; color: #888; font-size: 14px;">
                📸 No camera feeds available<br>
                <small style="color: #666; font-size: 12px;">Configure cameras via Admin panel</small>
            </div>
        """, unsafe_allow_html=True)
    else:
        cols_per_row = 3
        rows = (len(camera_labels) + cols_per_row - 1) // cols_per_row
        for row_idx in range(rows):
            row_cols = st.columns(cols_per_row, gap="small")
            for col_idx in range(cols_per_row):
                cam_idx = row_idx * cols_per_row + col_idx
                if cam_idx >= len(camera_labels):
                    break
                cam = camera_labels[cam_idx]
                img_path = site_folder / f"{cam}.jpg"
                label = f"{cam}"
                with row_cols[col_idx]:
                    st.markdown(f'<div class="camera-label">{label}</div>', unsafe_allow_html=True)
                    if img_path.exists():
                        st.image(str(img_path), use_container_width=True)
                        if old_image_flag and row_idx == 0 and col_idx == 0:
                            tag_text = "⚠️ Old images"
                            if old_image_note:
                                tag_text += f" ({old_image_note})"
                            st.caption(tag_text)
                    else:
                        st.caption("No Image")

st.markdown("<hr style='margin: 2px 0; border: none; border-top: 1px solid #333;'>", unsafe_allow_html=True)
st.markdown('<div class="footer-text">🔒 Read-Only Dashboard • Contact Administrator for Changes</div>', unsafe_allow_html=True)
