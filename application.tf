# ----------------- API section --------------------------

resource "aws_apigatewayv2_api" "main_gateway" {
  name          = "main_gateway"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = ["*"] # allows your S3 frontend domain to call the API
    allow_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_headers = ["Content-Type", "Authorization"]
  }
}

resource "aws_apigatewayv2_vpc_link" "vpc_link" {
  name               = "vpc_link"
  security_group_ids = [aws_security_group.vpc_link_sg.id]
  subnet_ids         = [aws_subnet.private_subnet_1.id, aws_subnet.private_subnet_2.id]
}

resource "aws_apigatewayv2_integration" "gateway_integration" {
  api_id             = aws_apigatewayv2_api.main_gateway.id
  integration_type   = "HTTP_PROXY"
  connection_type    = "VPC_LINK"
  connection_id      = aws_apigatewayv2_vpc_link.vpc_link.id
  integration_method = "ANY"
  integration_uri    = aws_lb_listener.app_lb_listener.arn
}

resource "aws_apigatewayv2_route" "gateway_main_route" {
  api_id    = aws_apigatewayv2_api.main_gateway.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.gateway_integration.id}"
}

resource "aws_apigatewayv2_stage" "gateway_main_stage" {
  name        = "$default"
  api_id      = aws_apigatewayv2_api.main_gateway.id
  auto_deploy = true
}

# ---------------------- Load balancer section -------------------------

resource "aws_lb" "app_lb" {
    name = "app-lb"
    internal = true
    load_balancer_type = "application"
    security_groups = [ aws_security_group.alb_sg.id ]
    subnets = [ aws_subnet.private_subnet_1.id, aws_subnet.private_subnet_2.id ]

    tags = {
        Name = "app-lb"

    }
}

resource "aws_lb_target_group" "app_lb_target_group" {
    name = "app-lb-target-group"
    vpc_id = aws_vpc.main_vpc.id
    target_type = "instance"
    protocol = "HTTP"
    port = 80
    deregistration_delay = 30 # default is 300 seconds
    health_check {
        path = "/health"
        port = 80
        protocol = "HTTP"
        matcher = "200"
    }
}

resource "aws_lb_listener" "app_lb_listener" {
    load_balancer_arn = aws_lb.app_lb.arn
    port = 80
    protocol = "HTTP"

    default_action {
        target_group_arn = aws_lb_target_group.app_lb_target_group.arn
        type = "forward"
    }
}


# ------------------------ application section --------------------------------

data "aws_ssm_parameter" "ecs_image" {
    name = "/aws/service/ecs/optimized-ami/amazon-linux-2023/recommended/image_id"
}

resource "aws_iam_role" "instance_role" {
    name = "instance-role"
    assume_role_policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Action = "sts:AssumeRole"
                Effect = "Allow"
                Principal = {
                    Service = "ec2.amazonaws.com"
                }
            }
        ]
    })
}

resource "aws_iam_instance_profile" "ecs_instance_profile" {
    name = "ecs-instance-profile"
    role = aws_iam_role.instance_role.name
}

resource "aws_ecr_repository" "app_repo" {
    name = "app-repo"
    force_delete = true
    image_tag_mutability = "IMMUTABLE"
}

resource "aws_iam_role_policy_attachment" "ecs_policy_attach" {
    role = aws_iam_role.instance_role.name
    policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEC2ContainerServiceforEC2Role"
}


resource "aws_ecs_cluster" "app_ecs_cluster" {
    name = "app-ecs-cluster"
}

resource "aws_autoscaling_group" "app_ecs_scaling_grp" {
    vpc_zone_identifier = [ aws_subnet.private_subnet_1.id, aws_subnet.private_subnet_2.id ]
    desired_capacity = 2
    min_size = 2
    max_size = 4

    launch_template {
        id = aws_launch_template.ecs_template.id
        version = "$Latest"
    }
}

resource "aws_launch_template" "ecs_template" {
    name = "ecs-template"
    image_id = data.aws_ssm_parameter.ecs_image.value
    instance_type = "t3.micro"
    
    iam_instance_profile {
        name = aws_iam_instance_profile.ecs_instance_profile.name
    }

    vpc_security_group_ids = [aws_security_group.ecs_sg.id]

    user_data = base64encode(<<-EOF
            #!/bin/bash
            echo "ECS_CLUSTER=${aws_ecs_cluster.app_ecs_cluster.name}" >> /etc/ecs/ecs.config
        EOF
    )

}

variable "jwt_secret" {
    description = "Secret key used by FastAPI to sign JWT tokens"
    sensitive   = true
    type        = string
}

resource "aws_ecs_task_definition" "app_service" {
    family = "app-services"
    requires_compatibilities = ["EC2"]
    network_mode = "bridge"
    container_definitions = jsonencode([
        {
            name = "api-cluster"
            image = "${aws_ecr_repository.app_repo.repository_url}:bootstrap" # first deploy only; Jenkins sets later tags
            # image = "nginx:latest"
            cpu = 256
            memory = 512

            portMappings = [
                {
                    containerPort = 80
                    hostPort = 80
                    protocol = "tcp"
                }
            ]

            environment = [
                {
                    name  = "AWS_REGION"
                    value = var.region
                },
                {
                    name  = "S3_UPLOADS_BUCKET"
                    value = aws_s3_bucket.upload_bucket.bucket
                },
                {
                    name  = "JWT_SECRET"
                    value = var.jwt_secret
                },
                {
                    name  = "CORS_ORIGINS"
                    value = "*"
                }
            ]
        }
    ])
}

resource "aws_ecs_service" "app_service" {
    name            = "app-service"
    cluster         = aws_ecs_cluster.app_ecs_cluster.id
    task_definition = aws_ecs_task_definition.app_service.arn
    desired_count   = 2
    launch_type     = "EC2"

    load_balancer {
        target_group_arn = aws_lb_target_group.app_lb_target_group.arn
        container_name   = "api-cluster"
        container_port   = 80
    }

    deployment_circuit_breaker {
      enable = true
      rollback = true
    }

    lifecycle {
      ignore_changes = [ task_definition ]
    }

    deployment_minimum_healthy_percent = 50 # keep 1 task running during a deploy
    deployment_maximum_percent         = 100
    availability_zone_rebalancing      = "DISABLED"

    depends_on = [ aws_lb_listener.app_lb_listener ]
}

# --------------------------- Output section ----------------------------

output "gateway_endpoint" {
    value = aws_apigatewayv2_api.main_gateway.api_endpoint
}

output "ecr_repo_url" {
    value = aws_ecr_repository.app_repo.repository_url
}