# Site Monitoring Dashboard

A comprehensive web-based dashboard for monitoring multiple remote sites, their internet connectivity, SSH status, and camera systems. Built with Streamlit, this dashboard provides real-time monitoring, automated daily checks, and camera image capture capabilities.

## Features

- 🏢 **Multi-Site Management**: Monitor multiple remote sites from a single dashboard
- 📡 **Internet Connectivity Monitoring**: Real-time SSH status, ping latency, download/upload speeds
- 📸 **Camera System Integration**: Live camera status monitoring and image capture
- ⏰ **Automated Daily Monitoring**: Scheduled monitoring runs daily between 11 AM - 5 PM
- 🎨 **Modern UI**: Clean, responsive interface with color-coded status indicators
- 📊 **Performance Metrics**: Visual indicators for connection quality and speed
- 🔄 **Manual Refresh**: On-demand monitoring and camera refresh capabilities

## Screenshots

The dashboard provides:
- Site information and status overview
- Internet connectivity metrics (ping, download, upload speeds)
- Camera status table with online/offline indicators
- Live camera image gallery
- Daily scheduler status and controls

## Prerequisites

- Python 3.8 or higher
- pip package manager
- Access to remote sites via SSH
- ZeroTier network access (for site connectivity)

## Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd Dashboard
   ```

2. **Create a virtual environment (recommended)**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your credentials
   ```

5. **Configure your settings**
   - Edit `config.py` or set environment variables
   - Add your site information via the Admin panel

## Configuration

### Environment Variables

Create a `.env` file in the root directory with the following variables:

```env
# Admin Panel
ADMIN_PASSWORD=your_secure_password_here

# SSH Credentials
SSH_USERNAME=your_ssh_username
SSH_PASSWORD=your_ssh_password
SSH_TIMEOUT=10

# Camera Credentials
CAMERA_USERNAME=admin
CAMERA_PASSWORD=your_camera_password

# Camera IP Addresses (optional, defaults in config.py)
CAMERA_GI1_IP=192.168.125.104
CAMERA_GI2_IP=192.168.125.106
CAMERA_GO1_IP=192.168.125.105
CAMERA_GO2_IP=192.168.125.108
CAMERA_WI1_IP=192.168.125.111
CAMERA_WI2_IP=192.168.125.113

# Database
DATABASE_FILE=monitor.db

# Image Storage
IMAGE_BASE_DIR=camera_images
```

### Camera Configuration

The system supports 6 camera presets by default:
- GI1, GI2 (Gate In cameras)
- GO1, GO2 (Gate Out cameras)
- WI1, WI2 (Warehouse cameras)

You can configure which cameras are active for each site via the Admin panel.

## Usage

### Starting the Dashboard

```bash
streamlit run Dashboard.py
```

The dashboard will open in your default web browser at `http://localhost:8501`

### Admin Panel

Access the admin panel to:
- Add/Edit/Delete sites
- Configure camera presets for each site
- Sync sites from JSON file
- Run manual monitoring cycles
- Capture camera images manually

**Note**: The main dashboard is read-only. All configuration changes must be made through the Admin panel.

### Daily Scheduler

The dashboard includes an automated scheduler that:
- Runs daily between 11 AM - 5 PM
- Monitors all enabled sites
- Captures camera images
- Updates status and metrics automatically

Scheduler status is displayed in the sidebar.

## Project Structure

```
Dashboard/
├── Dashboard.py          # Main dashboard application
├── admin.py              # Admin panel for site management
├── config.py             # Configuration settings
├── database.py           # Database operations
├── monitoring.py         # Site monitoring logic
├── camera_capture.py     # Camera image capture
├── background_monitor.py # Background monitoring script
├── daily_scheduler.py    # Automated scheduler
├── manual_refresh.py     # Manual refresh script
├── utils.py              # Utility functions
├── pages/                # Additional Streamlit pages
│   └── 01_Ping_Health.py
├── requirements.txt      # Python dependencies
└── README.md            # This file
```

## Features in Detail

### Site Monitoring
- SSH connectivity testing
- Ping latency measurement
- Internet speed testing (download/upload)
- Connection type detection
- Response time tracking

### Camera Monitoring
- Camera status checking (online/offline)
- RTSP stream capture via SSH tunnel
- Image storage and management
- Multi-camera support per site

### Dashboard Sections
1. **Site Information**: Basic site details and configuration
2. **Internet Status**: Connectivity metrics and last check timestamps
3. **Camera Status**: Table showing all cameras and their status
4. **Camera Images**: Live image gallery from all cameras
5. **Remarks**: Site-specific notes and information

## Troubleshooting

### Common Issues

1. **Database not found**: The database will be created automatically on first run
2. **SSH connection fails**: Check SSH credentials and network connectivity
3. **Camera images not loading**: Verify camera IPs and credentials
4. **Scheduler not running**: Check system time and ensure it's within 11 AM - 5 PM window

### Logs

Check `dashboard.log` for detailed error messages and debugging information.

## Security Notes

⚠️ **Important**: 
- Never commit `.env` files or database files to version control
- Change default passwords before deploying to production
- Use strong passwords for admin panel and SSH access
- The `.gitignore` file is configured to exclude sensitive data

## Development

### Adding New Features

The codebase is modular:
- `database.py`: Database operations
- `monitoring.py`: Monitoring logic
- `camera_capture.py`: Camera operations
- `Dashboard.py`: Main UI

### Testing

Test individual components:
```bash
python -m pytest  # If tests are added
python manual_refresh.py  # Test monitoring
python camera_capture.py --site "SiteName"  # Test camera capture
```

## License

[Specify your license here]

## Contributing

[Add contribution guidelines if applicable]

## Support

For issues and questions, please open an issue on GitHub or contact the administrator.

---

**Note**: This dashboard is designed for internal network monitoring. Ensure proper security measures are in place before deploying to production.

