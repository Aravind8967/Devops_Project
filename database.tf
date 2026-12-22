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


# -------------------------- SSM Parameter ---------------------------

data "aws_kms_key" "ssm" {
    key_id = "alias/aws/ssm"
}

resource "aws_ssm_parameter" "db_host" {
    name = "/app/db/host"
    type = "String"
    value = aws_db_instance.app_mysql_db.address
}

resource "aws_ssm_parameter" "db_name" {
    name = "/app/db/name"
    type = "String"
    value = var.db_name
}

resource "aws_ssm_parameter" "db_pass" {
    name = "/app/db/password"
    type = "SecureString"
    value = var.db_pass
}

resource "aws_ssm_parameter" "db_username" {
    name = "/app/db/username"
    type = "String"
    value = var.db_username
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
                Resource = "*"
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

output "db_address" {
    value = aws_db_instance.app_mysql_db.address
}