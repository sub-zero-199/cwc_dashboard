import json
import subprocess
import sys

import streamlit as st
import time
from pathlib import Path

from config import *
from database import db, parse_camera_config, serialize_camera_config

SITES_JSON_PATH = SITES_JSON_FILE if isinstance(SITES_JSON_FILE, Path) else Path(SITES_JSON_FILE)
MANUAL_MONITOR_SCRIPT = BASE_DIR / "manual_refresh.py"
CAMERA_CAPTURE_SCRIPT = BASE_DIR / "camera_capture.py"
CAMERA_OPTIONS = CAMERA_NAMES
JSON_SYNC_STATE_KEY = "json_sync_last_mtime"
JSON_FEEDBACK_STATE_KEY = "json_sync_feedback_auto"


def render_camera_selector(key_prefix: str, selected=None):
    selected = selected or []
    selected_set = set(selected)
    updated = []
    cols = st.columns(3)
    for idx, cam in enumerate(CAMERA_OPTIONS):
        col = cols[idx % len(cols)]
        with col:
            checked = st.checkbox(
                cam,
                value=cam in selected_set,
                key=f"{key_prefix}_{cam}"
            )
        if checked:
            updated.append(cam)
    st.caption(f"Selected cameras: {len(updated)}")
    return updated


def sanitize_camera_selection(labels):
    cleaned = []
    for label in labels or []:
        if label in CAMERA_OPTIONS and label not in cleaned:
            cleaned.append(label)
    return cleaned


def load_sites_from_json():
    if not SITES_JSON_PATH.exists():
        return []
    try:
        with SITES_JSON_PATH.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
            if isinstance(data, list):
                return [
                    entry for entry in data
                    if isinstance(entry, dict)
                    and "site_name" in entry
                    and "zerotier_ip" in entry
                ]
    except json.JSONDecodeError:
        pass
    return []


def upsert_site_in_json(site_name: str, zerotier_ip: str):
    sites = load_sites_from_json()
    for entry in sites:
        if entry.get("site_name") == site_name:
            entry["zerotier_ip"] = zerotier_ip
            break
    else:
        sites.append({"site_name": site_name, "zerotier_ip": zerotier_ip})

    SITES_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SITES_JSON_PATH.open("w", encoding="utf-8") as fp:
        json.dump(sites, fp, indent=2)


def delete_site_from_json(site_name: str):
    if not SITES_JSON_PATH.exists():
        return
    sites = load_sites_from_json()
    new_sites = [entry for entry in sites if entry.get("site_name") != site_name]
    if len(new_sites) == len(sites):
        return
    SITES_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SITES_JSON_PATH.open("w", encoding="utf-8") as fp:
        json.dump(new_sites, fp, indent=2)


def sync_sites_from_json_to_db():
    entries = load_sites_from_json()
    summary = {
        "total_entries": len(entries),
        "added": 0,
        "updated": 0,
        "skipped_invalid": 0,
        "duplicates": [],
        "errors": [],
    }

    seen_names = set()

    for entry in entries:
        name = (entry.get("site_name") or "").strip()
        ip_address = (entry.get("zerotier_ip") or "").strip()

        if not name or not ip_address:
            summary["skipped_invalid"] += 1
            continue

        if name in seen_names:
            summary["duplicates"].append(name)
            continue
        seen_names.add(name)

        existing = db.get_site_by_name(name)
        if existing is None:
            success, message = db.add_site(
                site_name=name,
                zerotier_ip=ip_address,
                ssh_username=None,
                ssh_password=None,
                router_configured=False,
                latest_code_update="NO",
                site_type="UNKNOWN",
                remarks="",
            )
            if success:
                summary["added"] += 1
                Path(IMAGE_BASE_DIR, name).mkdir(parents=True, exist_ok=True)
            else:
                summary["errors"].append(f"{name}: {message}")
        else:
            try:
                db.update_site(existing["id"], zerotier_ip=ip_address)
                summary["updated"] += 1
            except Exception as exc:
                summary["errors"].append(f"{name}: {exc}")

    return summary


