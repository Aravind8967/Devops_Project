# Personal Document Vault / Receipt Tracker

Full-stack document vault built to run on AWS (`ap-south-1`) behind Amazon CloudFront (`/*` -> S3 static frontend, `/api/*` -> Internal ALB -> FastAPI on ECS EC2) with RDS MySQL (via RDS Proxy + TLS), SSM Parameter Store, Secrets Manager, and private S3 presigned uploads/downloads.

## Project Structure

```text
.
├── src/
│   ├── backend/          # FastAPI app (Python 3.14, port 80)
│   │   ├── database.py   # SSM + Secrets Manager config, PyMySQL TLS, CRUD queries
│   │   ├── main.py       # FastAPI routes, JWT auth, S3 presigned URLs, lifespan DDL
│   │   ├── requirements.txt
│   │   └── Dockerfile
│   └── frontend/         # Vite + React SPA (builds to src/frontend/dist)
│       ├── index.html
│       ├── package.json
│       ├── vite.config.js
│       └── src/
│           ├── api.js
│           ├── App.jsx
│           ├── index.css
│           └── main.jsx
├── db.sql                # Reference SQL schema & future migration log
├── test.txt              # Terraform infrastructure gap checklist for this app
├── main.tf               # (Existing Terraform - untouched)
├── application.tf        # (Existing Terraform - untouched)
├── database.tf           # (Existing Terraform - untouched)
└── Jenkinsfile           # (Existing CI/CD - untouched)
```

## Required Backend Configuration

### AWS SSM Parameter Store (`ap-south-1`)
- `/app/db/host` — RDS Proxy endpoint (or RDS endpoint)
- `/app/db/port` — MySQL port (`3306`)
- `/app/db/name` — Database name (e.g. `appdb`)
- `/app/db/secret_arn` — ARN of the Secrets Manager secret containing `{"username": "...", "password": "..."}`

### Environment Variables
| Variable | Required | Default | Description |
|---|---|---|---|
| `S3_UPLOADS_BUCKET` | Yes (for uploads/downloads) | `""` | Private S3 bucket for user documents |
| `JWT_SECRET` | Yes (in prod) | dev fallback | Secret key used to sign HS256 JWTs |
| `JWT_EXPIRE_HOURS` | No | `24` | Token lifetime in hours |
| `CORS_ORIGINS` | No | `*` | Comma-separated allowed origins |
| `AWS_REGION` | No | `ap-south-1` | AWS region for SSM, Secrets Manager, and S3 |
| `DB_SSL_CA` | No | unset | Path to AWS RDS `global-bundle.pem` for strict TLS cert verification |

## Local Run Commands

### 1. Backend
```bash
cd src/backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate
pip install -r requirements.txt

# Set environment variables (PowerShell example)
$env:AWS_REGION="ap-south-1"
$env:S3_UPLOADS_BUCKET="<your-uploads-bucket>"
$env:JWT_SECRET="change-me-to-a-long-random-secret"
$env:CORS_ORIGINS="http://localhost:5173"

fastapi dev main.py --port 8000
```

Docker build/run (matches `Jenkinsfile`):
```bash
cd src/backend
docker build -t document-vault-backend .
docker run -p 8000:80 \
  -e AWS_REGION=ap-south-1 \
  -e S3_UPLOADS_BUCKET=<your-uploads-bucket> \
  -e JWT_SECRET=<secret> \
  document-vault-backend
```

### 2. Frontend
```bash
cd src/frontend
npm install
npm run dev
```
The Vite dev server proxies `/api` and `/health` to `http://localhost:8000`.

## Build & Sync Frontend to S3

```bash
cd src/frontend
npm run build && aws s3 sync dist/ s3://<frontend-bucket> --delete
```

Optionally invalidate CloudFront after uploading:
```bash
aws cloudfront create-invalidation --distribution-id <distribution-id> --paths "/*"
```

## Database Schema

The backend automatically executes `CREATE TABLE IF NOT EXISTS` for `users` and `items` on startup via its FastAPI `lifespan` handler. Full SQL definitions and future `ALTER TABLE` notes live in [db.sql](db.sql).

## Temporary Debug DB Query Feature

Before the final showcase, remove or comment out the blocks marked with:
- Backend: `# --- START TEMP DEBUG QUERY ---` / `# --- END TEMP DEBUG QUERY ---` in `src/backend/database.py` and `src/backend/main.py`
- Frontend: `// --- START TEMP DEBUG QUERY ---` / `// --- END TEMP DEBUG QUERY ---` in `src/frontend/src/api.js` and `src/frontend/src/App.jsx` (`{/* ... */}` in JSX)
