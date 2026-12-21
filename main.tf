terraform {
    required_providers {
        aws = {
            source = "hashicorp/aws"
            version = "~>6.0"
        }
    }
}

variable "region" {
    default = "ap-south-1"
}

provider "aws" {
    region = var.region
}

resource "aws_vpc" "main_vpc" {
    cidr_block = "10.0.0.0/16"
    tags = {
        Name = "main_vpc"
    }
}

resource "aws_subnet" "private_subnet_1" {
    vpc_id = aws_vpc.main_vpc.id
    cidr_block = "10.0.1.0/24"
    availability_zone = "${var.region}a"
    tags = {
        Name = "private_subnet_1"
    }
}

resource "aws_subnet" "private_subnet_2" {
    vpc_id = aws_vpc.main_vpc.id
    availability_zone = "${var.region}b"
    cidr_block = "10.0.2.0/24"
    tags = {
        Name = "private_subnet_2"
    }
}

resource "aws_subnet" "public_subnet" {
    vpc_id = aws_vpc.main_vpc.id
    map_public_ip_on_launch = true
    availability_zone = "${var.region}a"
    cidr_block = "10.0.3.0/24"

    tags = {
        Name = "public_subnet"
    }
}


resource "aws_internet_gateway" "igw" {
    vpc_id = aws_vpc.main_vpc.id
    tags = {
        Name = "internet_gateway"
    }
}

resource "aws_route_table" "public_rt" {
    vpc_id = aws_vpc.main_vpc.id
    
    route {
        gateway_id = aws_internet_gateway.igw.id
        cidr_block = "0.0.0.0/0"
    }
}

resource "aws_route_table" "private_rt" {
    vpc_id = aws_vpc.main_vpc.id

    route {
        nat_gateway_id = aws_nat_gateway.nat_gateway.id
        cidr_block = "0.0.0.0/0"
    }
}

resource "aws_route_table_association" "private_rt_association" {
    for_each = {
        "subnet_id_1" = aws_subnet.private_subnet_1.id,
        "subnet_id_2" = aws_subnet.private_subnet_2.id 
    }
    subnet_id = each.value
    route_table_id = aws_route_table.private_rt.id
}

resource "aws_route_table_association" "public_rt_association" {
    subnet_id = aws_subnet.public_subnet.id
    route_table_id = aws_route_table.public_rt.id
}

resource "aws_eip" "nat_gateway_eip" {
    domain = "vpc"

    tags = {
        Name = "nat_gateway_eip"
    }
}

resource "aws_nat_gateway" "nat_gateway" {
    subnet_id = aws_subnet.public_subnet.id
    allocation_id = aws_eip.nat_gateway_eip.id
    tags = {
        Name = "nat_gateway"
    }

    depends_on = [ aws_internet_gateway.igw ]
}

resource "aws_security_group" "ecs_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "ecs_sg"
}

resource "aws_security_group" "alb_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "alb_sg"
}

resource "aws_security_group" "rds_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "rds_sg"
}

resource "aws_security_group" "rds_proxy_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "rds_proxy_sg"
}

resource "aws_security_group" "ssm_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "ssm_sg"
}

resource "aws_security_group" "vpc_link_sg" {
    vpc_id = aws_vpc.main_vpc.id
    name = "vpc_link_sg"
}

# ------------------------ API and alb secrity group ------------------------------

# api --> vpc_link --> alb
resource "aws_vpc_security_group_egress_rule" "vpc_link_to_alb" {
    from_port = 80
    to_port = 80
    ip_protocol = "tcp"
    security_group_id = aws_security_group.vpc_link_sg.id
    referenced_security_group_id = aws_security_group.alb_sg.id
}

resource "aws_vpc_security_group_ingress_rule" "from_vpc_link_to_alb" {
    from_port = 80
    to_port = 80
    ip_protocol = "tcp"
    security_group_id = aws_security_group.alb_sg.id
    referenced_security_group_id = aws_security_group.vpc_link_sg.id
}

# alb --> outbond --> ecs
resource "aws_vpc_security_group_egress_rule" "alb_to_ecs" {
    from_port = 80
    to_port = 80
    ip_protocol = "tcp"
    security_group_id = aws_security_group.alb_sg.id
    referenced_security_group_id = aws_security_group.ecs_sg.id
}


# ----------------------- application security group -----------------------


# ecs <-- inbond <-- alb
resource "aws_vpc_security_group_ingress_rule" "from_alb_to_ecs" {
    from_port = 80
    to_port = 80
    ip_protocol = "tcp"
    security_group_id = aws_security_group.ecs_sg.id
    referenced_security_group_id = aws_security_group.alb_sg.id
}



# ecs --> outbond --> rds_proxy
resource "aws_vpc_security_group_egress_rule" "ecs_to_rds_proxy" {
    from_port = 3306
    to_port = 3306
    ip_protocol = "tcp"
    security_group_id = aws_security_group.ecs_sg.id
    referenced_security_group_id = aws_security_group.rds_proxy_sg.id
}

resource "aws_vpc_security_group_egress_rule" "ecs_to_internet_https" {
    security_group_id = aws_security_group.ecs_sg.id
    cidr_ipv4 = "0.0.0.0/0"
    from_port = 443
    to_port = 443
    ip_protocol = "tcp"
}

# ecs --> outbond --> ssm_parameter
resource "aws_vpc_security_group_egress_rule" "ecs_to_ssm" {
  description = "to access the ssm parameter from ecs"
  from_port = 443
  to_port = 443
  ip_protocol = "tcp"
  security_group_id = aws_security_group.ecs_sg.id
  referenced_security_group_id = aws_security_group.ssm_sg.id
}

# ssm <-- inbond <-- ecs
resource "aws_vpc_security_group_ingress_rule" "from_ecs_to_ssm" {
    description = "allow ecs to access ssm parameters"
    from_port = 443
    to_port = 443
    ip_protocol = "tcp"
    security_group_id = aws_security_group.ssm_sg.id
    referenced_security_group_id = aws_security_group.ecs_sg.id
}


# ------------------ database security group ---------------------------------

# rds_proxy <-- inbond <-- ecs
resource "aws_vpc_security_group_ingress_rule" "from_ecs_to_rds_proxy" {
    from_port = 3306
    to_port = 3306
    ip_protocol = "tcp"
    security_group_id = aws_security_group.rds_proxy_sg.id
    referenced_security_group_id = aws_security_group.ecs_sg.id
}

# rds_proxy --> outbond --> rds
resource "aws_vpc_security_group_egress_rule" "rds_proxy_to_rds" {
    from_port = 3306
    to_port = 3306
    ip_protocol = "tcp"
    security_group_id = aws_security_group.rds_proxy_sg.id
    referenced_security_group_id = aws_security_group.rds_sg.id
}


# rds <-- inbond <-- rds_proxy
resource "aws_vpc_security_group_ingress_rule" "from_rds_proxy_to_rds" {
    from_port = 3306
    to_port = 3306
    ip_protocol = "tcp"
    security_group_id = aws_security_group.rds_sg.id
    referenced_security_group_id = aws_security_group.rds_proxy_sg.id
}

