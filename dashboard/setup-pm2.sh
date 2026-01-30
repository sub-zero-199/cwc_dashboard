#!/bin/bash

# Install Node.js and npm if not already installed
if ! command -v npm &> /dev/null; then
    echo "Installing npm..."
    sudo apt update
    sudo apt install -y npm
fi

# Install PM2 globally
if ! command -v pm2 &> /dev/null; then
    echo "Installing PM2..."
    sudo npm install -g pm2
fi

# Create logs directory
mkdir -p logs

# Start PM2 services
echo "Starting PM2 services..."
pm2 start ecosystem.config.js

# Save PM2 configuration
pm2 save

# Setup PM2 to start on system boot
pm2 startup

echo "PM2 services started successfully!"
echo "Use 'pm2 status' to check status"
echo "Use 'pm2 logs' to view logs"
echo "Use 'pm2 stop all' to stop all services"
echo "Use 'pm2 restart all' to restart all services"

