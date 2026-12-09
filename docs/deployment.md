# CloudPulse AWS Deployment Guide (`ap-south-1`)

This guide documents the production deployment architecture and reproducible steps used to deploy CloudPulse on AWS EC2 in **Asia Pacific (Mumbai) `ap-south-1`**.

---

## 1. AWS Prerequisites & Cost Controls

1. **AWS Monthly Budget (`CloudPulse-Monthly-5USD`)**
   - Type: Cost budget (Monthly, Recurring, `$5.00 USD`).
   - Thresholds: `50%` (`$2.50`), `80%` (`$4.00`), `100%` (`$5.00`) Actual spend email alerts.
   - Note: AWS Budgets provide alerting only and do not automatically stop EC2 instances.
2. **Cost Explorer**
   - Ensure AWS Cost Explorer is enabled in Billing & Cost Management (note: initial data population after activation can take up to 24 hours).

---

## 2. IAM Policy & EC2 Role Setup

1. Create customer-managed policy **`CloudPulse-ReadOnly-Policy`** using [deployment/iam/CloudPulse-ReadOnly-Policy.json](../deployment/iam/CloudPulse-ReadOnly-Policy.json).
2. Create IAM Role **`CloudPulse-EC2-Role`**:
   - Trusted entity: AWS Service -> **EC2** ([deployment/iam/ec2-trust-policy.json](../deployment/iam/ec2-trust-policy.json)).
   - Attached policy: **`CloudPulse-ReadOnly-Policy`** only.

---

## 3. Networking & EC2 Provisioning (`ap-south-1`)

1. **Key Pair:** Import an SSH public key (e.g., Ed25519) as `cloudpulse-key` in EC2 -> Key Pairs.
2. **Security Group (`CloudPulse-SG`):** Attach to the default VPC with inbound rules:
   - `TCP 22` (SSH): **My IP (`<your-public-ip>/32`) only**
   - `TCP 80` (HTTP): `0.0.0.0/0`
   - `TCP 443` (HTTPS): `0.0.0.0/0`
   - Do **not** open port `8000`.
3. **EC2 Instance (`CloudPulse-Server`):**
   - AMI: **Ubuntu Server 24.04 LTS (HVM), SSD Volume Type** (`x86_64`)
   - Instance Type: **`t3.micro`** (Free-tier eligible in `ap-south-1`, 2 vCPU, 1 GiB RAM)
   - Subnet: Default public subnet with Auto-assign public IP enabled
   - Storage: **16 GiB `gp3`**, **Encrypted = Yes**
   - Advanced Details:
     - IAM instance profile: **`CloudPulse-EC2-Role`**
     - Termination protection: **Enabled**
     - Metadata version: **IMDSv2 required**

---

## 4. Application Deployment

1. Build the React frontend locally (`npm run build` inside `frontend/`) so the `t3.micro` instance does not need Node.js or build-time memory.
2. Package `backend/app`, `backend/requirements.txt`, `frontend/dist`, and `deployment/` into an archive and upload to the EC2 host via `scp`.
3. Create `/etc/cloudpulse/cloudpulse.env` on the server (`chmod 600`) based on [.env.example](../.env.example):
   - Set `APP_ENV=production`, `DEBUG=false`
   - Set a strong random `SECRET_KEY` and `ADMIN_PASSWORD`
   - Set `DATABASE_URL=sqlite:////var/lib/cloudpulse/cloudpulse.db`
   - Set `AWS_REGION=ap-south-1` and **leave `AWS_PROFILE` unset/commented** so Boto3 automatically uses the EC2 IAM Instance Role.
4. Run [deployment/scripts/setup_ec2.sh](../deployment/scripts/setup_ec2.sh):
   - Configures a 1 GB `/swapfile` for `t3.micro` headroom
   - Installs `python3-venv`, `nginx`, `sqlite3`
   - Creates `/opt/cloudpulse`, `/var/lib/cloudpulse`, `/var/www/cloudpulse`, `/var/log/cloudpulse`
   - Configures Nginx ([cloudpulse.conf](../deployment/nginx/cloudpulse.conf)) and `systemd` ([cloudpulse.service](../deployment/systemd/cloudpulse.service))
   - Schedules daily SQLite backups via [backup_sqlite.sh](../deployment/scripts/backup_sqlite.sh)

---

## 5. Verification Checklist

- `sudo systemctl status cloudpulse` -> `active (running)`
- `sudo systemctl status nginx` -> `active (running)`
- `ss -tulpn` -> confirms `127.0.0.1:8000` (not `0.0.0.0:8000`) and `0.0.0.0:80`
- External test to `http://<EC2-PUBLIC-IP>:8000/api/health` -> times out (blocked by Security Group)
- `http://<EC2-PUBLIC-IP>/api/health` -> `200 OK`
- `GET /api/account/status` -> `connected: true`, `caller_arn_type: IAM Assumed Role / EC2 Instance Profile`
- Browser UI loads all 12 pages cleanly with real AWS discovery, CloudWatch charts, Cost Explorer data, and AWS Budgets status.

---

## 6. Future HTTPS Upgrade (When a Domain Is Available)

1. Point a DNS `A` record to the EC2 instance's public IP (or Elastic IP).
2. Install Certbot (`sudo apt-get install -y certbot python3-certbot-nginx`).
3. Run `sudo certbot --nginx -d yourdomain.example.com` to configure free Let's Encrypt TLS on port `443` with HTTP-to-HTTPS redirect.
