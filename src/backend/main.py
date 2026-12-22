from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import datetime
from botocore.exceptions import BotoCoreError, ClientError
import pymysql
from Terraform.Projects.devops_project.src.backend.database import Database

app = FastAPI()
db = Database()


class QueryRequest(BaseModel):
    query: str

class NewUser(BaseModel):
    user_name: str
    user_age: int

@app.get("/")
def read_root():
    return {"status": "ok", "message": f"Hello this is Aravind edited today {datetime.datetime.now()}"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.get("/test")
def test_function():
    return {"status" : "test function called"}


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

@app.get("/getUser/{user_id}")
def getUser(user_id: int):
    try:
        data = db.getUser(user_id)
        if data == []:
            return {"status": 404, "data": "User ID not found"}

        return {"status": "ok", "data": data}
    
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as e:
        raise HTTPException(status_code=500, detail=f"Query execution failed: {e}")

@app.get("/getAllUsers")
def getAllUsers():
    try:
        data = db.getAllUsers()

        if data == []:
            return {"status" : 404, "data" : "users table empty"}

        return {"status" : "ok", "data" : data}

    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as e:
        raise HTTPException(status_code=500, detail=f"Query execution failed: {e}")


@app.post("/newUser")
def newUser(request: NewUser):
    user_name = request.user_name.strip()
    user_age = request.user_age

    if not user_name:
        raise HTTPException(status_code=400, detail="user_name is required")
    if user_age < 0:
        raise HTTPException(status_code=400, detail="user_age must be 0 or greater")
    try:
        data = db.insertUser(user_name, user_age)
        return {"status" : "ok", "data" : data}
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as e:
        raise HTTPException(status_code=500, detail=f"Query execution failed: {e}")

@app.post("/executeQuery")
def execute_query(request: QueryRequest):
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        result = db.executeQuery(query)
        return {"status": "ok", "data": result}
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as e:
        raise HTTPException(status_code=500, detail=f"Query execution failed: {e}")