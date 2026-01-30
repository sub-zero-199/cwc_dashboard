# PM2 Management Commands

## Quick Reference

### Check Status
```bash
# View all running services
pm2 status

# View detailed info
pm2 show dashboard
pm2 show admin
```

### Start Services
```bash
# Start all services from ecosystem.config.js
pm2 start ecosystem.config.js

# Start specific service
pm2 start dashboard
pm2 start admin

# Start with specific name
pm2 start ecosystem.config.js --only dashboard
pm2 start ecosystem.config.js --only admin
```

### Stop Services
```bash
# Stop all services
pm2 stop all

# Stop specific service
pm2 stop dashboard
pm2 stop admin
```

### Restart Services
```bash
# Restart all services
pm2 restart all

# Restart specific service
pm2 restart dashboard
pm2 restart admin

# Graceful reload (zero-downtime)
pm2 reload dashboard
pm2 reload admin
```

### View Logs
```bash
# View all logs
pm2 logs

# View specific service logs
pm2 logs dashboard
pm2 logs admin

# View last N lines
pm2 logs --lines 100

# Clear logs
pm2 flush
```

### Monitor Services
```bash
# Real-time monitoring
pm2 monit

# View process info
pm2 describe dashboard
pm2 describe admin
```

### Delete Services
```bash
# Delete all services
pm2 delete all

# Delete specific service
pm2 delete dashboard
pm2 delete admin
```

### Save & Startup
```bash
# Save current PM2 process list
pm2 save

# Setup PM2 to start on system boot
pm2 startup

# Remove PM2 from startup
pm2 unstartup
```

### Useful Commands
```bash
# View PM2 version
pm2 --version

# Kill PM2 daemon
pm2 kill

# Resurrect saved processes
pm2 resurrect

# Update ecosystem config and restart
pm2 restart ecosystem.config.js

# View memory usage
pm2 list --sort memory

# View CPU usage
pm2 list --sort cpu
```

## Common Workflows

### Full Restart (Recommended)
```bash
cd /home/lynkit/Desktop/Dashboard
pm2 stop all
pm2 delete all
pm2 start ecosystem.config.js
pm2 save
pm2 status
```

### Restart After Code Changes
```bash
cd /home/lynkit/Desktop/Dashboard
pm2 restart all
pm2 logs --lines 50
```

### Check if Services are Running
```bash
pm2 status
# Should show:
# - dashboard (port 8501)
# - admin (port 8502)
```

### View Recent Errors
```bash
# Check error logs
tail -f logs/dashboard-error.log
tail -f logs/admin-error.log

# Or use PM2 logs
pm2 logs dashboard --err
pm2 logs admin --err
```

### Restart Specific Service
```bash
# If only dashboard needs restart
pm2 restart dashboard

# If only admin needs restart
pm2 restart admin
```

## Troubleshooting

### Service Not Starting
```bash
# Check PM2 logs
pm2 logs dashboard --lines 100

# Check if port is in use
netstat -tulpn | grep 8501
netstat -tulpn | grep 8502

# Kill process on port if needed
sudo lsof -ti:8501 | xargs kill -9
sudo lsof -ti:8502 | xargs kill -9
```

### Service Crashed
```bash
# Check error logs
pm2 logs dashboard --err --lines 50

# Restart service
pm2 restart dashboard

# If keeps crashing, check ecosystem.config.js
cat ecosystem.config.js
```

### Clear All and Start Fresh
```bash
cd /home/lynkit/Desktop/Dashboard
pm2 kill
pm2 start ecosystem.config.js
pm2 save
pm2 status
```

