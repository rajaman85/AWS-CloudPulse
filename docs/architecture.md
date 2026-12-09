# CloudPulse V2 Multi-Tenant Architecture

```mermaid
flowchart LR
    User["User Browser"] -->|HTTP/HTTPS :80/:443| SG["CloudPulse-SG (Port 8000 Closed)"]
    SG --> Nginx["Nginx Reverse Proxy"]
    Nginx -->|Static SPA| SPA["React + TypeScript Build"]
    Nginx -->|/api/* + HTTP-Only Cookies| API["FastAPI + Uvicorn (127.0.0.1:8000)"]
    API -->|RS256 JWKS Verify| Cognito["Amazon Cognito User Pool (Lite)"]
    API <-->|user_id + aws_connection_id| DB[("SQLite Multi-Tenant DB")]
    API -->|STS AssumeRole + ExternalId| PlatformRole["CloudPulse-EC2-Role"]
    PlatformRole -->|Temp Creds per Tenant| CustomerRole["Customer Account: CloudPulseCustomerRole (Read-Only)"]
```

## Security & Isolation Guarantees

1. **Authentication:** Cognito access tokens (`RS256`) are validated against the pool's JWKS endpoint on every request; local Admin uses PBKDF2-HMAC-SHA256 + HS256 JWT. Session tokens are stored in `HttpOnly`, `SameSite=Lax` cookies.
2. **Backend-Derived Identity:** `user_id` is never accepted from frontend parameters; it is always resolved from the validated token in `api/deps.py`.
3. **Cross-Account IAM Trust:** Customers deploy `deployment/cloudformation/cloudpulse-customer-role.yaml`, which trusts only the CloudPulse EC2 IAM role ARN with a unique `sts:ExternalId` condition and strictly read-only permissions.
4. **No Platform Fallback:** If a user lacks an active `connected` AWS connection, customer endpoints return `AwsConnectionRequired` (`unavailable`) and never fall back to the EC2 host account.
5. **In-Memory Credential Isolation:** Assumed STS credentials are cached in memory keyed strictly by `(user_id, aws_connection_id)`, refreshed automatically before expiry, never logged, and purged immediately on disconnect.
