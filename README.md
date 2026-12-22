# Personal Document Vault (AWS DevOps Project)

This is a simple full-stack document vault built to showcase my AWS and DevOps skills using Terraform, Docker, Jenkins, and AWS managed services. Users can register, log in, upload receipts/documents directly to a private S3 bucket using presigned URLs, and view or download only their own files. The frontend and backend are intentionally kept lightweight so the main focus stays on cloud networking, security, and automated deployments. Everything runs inside `ap-south-1` with private subnets for the app and database layers, avoiding CloudFront and RDS Proxy to stay practical and Free Tier friendly.

![High-Level Design](./hld.png)

## AWS & DevOps Resources Used

- **Networking (`main.tf`):** VPC (`10.0.0.0/16`), 1 public subnet, 2 private subnets, Internet Gateway, NAT Gateway, route tables, and security groups (`vpc_link_sg`, `alb_sg`, `ecs_sg`, `rds_sg`).
- **Frontend:** Amazon S3 static website hosting (`app-frontend-aravind9867-ap-south-1`) serving a simple dark-mode React (Vite) app.
- **API & Compute (`application.tf`):** API Gateway (HTTP API with CORS) → VPC Link → Internal ALB → ECS on EC2 (`t3.micro`, ASG 2–4 instances) running FastAPI in Docker (`python:3.14-slim` + `uvicorn`).
- **Database & Secrets (`database.tf`):** RDS MySQL 8.0 (`db.t3.micro`, private, TLS enabled), SSM Parameter Store (`/app/db/host`, `/app/db/port`, `/app/db/name`, `/app/db/secret_arn`), and AWS Secrets Manager (`app/db/credentials`).
- **File Storage:** Private S3 bucket (`app-upload-aravind9867-ap-south-1`) with CORS for browser presigned `PUT` and `GET` requests.
- **CI/CD:** Git + Jenkins (`Jenkinsfile`) building the Docker image from `src/backend/Dockerfile`, pushing to Amazon ECR (`app-repo`), updating the ECS task definition, and deploying to `app-service`.
- **Monitoring:** Amazon CloudWatch provides built-in metrics for ECS, EC2, ALB, API Gateway, and RDS (recommended alarms: unhealthy ALB hosts, API 5xx errors, RDS CPU/storage). *(Note: ECS container `awslogs` logging isn't wired in `application.tf` yet — add an `aws_cloudwatch_log_group` and `logConfiguration` block when you want centralized container logs.)*

## How the Application Works

1. The browser loads the React frontend from the S3 static website URL (`http://...s3-website.ap-south-1.amazonaws.com`).
2. Auth and API calls go to API Gateway (`/api/*`), through the VPC Link and Internal ALB, to the FastAPI containers on ECS.
3. On startup, FastAPI reads DB settings from SSM + Secrets Manager, connects to RDS MySQL over TLS, and creates the `users` and `items` tables if they don't exist.
4. When a user uploads a file, FastAPI saves metadata in MySQL and returns a 5-minute presigned S3 `PUT` URL; the browser uploads the file straight to the private S3 bucket.
5. When a user clicks **View / Download**, FastAPI checks that the item belongs to them and returns a 5-minute presigned S3 `GET` URL.

## How to Launch with Terraform

### 1. Provision AWS Infrastructure
In Windows PowerShell from the project root:

```powershell
terraform init
$env:TF_VAR_db_pass    = "<your-rds-password>"
$env:TF_VAR_jwt_secret = (node -e "console.log(require('crypto').randomBytes(32).toString('hex'))")
terraform validate
terraform plan
terraform apply
```

### 2. Deploy the Backend (Jenkins)
Push your changes in `src/backend/` to Git and trigger the Jenkins job (`Jenkinsfile`). It builds and pushes the image to ECR, copies the latest `app-services` task definition (keeping the env vars set by Terraform), updates the image tag, and deploys to ECS.

Check health:
```powershell
curl.exe "$(terraform output -raw gateway_endpoint)/health"
```
Expected response: `{"status":"ok"}`.

### 3. Build & Upload the Frontend to S3
```powershell
$apiUrl = terraform output -raw gateway_endpoint
"VITE_API_BASE_URL=$apiUrl" | Set-Content src/frontend/.env
Set-Location src/frontend
npm.cmd install
npm.cmd run build
aws s3 sync dist/ s3://app-frontend-aravind9867-ap-south-1 --delete --region ap-south-1
```

Get the live frontend URL:
```powershell
Set-Location D:\Projects\Terraform\Projects\devops_project
terraform output -raw frontend_website_url
```

*(Note: S3 static website hosting only supports `http://`, not `https://`. Before final showcase, remove/comment out the blocks marked `TEMP DEBUG QUERY` in `src/backend/` and `src/frontend/`.)*
