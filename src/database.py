import boto3
import pymysql

ssm = boto3.client("ssm", region_name="ap-south-1")

class Database:
    def __init___(self):
        self.db_config = self.getParameters()

    def getDBConnection(self):
        return pymysql.connect(
            host = self.db_config["host"],
            port = self.db_config["port"],
            user = self.db_config["username"],
            password = self.db_config["password"],
            database = self.db_config["database"],
            cursorclass = pymysql.cursors.DictCursor,
            connect_timeout = 5
        )

    def getParameters(self):
        if not self.db_config:
            names = ["/app/db/host", "/app/db/name", "/app/db/username", "/app/db/password", "/app/db/name"]
            response = ssm.get_parameters(Names=names, WithDecryption=True)
            config = {p["Name"]: p["Value"] for p in response["Parameters"]}

            data = {
                "host" : config.get("/app/db/host", ""),
                "port" : 3306,
                "username" : config.get("/app/db/username", ""),
                "password" : config.get("/app/db/password", ""),
                "database" : config.get("/app/db/name", "")
            } 

            return data
        else:
            return self.db_config