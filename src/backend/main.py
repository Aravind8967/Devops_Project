from contextlib import asynccontextmanager
import datetime
import logging
import os
import re
import uuid

import bcrypt
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel
import pymysql

from database import AWS_REGION, Database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment configuration
S3_UPLOADS_BUCKET = os.getenv("S3_UPLOADS_BUCKET", "")
JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    JWT_SECRET = "dev-only-insecure-secret-change-me"
    logger.warning("JWT_SECRET is not set; using insecure local development fallback.")

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "24"))
PRESIGNED_URL_EXPIRY = 300

raw_cors = os.getenv("CORS_ORIGINS", "*").strip()
if raw_cors == "*":
    CORS_ORIGINS = ["*"]
    ALLOW_CREDENTIALS = False
else:
    CORS_ORIGINS = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]
    ALLOW_CREDENTIALS = True

db = Database()
s3_client = boto3.client(
    "s3",
    region_name=AWS_REGION,
    endpoint_url=f"https://s3.{AWS_REGION}.amazonaws.com",
    config=Config(signature_version="s3v4"),
)
bearer_scheme = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        db.init_db()
    except Exception as exc:
        logger.warning("Startup DB initialization skipped/failed: %s", exc)
    yield


app = FastAPI(title="Personal Document Vault API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------- Pydantic Models -----------------------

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


# ----------------------- Helpers -----------------------

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user: dict) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "email": user["email"],
        "iat": now,
        "exp": now + datetime.timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    try:
        user = db.get_user_by_id(user_id)
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Database error: {exc}")

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename.replace("\\", "/")).strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "document"


def require_s3_bucket() -> str:
    if not S3_UPLOADS_BUCKET:
        raise HTTPException(
            status_code=500,
            detail="S3_UPLOADS_BUCKET environment variable is not configured",
        )
    return S3_UPLOADS_BUCKET


# ----------------------- Endpoints -----------------------

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(request: RegisterRequest):
    username = request.username.strip()
    email = request.email.strip().lower()
    password = request.password

    if not username or not email or not password:
        raise HTTPException(
            status_code=400,
            detail="username, email, and password are required",
        )
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
    if len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 6 characters long",
        )
    if len(password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=400,
            detail="Password must not exceed 72 bytes",
        )

    password_hash = hash_password(password)
    try:
        user = db.create_user(username, email, password_hash)
        return {"status": "ok", "user": user}
    except pymysql.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Registration failed: {exc}")


@app.post("/api/auth/login")
def login_user(request: LoginRequest):
    email = request.email.strip().lower()
    password = request.password

    if not email or not password:
        raise HTTPException(status_code=400, detail="email and password are required")

    try:
        user = db.get_user_by_email(email)
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Login failed: {exc}")

    if not user or not verify_password(password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
        },
    }


@app.post("/api/items/upload-url", status_code=status.HTTP_201_CREATED)
def create_upload_url(
    request: UploadUrlRequest,
    current_user: dict = Depends(get_current_user),
):
    bucket = require_s3_bucket()
    title = request.title.strip()
    category = request.category.strip()
    safe_name = sanitize_filename(request.filename)
    content_type = (request.content_type or "application/octet-stream").strip()

    if not title or not category or not request.filename.strip():
        raise HTTPException(
            status_code=400,
            detail="title, category, and filename are required",
        )

    s3_key = f"users/{current_user['id']}/{uuid.uuid4().hex}_{safe_name}"

    try:
        upload_url = s3_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": bucket,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=PRESIGNED_URL_EXPIRY,
        )
        item_id = db.create_item(
            user_id=current_user["id"],
            title=title,
            category=category,
            filename=safe_name,
            s3_key=s3_key,
            content_type=content_type,
        )
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create upload URL: {exc}")

    return {
        "item_id": item_id,
        "upload_url": upload_url,
        "s3_key": s3_key,
        "content_type": content_type,
        "expires_in": PRESIGNED_URL_EXPIRY,
    }


@app.get("/api/items")
def list_items(current_user: dict = Depends(get_current_user)):
    try:
        items = db.get_items_for_user(current_user["id"])
        return {"items": items}
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load items: {exc}")


@app.get("/api/items/{item_id}/download-url")
def get_download_url(
    item_id: int,
    current_user: dict = Depends(get_current_user),
):
    bucket = require_s3_bucket()

    try:
        item = db.get_item_for_user(item_id, current_user["id"])
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch item: {exc}")

    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    try:
        download_url = s3_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": bucket,
                "Key": item["s3_key"],
            },
            ExpiresIn=PRESIGNED_URL_EXPIRY,
        )
    except (ClientError, BotoCoreError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate download URL: {exc}")

    return {
        "item_id": item["id"],
        "filename": item["filename"],
        "content_type": item["content_type"],
        "download_url": download_url,
        "expires_in": PRESIGNED_URL_EXPIRY,
    }


# --- START TEMP DEBUG QUERY ---
@app.post("/api/debug/query")
def debug_query(request: DebugQueryRequest):
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        result = db.execute_query(query)
        return {"status": "ok", "data": result}
    except (ValueError, ClientError, BotoCoreError, pymysql.MySQLError) as exc:
        raise HTTPException(status_code=500, detail=f"Query execution failed: {exc}")
# --- END TEMP DEBUG QUERY ---
