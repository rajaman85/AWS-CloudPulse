# CloudPulse — AWS Resource Intelligence & Cost Optimization Platform

CloudPulse is a full-stack AWS resource discovery, CloudWatch utilization monitoring, Cost Explorer billing analysis, explainable optimization recommendation, and cost simulation platform built for real AWS environments with strict least-privilege security and cost-control guardrails.

---

## Problem Statement

Students, developers, and small cloud teams frequently struggle to maintain visibility across AWS services, understand actual billing trends versus estimated costs, detect idle or underutilized resources, and stay within tight monthly budgets. Standard cloud consoles scatter inventory, utilization, billing, and budgeting across separate services, making proactive cost governance error-prone.

CloudPulse unifies these workflows into a single, read-only, explainable dashboard backed by live AWS APIs (`EC2`, `S3`, `EBS`, `RDS`, `Lambda`, `CloudWatch`, `Cost Explorer`, `AWS Budgets`, `AWS Price List`, and `STS`).

---

## Key Features

- **Unified Inventory Discovery:** Real-time discovery via Boto3 for EC2 instances, S3 buckets, EBS volumes & snapshots, RDS databases, and Lambda functions, with manual refresh and strict distinction between `empty` results and `unavailable`/`error` API states.
- **CloudWatch Historical Monitoring:** Interactive Recharts time-series across `1h`, `24h`, `7d`, and `30d` windows for EC2, RDS, Lambda, and S3—with explicit handling of metrics requiring CloudWatch Agent (OS RAM/filesystem) and S3 daily metric latency.
- **AWS Cost Explorer Integration:** Actual billed spending (`UnblendedCost`) with Monthly/Daily views, date range, service, and region filters, month-over-month comparison, and SQLite TTL caching (default 6 hours) to minimize Cost Explorer API charges (`$0.01/request`).
- **Explainable Optimization Engine:** Transparent rule-based recommendations evaluated over 7-day CloudWatch windows (idle/underutilized EC2, unattached EBS, `gp2` to `gp3` migration, underutilized RDS, high Lambda duration/error rate, S3 lifecycle opportunities). Every recommendation explains its reason, supporting metrics, observation window, confidence, risk, and manual AWS Console steps—never auto-executing changes.
- **What-If Cost Simulator:** Models EC2, EBS, RDS, S3, and Lambda configuration changes using the AWS Price List API (`pricing:GetProducts`) where available, falling back to clearly labeled reference approximations with explicit assumptions.
- **Budgets & Alerts Tracking:** Integrates with AWS Budgets (`CloudPulse-Monthly-5USD`) and Cost Explorer spend, displaying 50%, 80%, and 100% alert thresholds with clear reminders that AWS Budgets are alerting-only.
- **Security-First Design:** JWT dashboard authentication, PBKDF2-HMAC-SHA256 password hashing, least-privilege `CloudPulse-EC2-Role` IAM instance profile in production (no static keys), Nginx reverse proxy hiding FastAPI port `8000`, and SSH restricted to the administrator's IP.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React |
| **Backend** | Python 3.11/3.12, FastAPI, Uvicorn, Boto3, SQLAlchemy 2, Pydantic v2, PyJWT |
| **Database** | SQLite on persistent EBS (`/var/lib/cloudpulse/cloudpulse.db`), PostgreSQL-compatible via SQLAlchemy |
| **Infrastructure & Deployment** | AWS EC2 (`t3.micro`, Ubuntu 24.04 LTS, `ap-south-1`), Nginx, `systemd`, Encrypted `gp3` EBS, `CloudPulse-EC2-Role` |
| **AWS Services Integrated** | EC2, S3, EBS, RDS, Lambda, CloudWatch, Cost Explorer, AWS Budgets, AWS Pricing, IAM, STS |

---

## Architecture

See [docs/architecture.md](docs/architecture.md) for the Mermaid architecture diagram, data flow, and security boundaries.

