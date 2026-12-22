import boto3
import pymysql

ssm = boto3.client("ssm", region_name="ap-south-1")

response = ssm.get_parameters(
    Names=["/app/db/host", "/app/db/name", "/app/db/username", "/app/db/password"],
    WithDecryption=True,
)

if response.get("InvalidParameters"):
    raise ValueError(f"Missing SSM parameters: {response['InvalidParameters']}")

def getSSMParameters():
    ssm_parameters = {}

    for p in response["Parameters"]:
        ssm_parameters[p["Name"]] = p["Value"]