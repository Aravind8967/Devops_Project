import json
import os
import ssl

import boto3
import pymysql

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")


class Database:
    PARAM_NAMES = [
        "/app/db/host",
        "/app/db/port",
        "/app/db/name",
        "/app/db/secret_arn",
    ]

    def __init__(self):
        self.db_config = None
        self.ssm = boto3.client("ssm", region_name=AWS_REGION)
        self.secrets = boto3.client("secretsmanager", region_name=AWS_REGION)

        # Enable TLS for RDS MySQL connections
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE

    def get_config(self):
        if self.db_config is None:
            resp = self.ssm.get_parameters(Names=self.PARAM_NAMES, WithDecryption=True)
            invalid = resp.get("InvalidParameters", [])
            if invalid:
                raise ValueError(f"Missing SSM parameters: {invalid}")

            params = {p["Name"]: p["Value"] for p in resp["Parameters"]}
            secret_resp = self.secrets.get_secret_value(SecretId=params["/app/db/secret_arn"])
            secret = json.loads(secret_resp["SecretString"])

            self.db_config = {
                "host": params["/app/db/host"],
                "port": int(params["/app/db/port"]),
                "database": params["/app/db/name"],
                "username": secret["username"],
                "password": secret["password"],
            }
        return self.db_config

    def get_connection(self):
        cfg = self.get_config()
        return pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["username"],
            password=cfg["password"],
            database=cfg["database"],
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5,
            ssl=self.ssl_context,
        )

    def run_query(self, sql, params=None, fetch=None):
        conn = self.get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql, params)
                if fetch == "one":
                    return cursor.fetchone()
                if fetch == "all":
                    return cursor.fetchall()
                if fetch == "auto" and cursor.description is not None:
                    return cursor.fetchall()
                conn.commit()
                return {"id": cursor.lastrowid, "rows_affected": cursor.rowcount}
        finally:
            conn.close()

    def init_db(self):
        self.run_query(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT PRIMARY KEY AUTO_INCREMENT,
                username VARCHAR(100) NOT NULL UNIQUE,
                email VARCHAR(255) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.run_query(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INT PRIMARY KEY AUTO_INCREMENT,
                user_id INT NOT NULL,
                title VARCHAR(255) NOT NULL,
                category VARCHAR(100) NOT NULL,
                filename VARCHAR(255) NOT NULL,
                s3_key VARCHAR(512) NOT NULL,
                content_type VARCHAR(150) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
