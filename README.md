# CloudPulse V2 — Multi-User & Multi-AWS-Account Resource Intelligence Platform

CloudPulse V2 transforms the single-admin V1 dashboard into a secure, multi-tenant SaaS FinOps platform. Each user registers independently with **Amazon Cognito**, signs in with HTTP-only session cookies (plus optional TOTP Authenticator MFA), and connects their own AWS account via **zero-key Cross-Account IAM Role Assumption (`sts:AssumeRole` + unique `ExternalId`)** using an inspectable **CloudFormation** template.

---

## Key V2 Capabilities

- **Amazon Cognito User Pool Authentication:** User registration, email verification, sign in, sign out, forgot/reset password, optional Authenticator App (TOTP) MFA, profile view, and self-service account deletion—validated in FastAPI via RS256 JWKS.
- **Preserved Platform Admin Role:** Existing local `admin` login and role are preserved across database migration, unlocking an **Admin Operations Dashboard** (registered/active users, connected AWS accounts, connection/STS failure counts, system health, audit logs, and application logs—without exposing customer AWS credentials or private customer account resources).
- **Zero-Key Cross-Account AWS Onboarding:** 8-step **Connect AWS Account** workflow generating a cryptographically unique `ExternalId` per connection, providing an inspectable CloudFormation template ([cloudpulse-customer-role.yaml](deployment/cloudformation/cloudpulse-customer-role.yaml)) + Quick-Create link, and verifying `sts:GetCallerIdentity` against the customer's claimed 12-digit AWS Account ID.
- **Strict Tenant Isolation:** All resources, CloudWatch metrics, Cost Explorer data, recommendations, budgets, and API caches are scoped by `(user_id, aws_connection_id)` with server-side ownership checks and IDOR protection. Disconnected or missing AWS connections never fall back to the platform EC2 role.
- **Isolated Demo Mode:** Interactive **DEMO DATA** sandbox allowing users without AWS accounts to explore Inventory, Utilization, Cost Analysis, Recommendations, Budgets, and What-If Simulation without touching any real AWS account.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React |
| **Backend** | Python 3.11/3.12, FastAPI, Uvicorn, Boto3, SQLAlchemy 2, Pydantic v2, PyJWT[crypto] |
| **Authentication** | Amazon Cognito User Pool (Lite tier, RS256 JWKS) + HTTP-only cookies + preserved local Admin HS256 |
| **Database** | SQLite on persistent EBS (`/var/lib/cloudpulse/cloudpulse.db`), PostgreSQL-compatible via SQLAlchemy |
| **Deployment** | AWS EC2 (`t3.micro`, Ubuntu 24.04 LTS, `ap-south-1`), Nginx reverse proxy, `systemd`, `CloudPulse-EC2-Role` |

---

## Project Structure

```
CloudPulse/
├── backend/
│   ├── app/
│   │   ├── api/routes/         # auth, connections, account, resources, metrics, costs, recommendations, simulator, budgets, admin
│   │   ├── core/               # config, structured logging, Cognito JWKS + Admin JWT security
│   │   ├── db/                 # SQLAlchemy multi-tenant models & V1->V2 migration
│   │   ├── schemas/            # Pydantic request/response contracts
│   │   └── services/           # cognito_service, aws_client (STS manager), connection_service, demo_service, admin_service, discovery, cloudwatch, cost_explorer, recommendations, simulator, budgets
│   ├── tests/                  # Security, tenant isolation, Cognito, STS, and migration tests
│   └── requirements.txt
├── frontend/src/
│   ├── components/             # Layout (with Demo Mode toggle), StatusPrimitives (DEMO DATA & Unavailable banners)
│   ├── lib/                    # Fetch client (credentials: include) & Demo Mode context
│   └── pages/                  # Login/Register/MFA, Overview, EC2, S3, EBS, RDS, Lambda, Costs, Utilization, Recommendations, Simulator, Budgets, Connect AWS Account, Profile & Connections, Admin Operations
├── deployment/
│   ├── cloudformation/         # Customer read-only IAM Role CloudFormation template
│   ├── iam/                    # Platform EC2 role policy (sts:AssumeRole + pricing:GetProducts)
│   ├── nginx/                  # Nginx reverse proxy (port 80 -> 127.0.0.1:8000)
│   ├── systemd/                # cloudpulse.service
│   └── scripts/                # setup_ec2.sh & backup_sqlite.sh
└── docs/
    ├── architecture.md
    └── deployment.md
```

---

## Local Development & Testing

1. Copy `.env.example` to `.env` and fill in placeholder/dev values (and Cognito pool/client settings when testing live Cognito flows).
2. Backend:
   ```bash
   cd backend
   python -m venv .venv
   # Activate venv and run:
   pip install -r requirements.txt
   pytest -v tests
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
3. Frontend:
   ```bash
   cd frontend
   npm install
   npm run build
   npm run dev
   ```
