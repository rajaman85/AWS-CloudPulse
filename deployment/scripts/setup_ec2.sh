#!/usr/bin/env bash
set -euo pipefail

# Provision Ubuntu 24.04 LTS EC2 host for CloudPulse (t3.micro friendly)
if [ ! -f /swapfile ]; then
  sudo fallocate -l 1G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip nginx sqlite3

sudo mkdir -p /opt/cloudpulse /var/lib/cloudpulse /var/lib/cloudpulse/backups /var/www/cloudpulse /var/log/cloudpulse /etc/cloudpulse
sudo chown -R ubuntu:ubuntu /opt/cloudpulse /var/lib/cloudpulse /var/www/cloudpulse /var/log/cloudpulse

# Copy built frontend static assets
rm -rf /var/www/cloudpulse/*
cp -r /opt/cloudpulse/frontend_dist/* /var/www/cloudpulse/

# Set up Python virtual environment & install backend dependencies
if [ ! -d /opt/cloudpulse/backend/.venv ]; then
  python3 -m venv /opt/cloudpulse/backend/.venv
fi
/opt/cloudpulse/backend/.venv/bin/pip install --upgrade pip
/opt/cloudpulse/backend/.venv/bin/pip install -r /opt/cloudpulse/backend/requirements.txt

# Configure Nginx reverse proxy (port 80 -> 127.0.0.1:8000)
sudo cp /opt/cloudpulse/deployment/nginx/cloudpulse.conf /etc/nginx/sites-available/cloudpulse
sudo rm -f /etc/nginx/sites-enabled/default
sudo ln -sf /etc/nginx/sites-available/cloudpulse /etc/nginx/sites-enabled/cloudpulse
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

# Configure systemd service
sudo cp /opt/cloudpulse/deployment/systemd/cloudpulse.service /etc/systemd/system/cloudpulse.service
sudo systemctl daemon-reload
sudo systemctl enable cloudpulse
sudo systemctl restart cloudpulse

# Configure daily SQLite backup cron
chmod +x /opt/cloudpulse/deployment/scripts/backup_sqlite.sh
( (crontab -l 2>/dev/null || true) | grep -v "backup_sqlite.sh" || true; echo "0 2 * * * /opt/cloudpulse/deployment/scripts/backup_sqlite.sh >> /var/log/cloudpulse/backup.log 2>&1" ) | crontab -

echo "CloudPulse EC2 provisioning completed."
