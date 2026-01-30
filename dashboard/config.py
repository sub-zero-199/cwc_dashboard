"""
Configuration for Site Monitoring Dashboard
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# Load sensitive data from environment variables or use these credentials directly for your case
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "lol1235")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "qwerty123")

# Database file path
DATABASE_FILE = os.getenv("DATABASE_FILE", str(BASE_DIR / "monitor.db"))

# SSH credentials defaults (using given details)
DEFAULT_SSH_USERNAME = os.getenv("SSH_USERNAME", "lynkit")
DEFAULT_SSH_PASSWORD = os.getenv("SSH_PASSWORD", "1234")
SSH_TIMEOUT = int(os.getenv("SSH_TIMEOUT", "10"))
SPEED_TEST_TIMEOUT = int(os.getenv("SPEED_TEST_TIMEOUT", "60"))

# Monitoring settings
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "5"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "3600"))  # delay in seconds (1 hour)
SLOW_CONNECTION_THRESHOLD = float(os.getenv("SLOW_CONNECTION_THRESHOLD", "5.0"))

# Camera configuration defaults (using given details)
CAMERA_NAMES = ["GI1", "GI2", "GO1", "GO2", "WI1", "WI2"]
CAMERA_IP_MAP = {
    "GI1": os.getenv("CAMERA_GI1_IP", "192.168.125.104"),
    "GI2": os.getenv("CAMERA_GI2_IP", "192.168.125.106"),
    "GO1": os.getenv("CAMERA_GO1_IP", "192.168.125.105"),
    "GO2": os.getenv("CAMERA_GO2_IP", "192.168.125.108"),
    "WI1": os.getenv("CAMERA_WI1_IP", "192.168.125.111"),
    "WI2": os.getenv("CAMERA_WI2_IP", "192.168.125.113")
}
CAMERA_USERNAME = os.getenv("CAMERA_USERNAME", "admin")
CAMERA_PASSWORD = os.getenv("CAMERA_PASSWORD", "L!NK$2@25")

# Image storage directory
IMAGE_BASE_DIR = os.getenv("IMAGE_BASE_DIR", str(BASE_DIR / "camera_images"))

# Image compression settings - optimized for fast dashboard loading
IMAGE_QUALITY = int(os.getenv("IMAGE_QUALITY", "70"))  # JPEG quality (0-100, lower = smaller file, faster loading)
IMAGE_MAX_WIDTH = int(os.getenv("IMAGE_MAX_WIDTH", "1280"))  # Max width in pixels (0 = no resize, smaller = faster)
IMAGE_MAX_HEIGHT = int(os.getenv("IMAGE_MAX_HEIGHT", "720"))  # Max height in pixels (0 = no resize, smaller = faster)

# Connectivity diagnostics
PING_DIAG_SITES = os.getenv(
    "PING_DIAG_SITES",
    "facebook.com instagram.com youtube.com twitter.com"
).split()
PING_DIAG_COUNT = int(os.getenv("PING_DIAG_COUNT", "5"))

# Sites JSON list
SITES_JSON_FILE = Path(os.getenv("SITES_JSON_FILE", str(DATA_DIR / "sites_list.json")))

# Monitoring performance tuning
DEFAULT_WORKERS = max(4, (os.cpu_count() or 4))
MAX_MONITOR_WORKERS = int(os.getenv("MAX_MONITOR_WORKERS", str(DEFAULT_WORKERS)))
MAX_SPEEDTEST_WORKERS = int(os.getenv("MAX_SPEEDTEST_WORKERS", "2"))

# Status colors for UI
STATUS_COLORS = {
    "ACCESSIBLE": "#28a745",
    "ACCESSIBLE BUT TOO SLOW": "#ffc107",
    "NOT ACCESSIBLE": "#dc3545",
    "UNKNOWN": "#6c757d"
}

# Configuration validation function to check critical values
def validate_config():
    issues = []
    if ADMIN_PASSWORD == "YourStrongAdminPasswordHere":
        issues.append("ADMIN_PASSWORD not set to a secure value")
    if DEFAULT_SSH_PASSWORD == "1234":
        issues.append("SSH_PASSWORD is set to default/weak password")
    if CAMERA_PASSWORD == "L!NK$2@25":
        issues.append("CAMERA_PASSWORD is set to default/weak password")
    if issues:
        print("⚠️ WARNING: Configuration issues detected:")
        for issue in issues:
            print(f"  - {issue}")
        print("\nPlease set environment variables or create a .env file with secure passwords")
    return len(issues) == 0

# Configure logging
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('dashboard.log'),
        logging.StreamHandler()
    ]
)

# Run validation on import if not main
if __name__ != "__main__":
    validate_config()
