from fastapi import FastAPI, HTTPException
import datetime
from botocore.exceptions import BotoCoreError, ClientError
import pymysql
from database import Database

app = FastAPI()
db = Database()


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
    try:
        params = db.getParameters()
    except (ValueError, ClientError, BotoCoreError) as e:
        raise HTTPException(status_code=500, detail=f"Failed to load SSM parameters: {e}")

    safe_params = {k: ("***" if k == "password" else v) for k, v in params.items()}
    return {"status": safe_params}

@app.get("/getConnection")
def get_connection():
    conn = None
    try:
        conn = db.getDBConnection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 AS ok")
            result = cursor.fetchone()
        return {"status": "connected", "result": result}
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as e:
        raise HTTPException(status_code=500, detail=f"Database connection failed: {e}")
    finally:
        if conn is not None:
            conn.close()