def run_python_script(script_path: Path):
    if not script_path.exists():
        return False, "", f"Script not found: {script_path}"
    try:
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        success = result.returncode == 0
        output = result.stdout.strip()
        errors = result.stderr.strip()
        return success, output, errors
    except Exception as exc:
        return False, "", str(exc)

st.set_page_config(page_title="Admin Panel", page_icon="⚙️", layout="wide")

# ===== Refresh Button =====
if st.button("🔄 Refresh"):
    st.session_state.pop(JSON_SYNC_STATE_KEY, None)
    st.session_state.pop(JSON_FEEDBACK_STATE_KEY, None)
    st.rerun()

# Initialize unified session state for all pages
if 'app_authenticated' not in st.session_state:
    st.session_state.app_authenticated = False
if 'admin_authenticated' not in st.session_state:
    st.session_state.admin_authenticated = False

# Authentication - Admin page ONLY accepts ADMIN_PASSWORD
# Admin page checks ONLY admin_authenticated (not app_authenticated)
if not st.session_state.admin_authenticated:
    st.title("🔐 Admin Login")
    password = st.text_input("Enter Admin Password", type="password")
    
    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("🔓 Login", type="primary"):
            # Admin page ONLY accepts ADMIN_PASSWORD
            if password == ADMIN_PASSWORD:
                st.session_state.admin_authenticated = True
                st.session_state.app_authenticated = True  # Also set unified state for single sign-on
                st.success("✅ Access granted!")
                time.sleep(1)
                st.rerun()
            else:
                st.error("❌ Incorrect password")
    st.stop()

# Logout button
if st.sidebar.button("🚪 Logout"):
    st.session_state.admin_authenticated = False
    st.session_state.app_authenticated = False
    st.rerun()

# Admin Interface
st.title("⚙️ Admin Panel")


def auto_sync_from_json():
    if not SITES_JSON_PATH.exists():
        return
    current_mtime = SITES_JSON_PATH.stat().st_mtime
    last_synced = st.session_state.get(JSON_SYNC_STATE_KEY)
    if last_synced == current_mtime:
        return
    summary = sync_sites_from_json_to_db()
    st.session_state[JSON_SYNC_STATE_KEY] = current_mtime
    st.session_state[JSON_FEEDBACK_STATE_KEY] = summary


auto_sync_from_json()
auto_feedback = st.session_state.pop(JSON_FEEDBACK_STATE_KEY, None)
if auto_feedback:
    st.success(
        f"Auto-synced JSON → DB (added {auto_feedback['added']}, "
        f"updated {auto_feedback['updated']}, skipped invalid {auto_feedback['skipped_invalid']})."
    )

# Add new site
st.subheader("➕ Add New Site")

with st.form("add_site"):
    col1, col2, col3 = st.columns(3)
    
    with col1:
        new_name = st.text_input("Site Name *")
        new_ip = st.text_input("ZeroTier IP *")
    
    with col2:
        new_username = st.text_input("SSH Username (optional)")
        new_password = st.text_input("SSH Password (optional)", type="password")
    
    with col3:
        new_router = st.checkbox("Router Configured")
        new_update = st.selectbox("Latest Code Update", ["NO", "YES"])
        new_type = st.text_input("Type")
    
    new_remarks = st.text_area("Remarks", height=100)
    st.markdown("**Camera Presets**")
    new_camera_labels = render_camera_selector("new_camera_labels")
    
    if st.form_submit_button("✅ Add Site"):
        if new_name and new_ip:
            sanitized_labels = sanitize_camera_selection(new_camera_labels)
            camera_count_value = len(sanitized_labels)
            success, msg = db.add_site(
                new_name, new_ip, new_username or None, new_password or None,
                new_router, new_update, new_type, new_remarks.strip(), camera_count_value,
                serialize_camera_config(sanitized_labels)
            )
            if success:
                Path(IMAGE_BASE_DIR, new_name).mkdir(parents=True, exist_ok=True)
                try:
                    upsert_site_in_json(new_name, new_ip)
                except Exception as exc:
                    st.warning(f"Site added but failed to update JSON list: {exc}")
                st.success(msg)
                time.sleep(1)
                st.rerun()
            else:
                st.error(msg)
        else:
            st.error("Site Name and ZeroTier IP are required!")

