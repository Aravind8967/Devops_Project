import boto3
import pymysql

ssm = boto3.client("ssm", region_name="ap-south-1")

class Database:
    PARAM_NAMES = [
        "/app/db/host",
        "/app/db/name",
        "/app/db/username",
        "/app/db/password",
    ]

    def __init__(self):
        self.db_config = None

    def getParameters(self):
        if self.db_config is None:
            response = ssm.get_parameters(Names=self.PARAM_NAMES, WithDecryption=True)

            invalid = response.get("InvalidParameters", [])
            if invalid:
                raise ValueError(f"Invalid or missing SSM parameters: {invalid}")

            config = {p["Name"]: p["Value"] for p in response.get("Parameters", [])}

            missing = [name for name in self.PARAM_NAMES if not config.get(name)]
            if missing:
                raise ValueError(f"Empty or missing SSM parameter values: {missing}")

            self.db_config = {
                "host": config["/app/db/host"],
                "port": 3306,
                "username": config["/app/db/username"],
                "password": config["/app/db/password"],
                "database": config["/app/db/name"],
            }

        return self.db_config

    def getDBConnection(self):
        config = self.getParameters()
        return pymysql.connect(
            host=config["host"],
            port=config["port"],
            user=config["username"],
            password=config["password"],
            database=config["database"],
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5,
        )

    def getUser(self, user_id):
        conn = None
        try:
            conn = self.getDBConnection()
            with conn.cursor() as cursor:
                cursor.execute(
                    "select * from users where u_id = %s",
                    (user_id,)
                )
                if cursor.description is not None:
                    return cursor.fetchall()
                conn.commit()
                return {"rows_affected" : cursor.rowcount}
        finally:
            if conn is not None:
                conn.close()

    def insertUser(self, user_name, user_age):
        conn = None
        try:
            conn = self.getDBConnection()
            with conn.cursor() as cursor:
                cursor.execute(
                    "insert into users (u_name, u_age) VALUES (%s, %s)",
                    (user_name, user_age)
                )
                if cursor.description is not None:
                    return cursor.fetchall()

                conn.commit()
                return {"rows_affected" : cursor.rowcount}
        finally:
            if conn is not None:
                conn.close()

    def getAllUsers(self):
        conn = None
        try:
            conn = self.getDBConnection()
            with conn.cursor() as cursor:
                cursor.execute(
                    "select * from users"
                )

                if cursor.description is not None:
                    return cursor.fetchall()

                conn.commit()
                return {"rows_affected" : cursor.rowcount}
        finally:
            if conn is not None:
                conn.close()

    def executeQuery(self, query):
        conn = None
        try:
            conn = self.getDBConnection()
            with conn.cursor() as cursor:
                cursor.execute(query)
                if cursor.description is not None:
                    return cursor.fetchall()
                conn.commit()
                return {"rows_affected": cursor.rowcount}
        finally:
            if conn is not None:
                conn.close()