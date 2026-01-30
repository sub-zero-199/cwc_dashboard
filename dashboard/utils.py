"""
Shared utility functions to avoid code duplication
"""

import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from database import parse_camera_config
from config import CAMERA_NAMES

# IST timezone
IST = ZoneInfo("Asia/Kolkata")


def get_site_camera_labels(site_row):
    """
    Get camera labels for a site from camera_config or camera_count.
    Shared function to avoid duplication.
    """
    labels = parse_camera_config(site_row.get("camera_config"))
    if labels:
        return labels
    count = int(site_row.get("camera_count") or 0)
    if count:
        return CAMERA_NAMES[:count]
    return []


def resolve_credentials(site_dict):
    """
    Resolve SSH credentials from site dict or use defaults.
    Shared function to avoid duplication.
    Returns: (username: str, password: str)
    """
    from config import DEFAULT_SSH_USERNAME, DEFAULT_SSH_PASSWORD
    
    username_raw = site_dict.get("ssh_username")
    if username_raw is None or (isinstance(username_raw, float) and pd.isna(username_raw)):
        username: str = DEFAULT_SSH_USERNAME
    else:
        username = str(username_raw).strip() or DEFAULT_SSH_USERNAME

    password_raw = site_dict.get("ssh_password")
    if password_raw is None or (isinstance(password_raw, float) and pd.isna(password_raw)):
        password: str = DEFAULT_SSH_PASSWORD
    else:
        password = str(password_raw).strip() or DEFAULT_SSH_PASSWORD

    return username, password


def format_timestamp_ist(timestamp, source="Manual"):
    """
    Convert timestamp to IST and format with Auto/Manual indicator.
    
    Args:
        timestamp: Can be datetime, string, pandas Timestamp, or None
        source: "Auto" for scheduler updates, "Manual" for manual updates
    
    Returns:
        Formatted string like "2024-01-15 14:30:45 IST (Manual)" or "Never"
    """
    if timestamp is None:
        return "Never"
    
    try:
        # Handle different timestamp types
        if isinstance(timestamp, str):
            # Try parsing common formats
            for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"]:
                try:
                    dt = datetime.strptime(timestamp.split('.')[0], fmt)
                    break
                except ValueError:
                    continue
            else:
                # If parsing fails, return as-is with source
                return f"{timestamp} IST ({source})"
        elif hasattr(timestamp, 'to_pydatetime'):
            # pandas Timestamp
            dt = timestamp.to_pydatetime()
        elif isinstance(timestamp, datetime):
            dt = timestamp
        else:
            # Try converting to string first
            dt = datetime.fromisoformat(str(timestamp))
        
        # Convert to IST
        if dt.tzinfo is None:
            # Naive datetime - need to determine timezone
            # For database timestamps (from SQLite), assume UTC
            # For datetime.now() timestamps, they're in system local time
            # We'll assume UTC for database timestamps (older) and local for recent ones
            # Simple heuristic: if timestamp is very recent (within 2 hours), assume local timezone
            try:
                import time
                from datetime import timedelta
                now_naive = datetime.now()
                time_diff = abs((dt - now_naive).total_seconds())
                
                if time_diff < 7200:  # Within 2 hours, assume it's from datetime.now() (local time)
                    # Get system timezone
                    if time.daylight:
                        local_tz = ZoneInfo(time.tzname[1])  # DST timezone
                    else:
                        local_tz = ZoneInfo(time.tzname[0])  # Standard timezone
                    # Fallback to UTC if timezone detection fails
                    try:
                        dt = dt.replace(tzinfo=local_tz)
                    except:
                        dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                else:
                    # Likely database timestamp, assume UTC
                    dt = dt.replace(tzinfo=ZoneInfo("UTC"))
            except:
                # Fallback: assume UTC for database timestamps
                dt = dt.replace(tzinfo=ZoneInfo("UTC"))
        
        # Convert to IST
        dt_ist = dt.astimezone(IST)
        
        # Format with source indicator
        return f"{dt_ist.strftime('%Y-%m-%d %H:%M:%S')} IST ({source})"
    except Exception as e:
        # If conversion fails, return original with source
        return f"{str(timestamp)} IST ({source})"