st.markdown("---")

st.subheader("🛠 Maintenance Tools")
col_run_monitor, col_capture = st.columns(2)

with col_run_monitor:
    if st.button("▶️ Run Monitoring Cycle", use_container_width=True):
        with st.spinner("Running manual monitoring cycle..."):
            ok, out, err = run_python_script(MANUAL_MONITOR_SCRIPT)
        if ok:
            st.success("Monitoring cycle completed.")
        else:
            st.error("Monitoring cycle failed. Check logs below.")
        if out:
            with st.expander("Monitoring output"):
                st.code(out, language="bash")
        if err:
            with st.expander("Monitoring errors"):
                st.code(err, language="bash")

with col_capture:
    if st.button("📸 Capture Camera Images", use_container_width=True):
        with st.spinner("Running camera capture script..."):
            ok, out, err = run_python_script(CAMERA_CAPTURE_SCRIPT)
        if ok:
            st.success("Camera capture completed.")
        else:
            st.error("Camera capture failed. Check logs below.")
        if out:
            with st.expander("Camera capture output"):
                st.code(out, language="bash")
        if err:
            with st.expander("Camera capture errors"):
                st.code(err, language="bash")

st.markdown("---")

st.subheader("📦 Sync Sites From JSON")

json_sync_feedback = st.session_state.pop("json_sync_feedback", None)
if json_sync_feedback:
    st.success(
        f"JSON sync complete. Added: {json_sync_feedback['added']}, "
        f"Updated: {json_sync_feedback['updated']}, "
        f"Skipped invalid: {json_sync_feedback['skipped_invalid']}."
    )
    if json_sync_feedback["duplicates"]:
        st.warning("Duplicate names skipped: " + ", ".join(json_sync_feedback["duplicates"]))
    if json_sync_feedback["errors"]:
        st.error("Errors:")
        for err in json_sync_feedback["errors"]:
            st.caption(f"- {err}")

if st.button("🔁 Sync Database With JSON"):
    try:
        summary = sync_sites_from_json_to_db()
        if summary["total_entries"] == 0:
            st.warning("JSON file is empty or unreadable.")
        else:
            st.session_state["json_sync_feedback"] = summary
            time.sleep(1)
            st.rerun()
    except Exception as exc:
        st.error(f"Failed to sync from JSON: {exc}")

# List all sites
st.subheader("🏢 All Sites")

sites = db.get_all_sites(enabled_only=False)
total_sites = len(sites) if not sites.empty else 0

# Search box for filtering sites
search_query = st.text_input("🔍 Search sites (by name or IP)", placeholder="Type to filter sites...", key="site_search")

# Filter sites based on search query
if not sites.empty and search_query:
    search_lower = search_query.lower().strip()
    mask = (
        sites['site_name'].str.lower().str.contains(search_lower, na=False) |
        sites['zerotier_ip'].str.lower().str.contains(search_lower, na=False)
    )
    sites = sites[mask]
    filtered_count = len(sites)
    if search_query:
        st.caption(f"Showing {filtered_count} of {total_sites} sites")
elif total_sites > 0:
    st.caption(f"Total: {total_sites} sites")

