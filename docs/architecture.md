# CloudPulse System & Security Architecture

## High-Level Architecture Diagram

```mermaid
flowchart LR
    User["User Browser (Laptop / Mobile)"] -->|HTTP :80| SG["Security Group: CloudPulse-SG\n(80, 443 Public | 22 Owner IP Only | 8000 Closed)"]
    SG --> Nginx["Nginx Reverse Proxy\n(Ubuntu 24.04 EC2 - t3.micro, ap-south-1)"]
    Nginx -->|Static Assets| Static["React + TypeScript + Vite Build\n(/var/www/cloudpulse)"]
    Nginx -->|/api/* -> 127.0.0.1:8000| FastAPI["FastAPI + Uvicorn (systemd)\ncloudpulse.service"]
    FastAPI <-->|SQLAlchemy ORM| SQLite[("SQLite DB + Daily Backups\n/var/lib/cloudpulse/cloudpulse.db")]
    FastAPI -->|IMDSv2 Temp Creds| Role["IAM Role: CloudPulse-EC2-Role\n(CloudPulse-ReadOnly-Policy)"]
    Role -->|Boto3 Read-Only| AWS["AWS APIs\nEC2 | S3 | RDS | Lambda | CloudWatch\nCost Explorer | Budgets | Pricing | STS"]
```

## Component Breakdown

### 1. Frontend Presentation Layer (`frontend/`)
- Built with **React 18, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide React**.
- Served as pre-built static assets from `/var/www/cloudpulse` by Nginx.
- Communicates exclusively with `/api/*` on the same origin using JWT Bearer authentication stored in browser `localStorage`.
- Every view distinguishes between **Actual Billed**, **AWS Live**, **AWS Cached**, **Estimated**, **Simulated**, **Empty**, and **Unavailable** states so missing permissions or delayed AWS data are never masked as zero.

### 2. Backend API & Orchestration Layer (`backend/`)
- **FastAPI + Uvicorn** bound strictly to `127.0.0.1:8000` and managed by `systemd`.
- **Authentication:** `POST /api/auth/login` validates PBKDF2-HMAC-SHA256 password hashes and issues HS256 JWT tokens.
- **Caching:** `ApiResponseCache` persists JSON payloads in SQLite with configurable TTLs (`21600s` for Cost Explorer to minimize `$0.01/request` fees; `300s` for resource discovery and CloudWatch metrics).
- **Recommendation Engine:** Evaluates 7-day CloudWatch metric windows and resource metadata using deterministic, explainable rules without ever modifying AWS resources.
- **Cost Simulator:** Queries AWS Price List API (`pricing:GetProducts` in `us-east-1`) when permitted and falls back to documented `ap-south-1` reference rates with explicit assumptions.

### 3. Data Persistence Layer
- **SQLite** stored on encrypted `gp3` persistent EBS (`/var/lib/cloudpulse/cloudpulse.db`), backed up daily at `02:00 UTC` via `/opt/cloudpulse/deployment/scripts/backup_sqlite.sh` using SQLite's online `.backup` command.
- **SQLAlchemy 2.0 ORM** abstracts schema definitions (`users`, `app_settings`, `discovered_resources`, `api_response_cache`, `cost_records`, `recommendations`, `audit_logs`) for zero-rewrite migration to PostgreSQL via `DATABASE_URL`.

### 4. Security Boundaries
- **IAM Least Privilege:** `CloudPulse-EC2-Role` attaches only `CloudPulse-ReadOnly-Policy` (no write/delete/admin permissions).
- **IMDSv2 Enforced:** Prevents SSRF-based credential theft on EC2.
- **Network Isolation:** FastAPI port `8000` is bound to loopback `127.0.0.1` and blocked at `CloudPulse-SG`. SSH port `22` is restricted to the owner's `/32` public IP.
- **Secret Hygiene:** Production secrets (`SECRET_KEY`, `ADMIN_PASSWORD`) live exclusively in `/etc/cloudpulse/cloudpulse.env` (`chmod 600`) and are excluded from version control via `.gitignore`.
