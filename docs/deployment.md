# CloudPulse V2 Deployment & Migration Guide (`ap-south-1`)

## 1. Pre-Migration Backup
Before deploying V2 over V1:
1. Run `/opt/cloudpulse/deployment/scripts/backup_sqlite.sh` on the EC2 host and copy `/var/lib/cloudpulse/cloudpulse.db` to an external backup location.
2. Commit or tag the V1 baseline on `main` and develop V2 on `v2-multi-tenant`.

## 2. AWS V2 Prerequisites (`ap-south-1`)
1. **Amazon Cognito User Pool (`CloudPulse-Users-Pool`):**
   - Tier: **Lite** (free up to 10,000 MAUs)
   - Sign-in: Email only; Email delivery via Cognito default email
   - MFA: Optional **Authenticator apps (TOTP)** (no SMS MFA)
   - App Client (`CloudPulse-Web-Backend`): Client secret generated (kept strictly in `/etc/cloudpulse/cloudpulse.env` on EC2, never in frontend), flows `ALLOW_USER_PASSWORD_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`, `ALLOW_USER_SRP_AUTH`.
2. **Platform EC2 Role (`CloudPulse-EC2-Role`):**
   - Policy updated to [deployment/iam/CloudPulse-ReadOnly-Policy.json](../deployment/iam/CloudPulse-ReadOnly-Policy.json) (`sts:AssumeRole`, `sts:GetCallerIdentity`, `pricing:GetProducts`).

## 3. Production Environment Variables (`/etc/cloudpulse/cloudpulse.env`)
Preserve existing `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and `DATABASE_URL=sqlite:////var/lib/cloudpulse/cloudpulse.db`, and add:
- `CLOUDPULSE_PLATFORM_ROLE_ARN`
- `COGNITO_REGION=ap-south-1`
- `COGNITO_USER_POOL_ID`
- `COGNITO_APP_CLIENT_ID`
- `COGNITO_APP_CLIENT_SECRET`
- `COOKIE_SECURE=false` (set `true` once HTTPS/TLS is enabled on a domain)

## 4. Non-Destructive Database Migration
On startup, `migrate_v1_to_v2` safely alters the existing `users` table to add `cognito_sub`, `email`, `account_status`, and `last_login_at` while preserving the existing `admin` user row, removes un-tenanted V1 global caches, and creates `aws_connections`, `resource_cache`, `cost_cache`, `recommendations`, `budgets_alerts`, and updated `api_response_cache` / `audit_logs`.