```
[ Browser (HTTPS/HTTP :80) ]
            |
            v
[ Nginx Reverse Proxy (:80) ] ---> Static React+Vite Build (/var/www/cloudpulse)
            |
            |  /api/* -> 127.0.0.1:8000 (port 8000 closed in Security Group)
            v
[ FastAPI + Uvicorn (systemd) ] <---> SQLite (/var/lib/cloudpulse/cloudpulse.db)
            |
            |  IMDSv2 Temporary Credentials (CloudPulse-EC2-Role)
            v
[ AWS APIs: EC2, S3, RDS, Lambda, CloudWatch, Cost Explorer, Budgets, Pricing, STS ]
```

---

## Project Structure

```
CloudPulse/
├── backend/
│   ├── app/
│   │   ├── api/routes/         # FastAPI endpoints (auth, account, resources, metrics, costs, recommendations, simulator, budgets)
│   │   ├── core/               # Settings, structured logging, JWT & PBKDF2 security
│   │   ├── db/                 # SQLAlchemy engine & ORM models
│   │   ├── schemas/            # Pydantic request/response contracts
│   │   ├── services/           # Boto3 clients, discovery, CloudWatch, Cost Explorer, recommendations, simulator, budgets
│   │   └── main.py             # FastAPI app & lifespan initialization
│   ├── tests/                  # Pytest unit & integration tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/         # Sidebar layout, status banners, origin badges
│   │   ├── lib/                # Typed API client & JWT token handling
│   │   ├── pages/              # All 12 dashboard views + login screen
│   │   └── types/              # TypeScript interfaces
│   ├── package.json
│   └── vite.config.ts
├── deployment/
│   ├── iam/                    # Least-privilege IAM policy & EC2 trust policy
│   ├── nginx/                  # Nginx reverse proxy configuration
│   ├── systemd/                # systemd service definition
│   └── scripts/                # Ubuntu EC2 provisioning & SQLite backup scripts
├── docs/
│   ├── architecture.md         # System & security architecture
│   └── deployment.md           # Step-by-step AWS setup & deployment guide
├── .env.example                # Environment variable template (placeholders only)
├── .gitignore
└── README.md
```

---

## Local Development Setup

### Prerequisites
- Python 3.11+
- Node.js 20+ (LTS) and npm
- Optional for live local AWS calls: an AWS CLI profile or temporary STS credentials (never root credentials or hardcoded keys)

### 1. Backend Setup
```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY and ADMIN_PASSWORD (and optional AWS_PROFILE)

cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173/`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 3. Running Tests
```bash
# Backend unit & API tests
backend/.venv/bin/pytest -v backend/tests

# Frontend TypeScript check & production bundle
cd frontend && npm run build
```

---

## AWS Configuration & Deployment Summary

- **Region:** Asia Pacific (Mumbai) `ap-south-1`
- **Compute:** 1x Ubuntu 24.04 LTS EC2 instance (`t3.micro`, 16 GiB encrypted `gp3` root EBS volume, termination protection enabled, IMDSv2 required)
- **IAM Role:** `CloudPulse-EC2-Role` with customer-managed read-only policy `CloudPulse-ReadOnly-Policy`
- **Security Group:** `CloudPulse-SG` (TCP `22` restricted to owner IP `/32`, TCP `80` and `443` public, TCP `8000` **not** exposed)
- **AWS Budget:** `CloudPulse-Monthly-5USD` (`$5.00/month`, email alerts at 50%, 80%, and 100%)

Full deployment instructions are documented in [docs/deployment.md](docs/deployment.md).

---

## API Documentation