if not sites.empty:
    for _, site in sites.iterrows():
        col1, col2, col3 = st.columns([3, 1, 1])
        
        with col1:
            # Convert pandas Series values to proper types
            enabled = bool(site.get('enabled', False))
            site_name = str(site.get('site_name', ''))
            zerotier_ip = str(site.get('zerotier_ip', ''))
            status = "🟢" if enabled else "🔴"
            st.write(f"{status} **{site_name}** - {zerotier_ip}")
        
        with col2:
            if st.button("✏️ Edit", key=f"edit_{site['id']}"):
                st.session_state[f'editing_{site["id"]}'] = True
        
        with col3:
            if st.button("🗑️ Delete", key=f"del_{site['id']}"):
                db.delete_site(site['id'])
                try:
                    site_name_str = str(site.get('site_name', ''))
                    delete_site_from_json(site_name_str)
                except Exception as exc:
                    st.warning(f"Site removed but failed to update JSON list: {exc}")
                site_name_display = str(site.get('site_name', ''))
                st.success(f"Deleted {site_name_display}")
                time.sleep(1)
                st.rerun()
        
        # Edit form
        if st.session_state.get(f'editing_{site["id"]}', False):
            with st.form(f"edit_{site['id']}"):
                st.markdown(f"**Editing: {site['site_name']}**")
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    edit_name = st.text_input("Site Name", value=site['site_name'], key=f"name_{site['id']}")
                    edit_ip = st.text_input("ZeroTier IP", value=site['zerotier_ip'], key=f"ip_{site['id']}")
                
                with col2:
                    edit_username = st.text_input("Username", value=site['ssh_username'] or "", key=f"user_{site['id']}")
                    edit_password = st.text_input("Password", type="password", key=f"pass_{site['id']}")
                
                with col3:
                    edit_router = st.checkbox("Router Configured", value=bool(site['router_configured']), key=f"router_{site['id']}")
                    edit_update = st.selectbox("Code Update", ["NO", "YES"], index=0 if site.get('latest_code_update') == 'NO' else 1, key=f"update_{site['id']}")
                    edit_enabled = st.checkbox("Enabled", value=bool(site['enabled']), key=f"enabled_{site['id']}")
                
                edit_type = st.text_input("Type", value=site['type'] or "", key=f"type_{site['id']}")
                edit_remarks = st.text_area("Remarks", value=site.get('remarks') or "", height=80, key=f"remarks_{site['id']}")
                
                st.markdown("**Camera Presets**")
                existing_camera_labels = parse_camera_config(site.get('camera_config'))
                edit_camera_labels = render_camera_selector(
                    key_prefix=f"camera_labels_{site['id']}",
                    selected=existing_camera_labels,
                )
                
                col1, col2 = st.columns(2)
                
                with col1:
                    if st.form_submit_button("💾 Save"):
                        # Convert pandas Series values to strings
                        previous_name = str(site.get('site_name', ''))
                        edit_name_str = str(edit_name) if edit_name else ""
                        edit_ip_str = str(edit_ip) if edit_ip else ""
                        
                        sanitized_labels = sanitize_camera_selection(edit_camera_labels)
                        db.update_site(
                            site_id=site['id'],
                            site_name=edit_name_str,
                            zerotier_ip=edit_ip_str,
                            ssh_username=edit_username if edit_username else None,
                            ssh_password=edit_password if edit_password else site['ssh_password'],
                            router_configured=edit_router,
                            latest_code_update=edit_update,
                            type=edit_type,
                            enabled=edit_enabled,
                            remarks=edit_remarks.strip(),
                            camera_count=len(sanitized_labels),
                            camera_config=serialize_camera_config(sanitized_labels)
                        )
                        try:
                            if edit_name_str and edit_name_str != previous_name:
                                delete_site_from_json(previous_name)
                            if edit_name_str and edit_ip_str:
                                upsert_site_in_json(edit_name_str, edit_ip_str)
                        except Exception as exc:
                            st.warning(f"Site updated but failed to sync JSON list: {exc}")

                        st.session_state[f'editing_{site["id"]}'] = False
                        st.success("✅ Updated!")
                        time.sleep(1)
                        st.rerun()
                
                with col2:
                    if st.form_submit_button("✕ Cancel"):
                        st.session_state[f'editing_{site["id"]}'] = False
                        st.rerun()
        
        st.markdown("---")
else:
    st.info("No sites found. Add your first site above!")
