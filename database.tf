variable "db_name" {
    default = "appdb"
    type = string
}

variable "db_pass" {
    sensitive = true
    type = string
}

variable "db_username" {
    default = "mysqldb"
    type = string
}

# ------------------------ Database section -------------------------------

resource "aws_db_subnet_group" "db_subnet_group" {
    name = "db-subnet-group"
    subnet_ids = [ aws_subnet.private_subnet_1.id, aws_subnet.private_subnet_2.id ]

    tags = {
        Name = "db-subnet-group"
    }
}


resource "aws_db_instance" "app_mysql_db" {
    allocated_storage = 20
    vpc_security_group_ids = [ aws_security_group.rds_sg.id ]
    db_subnet_group_name = aws_db_subnet_group.db_subnet_group.id
    instance_class = "db.t3.micro"
    engine = "mysql"
    engine_version = "8.0"
    db_name = var.db_name
    username = var.db_username
    password = var.db_pass
    storage_encrypted = true
    publicly_accessible = false
    skip_final_snapshot = true

    tags = {
        Name = "app-mysql-db"
    }
}


# ------------------------ Secrets Manager -------------------------------

data "aws_caller_identity" "current" {}

data "aws_kms_key" "secretsmanager" {
    key_id = "alias/aws/secretsmanager"
}

resource "aws_secretsmanager_secret" "db_secret" {
    name                    = "app/db/credentials"
    description             = "MySQL credentials for RDS"
    recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "db_secret_version" {
    secret_id = aws_secretsmanager_secret.db_secret.id
    secret_string = jsonencode({
        username = var.db_username
        password = var.db_pass
    })
}


# -------------------------- SSM Parameter ---------------------------

data "aws_kms_key" "ssm" {
    key_id = "alias/aws/ssm"
}

resource "aws_ssm_parameter" "db_host" {
    name = "/app/db/host"
    type = "String"
    value = aws_db_instance.app_mysql_db.address
}

resource "aws_ssm_parameter" "db_port" {
    name = "/app/db/port"
    type = "String"
    value = "3306"
}

resource "aws_ssm_parameter" "db_name" {
    name = "/app/db/name"
    type = "String"
    value = var.db_name
}

resource "aws_ssm_parameter" "db_secret_arn" {
    name = "/app/db/secret_arn"
    type = "String"
    value = aws_secretsmanager_secret.db_secret.arn
}

resource "aws_iam_policy" "ssm_read" {
    name = "ssm-read-policy"
    description = "this policy help to read ssm parameters"

    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect = "Allow"
                Action = [
                    "ssm:GetParameter",
                    "ssm:GetParameters"
                ],
                Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/app/db/*"
            },
            {
                Effect = "Allow",
                Action = ["kms:Decrypt"],
                Resource = [
                    data.aws_kms_key.ssm.arn
                ]
            }
        ]
    })
}

resource "aws_iam_role_policy_attachment" "ssm_read_policy_attach" {
    role = aws_iam_role.instance_role.name
    policy_arn = aws_iam_policy.ssm_read.arn
}

resource "aws_iam_role_policy" "ecs_secretsmanager_read" {
    name = "ecs-secretsmanager-read-policy"
    role = aws_iam_role.instance_role.id

    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect   = "Allow"
                Action   = ["secretsmanager:GetSecretValue"]
                Resource = [aws_secretsmanager_secret.db_secret.arn]
            },
            {
                Effect   = "Allow"
                Action   = ["kms:Decrypt"]
                Resource = [data.aws_kms_key.secretsmanager.arn]
            }
        ]
    })
}


# --------------------- S3 section ----------------------

resource "aws_iam_role_policy" "ecs_s3_uploads_policy" {
    name = "ecs-s3-uploads-policy"
    role = aws_iam_role.instance_role.id

    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect = "Allow"
                Action = [
                    "s3:PutObject",
                    "s3:GetObject",
                    "s3:DeleteObject"
                ]
                Resource = "${aws_s3_bucket.upload_bucket.arn}/*"
            }
        ]
    })
}

resource "aws_s3_bucket_policy" "frontend_public_read" {
    bucket = aws_s3_bucket.frontend_bucket.id
    depends_on = [ aws_s3_bucket_public_access_block.frontend_bucket]

    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [{
        Sid       = "PublicReadGetObject"
        Effect    = "Allow"
        Principal = "*"
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.frontend_bucket.arn}/*"
        }]
    })
}

# to store frontend files
resource "aws_s3_bucket" "frontend_bucket" {
    bucket = "app-frontend-aravind9867-${var.region}"
    force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "frontend_bucket" {
    bucket = aws_s3_bucket.frontend_bucket.id
    block_public_acls = false
    block_public_policy = false
    ignore_public_acls = false
    restrict_public_buckets = false
}

resource "aws_s3_bucket_website_configuration" "frontend" {
    bucket = aws_s3_bucket.frontend_bucket.id

    index_document {
        suffix = "index.html"
    }

    error_document {
        key = "index.html"
    }
}

# to store user file
resource "aws_s3_bucket" "upload_bucket" {
    bucket = "app-upload-aravind9867-${var.region}"
    force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "upload_bucket" {
    bucket = aws_s3_bucket.upload_bucket.id
    block_public_acls = true
    block_public_policy = true
    ignore_public_acls = true
    restrict_public_buckets = true
}


resource "aws_s3_bucket_cors_configuration" "upload_bucket" {
    bucket = aws_s3_bucket.upload_bucket.id

    cors_rule {
        allowed_headers = ["*"]
        allowed_methods = ["PUT", "GET", "HEAD"]
        allowed_origins = ["*"]
        expose_headers = ["ETag"]
        max_age_seconds = 3000
    }
}


output "frontend_website_url" {
  value = "http://${aws_s3_bucket_website_configuration.frontend.website_endpoint}"
}

output "frontend_bucket_name" {
    value = aws_s3_bucket.frontend_bucket.bucket
}

output "upload_bucket_name" {
    value = aws_s3_bucket.upload_bucket.bucket
}

output "db_address" {
    value = aws_db_instance.app_mysql_db.address
}