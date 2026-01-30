# Environment Variables Setup

This file shows what environment variables you can set. Create a `.env` file in the root directory with your actual values.

## Required Variables

```env
# Admin Panel Password
ADMIN_PASSWORD=your_secure_admin_password_here

# SSH Credentials
SSH_USERNAME=lynkit
SSH_PASSWORD=your_ssh_password_here
SSH_TIMEOUT=10

# Camera Credentials
CAMERA_USERNAME=admin
CAMERA_PASSWORD=your_camera_password_here
```

## Optional Variables

```env
# Camera IP Addresses (defaults are in config.py)
CAMERA_GI1_IP=192.168.125.104
CAMERA_GI2_IP=192.168.125.106
CAMERA_GO1_IP=192.168.125.105
CAMERA_GO2_IP=192.168.125.108
CAMERA_WI1_IP=192.168.125.111
CAMERA_WI2_IP=192.168.125.113

# Database and Storage
DATABASE_FILE=monitor.db
IMAGE_BASE_DIR=camera_images
SITES_JSON_FILE=data/sites_list.json

# Performance Tuning
MAX_MONITOR_WORKERS=4
MAX_SPEEDTEST_WORKERS=2
SPEED_TEST_TIMEOUT=60

# Monitoring Settings
MAX_RETRIES=5
RETRY_DELAY=3600
SLOW_CONNECTION_THRESHOLD=5.0
```

## Setup Instructions

1. Copy this file to `.env`:
   ```bash
   cp ENV_SETUP.md .env
   ```

2. Edit `.env` with your actual credentials

3. Never commit `.env` to git (it's already in .gitignore)