When running locally (or via SSH tunnel to `127.0.0.1:8000`), interactive OpenAPI docs are available at `/docs`. Key endpoints:

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check (unauthenticated) |
| `POST` | `/api/auth/login` | Issue JWT access token |
| `GET` | `/api/overview` | Aggregated resource counts, costs, CPU snapshot, recommendations |
| `GET` | `/api/resources/{ec2,s3,ebs,rds,lambda}` | Service-specific resource discovery |
| `POST` | `/api/resources/refresh` | Invalidate discovery cache & refresh all AWS services |
| `GET` | `/api/metrics/{type}/{id}?time_range=24h` | CloudWatch historical metrics (`1h`, `24h`, `7d`, `30d`) |
| `GET` | `/api/costs/analysis` | AWS Cost Explorer billed spend, trends, service & region breakdown |
| `GET` | `/api/recommendations` | Rule-based optimization recommendations from 7d metrics |
| `POST` | `/api/simulator/calculate` | What-if cost comparison (AWS Price API + labeled approximations) |
| `GET` | `/api/budgets` | AWS Budgets status & alert thresholds |
| `GET` / `PUT` | `/api/account/settings` | View/update active region & target budget |

---

## IAM Security Explanation

CloudPulse adheres to the principle of least privilege:
1. **No Static Keys:** Production uses `CloudPulse-EC2-Role` via IMDSv2 temporary credentials. No AWS keys exist in `.env`, source code, or frontend bundles.
2. **Strictly Read-Only Permissions:** `CloudPulse-ReadOnly-Policy` grants only `Describe*`, `List*`, `Get*`, `ce:GetCostAndUsage`, `budgets:ViewBudget`, `pricing:GetProducts`, and `sts:GetCallerIdentity`. It cannot stop, terminate, resize, or delete any AWS resource.
3. **Network Isolation:** Uvicorn listens strictly on `127.0.0.1:8000`. External traffic enters only via Nginx on port `80` (or `443` when TLS is configured).

---

## Cost Considerations

- **EC2 (`t3.micro` in `ap-south-1`):** Marked Free-tier eligible on the AWS Free Plan (`~$0.0112/hr` on-demand burned against available Free Plan credits if applicable).
- **EBS (16 GiB `gp3`):** `~$0.08/GB-month` (`~$1.28/mo`), within Free Tier / Free Plan credit coverage.
- **Public IPv4:** `$0.005/hr` (`~$3.60/mo` if outside 750h Free Tier).
- **Cost Explorer API:** `$0.01` per `GetCostAndUsage` API request—mitigated via 6-hour SQLite response caching.
- **CloudWatch & Budgets:** Standard `GetMetricStatistics` (up to 1M requests/mo) and the first 2 action-free AWS Budgets are `$0.00`.
- **Important:** AWS Budgets send alert notifications only; they do **not** automatically stop EC2 instances or cap spending.

---

## Screenshots

*(Add screenshots of the deployed Overview, Cost Analysis, Utilization, Recommendations, Simulator, and Budgets views here for your final project report.)*

---

## Known Limitations & Future Improvements

### Known Limitations
- **OS Memory & Filesystem Utilization:** AWS EC2 hypervisor metrics do not expose RAM or root disk percentage used; CloudWatch Agent must be installed and approved separately to populate `CWAgent` metrics.
- **S3 Storage Metrics:** CloudWatch emits `BucketSizeBytes` and `NumberOfObjects` once daily; newly created buckets show storage as unavailable until AWS's daily report runs.
- **HTTP vs HTTPS:** Initial deployment serves over HTTP on port `80` using the EC2 public IPv4 address; HTTPS requires a custom domain name and TLS certificate (e.g., Let's Encrypt Certbot).
- **SQLite Concurrency:** Ideal for single-node student deployment (`uvicorn --workers 1`); multi-worker or multi-node scaling should migrate `DATABASE_URL` to PostgreSQL.

### Future Improvements
- Custom domain + automated Let's Encrypt HTTPS termination in Nginx
- Migration from SQLite to PostgreSQL (RDS or managed DB) using the existing SQLAlchemy layer
- Multi-account AWS Organizations / cross-account STS `AssumeRole` support
- Scheduled email/Slack digest reports for weekly recommendations and budget drift
- Optional opt-in CloudWatch Agent deployment guide for RAM and disk monitoring
