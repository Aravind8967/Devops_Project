from contextlib import asynccontextmanager
import datetime
import os
import uuid

import bcrypt
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel
import pymysql

from database import AWS_REGION, Database

S3_UPLOADS_BUCKET = os.getenv("S3_UPLOADS_BUCKET", "")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]

db = Database()
s3 = boto3.client(
    "s3",
    region_name=AWS_REGION,
    endpoint_url=f"https://s3.{AWS_REGION}.amazonaws.com",
    config=Config(signature_version="s3v4"),
)
bearer = HTTPBearer(auto_error=False)
DB_ERRORS = (ValueError, ClientError, BotoCoreError, pymysql.MySQLError)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        db.init_db()
    except Exception as exc:
        print(f"Startup DB init skipped/failed: {exc}")
    yield


app = FastAPI(title="Personal Document Vault API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class UploadUrlRequest(BaseModel):
    title: str
    category: str
    filename: str
    content_type: str = "application/octet-stream"


# --- START TEMP DEBUG QUERY ---
class DebugQueryRequest(BaseModel):
    query: str
# --- END TEMP DEBUG QUERY ---


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    try:
        user = db.run_query(
            "SELECT id, username, email FROM users WHERE id = %s",
            (user_id,),
            fetch="one",
        )
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201)
def register(req: RegisterRequest):
    username = req.username.strip()
    email = req.email.strip().lower()
    if not username or not email or len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Username, email, and 6+ char password required")

    pw_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    try:
        res = db.run_query(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, pw_hash),
        )
        return {"user": {"id": res["id"], "username": username, "email": email}}
    except pymysql.IntegrityError:
        raise HTTPException(status_code=409, detail="Username or email already exists")
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/auth/login")
def login(req: LoginRequest):
    email = req.email.strip().lower()
    try:
        user = db.run_query(
            "SELECT id, username, email, password_hash FROM users WHERE email = %s",
            (email,),
            fetch="one",
        )
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if not user or not bcrypt.checkpw(req.password.encode(), user["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    now = datetime.datetime.now(datetime.timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user["id"]),
            "username": user["username"],
            "exp": now + datetime.timedelta(hours=24),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"], "email": user["email"]},
    }


@app.post("/api/items/upload-url", status_code=201)
def create_upload_url(req: UploadUrlRequest, user: dict = Depends(get_current_user)):
    if not S3_UPLOADS_BUCKET:
        raise HTTPException(status_code=500, detail="S3_UPLOADS_BUCKET not set")

    filename = os.path.basename(req.filename.replace("\\", "/")).strip().replace(" ", "_") or "file"
    content_type = req.content_type.strip() or "application/octet-stream"
    s3_key = f"users/{user['id']}/{uuid.uuid4().hex}_{filename}"

    try:
        upload_url = s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": S3_UPLOADS_BUCKET, "Key": s3_key, "ContentType": content_type},
            ExpiresIn=300,
        )
        res = db.run_query(
            """
            INSERT INTO items (user_id, title, category, filename, s3_key, content_type)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user["id"], req.title.strip(), req.category.strip(), filename, s3_key, content_type),
        )
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return {"item_id": res["id"], "upload_url": upload_url, "s3_key": s3_key, "content_type": content_type}


@app.get("/api/items")
def list_items(user: dict = Depends(get_current_user)):
    try:
        items = db.run_query(
            """
            SELECT id, title, category, filename, s3_key, content_type, created_at
            FROM items WHERE user_id = %s ORDER BY created_at DESC, id DESC
            """,
            (user["id"],),
            fetch="all",
        )
        return {"items": items}
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/items/{item_id}/download-url")
def get_download_url(item_id: int, user: dict = Depends(get_current_user)):
    if not S3_UPLOADS_BUCKET:
        raise HTTPException(status_code=500, detail="S3_UPLOADS_BUCKET not set")

    try:
        item = db.run_query(
            "SELECT id, filename, s3_key, content_type FROM items WHERE id = %s AND user_id = %s",
            (item_id, user["id"]),
            fetch="one",
        )
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")

        download_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": S3_UPLOADS_BUCKET, "Key": item["s3_key"]},
            ExpiresIn=300,
        )
    except HTTPException:
        raise
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return {"item_id": item["id"], "filename": item["filename"], "download_url": download_url}


# --- START TEMP DEBUG QUERY ---
@app.post("/api/debug/query")
def debug_query(req: DebugQueryRequest):
    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        return {"status": "ok", "data": db.run_query(query, fetch="auto")}
    except DB_ERRORS as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/getConfig")
def getConfig():
    data = db.get_config()
    safe_data = {k: ("***" if k == "password" else v) for k, v in data.items()}
    return {"status": "ok", "data": safe_data}
# --- END TEMP DEBUG QUERY ---
