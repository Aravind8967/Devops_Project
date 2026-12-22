from fastapi import FastAPI
import datetime
import boto3

app = FastAPI()

ssm = boto3.client("ssm", region_name="ap-south-1")


@app.get("/")
def read_root():
    return {"status": "ok", "message": f"Hello this is Aravind edited today {datetime.datetime.now()}"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.get("/test")
def test_function():
    return {"status" : "test function called"}

@app.get("/new")
def new_function():
    return {"status" : "new force deployment by jenkins"}

@app.get("/Aravind")
def aravind_function():
    return {"status" : "this is Aravind function be carefull..!"}

@app.get("/test2")
def test2():
    return {"status" : "this is second deployment"}

@app.get("/test3")
def test3():
    return {"status" : "this is test3 api"}


@app.get("/getParameters")
def get_parameters():
    names = ["/app/db/host", "/app/db/name", "/app/db/username", "/app/db/password"]
    response = ssm.get_parameters(Names=names, WithDecryption=True)
    values = {p["Name"]: p["Value"] for p in response["Parameters"]}

    return {
        "host": values.get("/app/db/host"),
        "name": values.get("/app/db/name"),
        "username": values.get("/app/db/username"),
        "password_loaded": "/app/db/password" in values,
        "missing": response["InvalidParameters"],
    }