import json
import logging
import os
import ssl

import boto3
import pymysql

logger = logging.getLogger(__name__)

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")


def _build_ssl_context():
    ca_path = os.getenv("DB_SSL_CA")
    if ca_path and os.path.exists(ca_path):
        return ssl.create_default_context(cafile=ca_path)

    # TLS enabled for RDS Proxy connections.
    # Set DB_SSL_CA to the AWS RDS global-bundle.pem path for strict certificate verification.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class Database:
    PARAM_NAMES = [
        "/app/db/host",
        "/app/db/port",
        "/app/db/name",
        "/app/db/secret_arn",
    ]

    def __init__(self):
        self.db_config = None
        self._ssm = boto3.client("ssm", region_name=AWS_REGION)
        self._secrets = boto3.client("secretsmanager", region_name=AWS_REGION)
        self._ssl_context = _build_ssl_context()

    def get_parameters(self):
        if self.db_config is not None:
            return self.db_config

        response = self._ssm.get_parameters(Names=self.PARAM_NAMES, WithDecryption=True)

        invalid = response.get("InvalidParameters", [])
        if invalid:
            raise ValueError(f"Invalid or missing SSM parameters: {invalid}")

        params = {p["Name"]: p["Value"] for p in response.get("Parameters", [])}
        missing = [name for name in self.PARAM_NAMES if not params.get(name)]
        if missing:
            raise ValueError(f"Empty or missing SSM parameter values: {missing}")

        secret_arn = params["/app/db/secret_arn"]
        secret_resp = self._secrets.get_secret_value(SecretId=secret_arn)
        secret_str = secret_resp.get("SecretString")
        if not secret_str:
            raise ValueError("Secrets Manager secret does not contain SecretString")

        secret = json.loads(secret_str)
        username = secret.get("username")
        password = secret.get("password")
        if not username or not password:
            raise ValueError("DB secret must include 'username' and 'password' keys")

        self.db_config = {
            "host": params["/app/db/host"],
            "port": int(params["/app/db/port"]),
            "database": params["/app/db/name"],
            "username": username,
            "password": password,
        }
        return self.db_config

    def get_connection(self):
        config = self.get_parameters()
        return pymysql.connect(
            host=config["host"],
            port=config["port"],
            user=config["username"],
            password=config["password"],
            database=config["database"],
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5,
            ssl=self._ssl_context,
        )

    def init_db(self):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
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
                cursor.execute(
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
            conn.commit()
            logger.info("Database tables verified/created successfully.")
        finally:
            if conn is not None:
                conn.close()

    def create_user(self, username: str, email: str, password_hash: str):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO users (username, email, password_hash)
                    VALUES (%s, %s, %s)
                    """,
                    (username, email, password_hash),
                )
                user_id = cursor.lastrowid
            conn.commit()
            return {"id": user_id, "username": username, "email": email}
        finally:
            if conn is not None:
                conn.close()

    def get_user_by_email(self, email: str):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, username, email, password_hash, created_at
                    FROM users
                    WHERE email = %s
                    """,
                    (email,),
                )
                return cursor.fetchone()
        finally:
            if conn is not None:
                conn.close()

    def get_user_by_id(self, user_id: int):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, username, email, created_at
                    FROM users
                    WHERE id = %s
                    """,
                    (user_id,),
                )
                return cursor.fetchone()
        finally:
            if conn is not None:
                conn.close()

    def create_item(
        self,
        user_id: int,
        title: str,
        category: str,
        filename: str,
        s3_key: str,
        content_type: str,
    ):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO items (user_id, title, category, filename, s3_key, content_type)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (user_id, title, category, filename, s3_key, content_type),
                )
                item_id = cursor.lastrowid
            conn.commit()
            return item_id
        finally:
            if conn is not None:
                conn.close()

    def get_items_for_user(self, user_id: int):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, user_id, title, category, filename, s3_key, content_type, created_at
                    FROM items
                    WHERE user_id = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (user_id,),
                )
                return cursor.fetchall()
        finally:
            if conn is not None:
                conn.close()

    def get_item_for_user(self, item_id: int, user_id: int):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, user_id, title, category, filename, s3_key, content_type, created_at
                    FROM items
                    WHERE id = %s AND user_id = %s
                    """,
                    (item_id, user_id),
                )
                return cursor.fetchone()
        finally:
            if conn is not None:
                conn.close()

    # --- START TEMP DEBUG QUERY ---
    def execute_query(self, query: str):
        conn = None
        try:
            conn = self.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(query)
                if cursor.description is not None:
                    return cursor.fetchall()
                conn.commit()
                return {"rows_affected": cursor.rowcount}
        finally:
            if conn is not None:
                conn.close()
    # --- END TEMP DEBUG QUERY ---
