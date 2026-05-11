import os
import secrets
import time
from datetime import datetime, timezone
from typing import Optional

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, field_validator
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from lib.email_service import send_password_reset_email, send_verification_email
from lib.storage import storage
from lib.upload import UploadError, upload_avatar

load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET or len(JWT_SECRET) < 32:
    raise SystemExit("JWT_SECRET must be set and at least 32 characters long")

APP_URL = os.getenv("APP_URL", "http://localhost:8000")
CORS_ORIGIN = os.getenv("CORS_ORIGIN", "http://localhost:8000")

# --- App Setup ---
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="My Website API", docs_url="/docs")
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"error": "Too many requests, please try again later"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=[CORS_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
import logging
import time as _time

logging.basicConfig(level=logging.INFO, format="%(message)s")
request_logger = logging.getLogger("request")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = _time.time()
    response = await call_next(request)
    duration_ms = round((_time.time() - start) * 1000)
    status = response.status_code
    color = "\033[32m" if status < 300 else "\033[33m" if status < 400 else "\033[31m"
    reset = "\033[0m"
    request_logger.info(
        f"{color}{request.method}{reset} {request.url.path} {status} {duration_ms}ms {request.client.host if request.client else '-'}"
    )
    return response


# Static files
app.mount("/uploads", StaticFiles(directory="public/uploads", check_dir=False), name="uploads")


# --- Request Models ---
class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("username")
    @classmethod
    def username_valid(cls, value: str) -> str:
        if len(value) < 3 or len(value) > 30:
            raise ValueError("用户名长度需在 3-30 位之间")
        return value

    @field_validator("password")
    @classmethod
    def password_valid(cls, value: str) -> str:
        import re

        if len(value) < 8:
            raise ValueError("密码至少 8 位")
        if not re.search(r"[a-z]", value):
            raise ValueError("密码需包含小写字母")
        if not re.search(r"[A-Z]", value):
            raise ValueError("密码需包含大写字母")
        if not re.search(r"\d", value):
            raise ValueError("密码需包含数字")
        return value


class LoginRequest(BaseModel):
    username: str
    password: str


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    password: str

    @field_validator("password")
    @classmethod
    def password_valid(cls, value: str) -> str:
        import re

        if len(value) < 8:
            raise ValueError("密码至少 8 位")
        if not re.search(r"[a-z]", value):
            raise ValueError("密码需包含小写字母")
        if not re.search(r"[A-Z]", value):
            raise ValueError("密码需包含大写字母")
        if not re.search(r"\d", value):
            raise ValueError("密码需包含数字")
        return value


class UpdateProfileRequest(BaseModel):
    bio: Optional[str] = None


# --- Auth Dependency ---
async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("authorization", "")
    token = auth_header.replace("Bearer ", "") if auth_header.startswith("Bearer ") else ""
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


# --- Routes ---
@app.on_event("startup")
async def startup():
    await storage.init()
    os.makedirs("public/uploads/avatars", exist_ok=True)


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/api/register")
@limiter.limit("5/15minutes")
async def register(request: Request, body: RegisterRequest):
    existing_user = await storage.find_by_username(body.username)
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")

    existing_email = await storage.find_by_email(body.email)
    if existing_email:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt(12)).decode()
    user = await storage.create_user(
        {
            "username": body.username,
            "email": body.email,
            "password": hashed_password,
            "avatar": None,
            "bio": "",
        }
    )

    code = str(secrets.randbelow(900000) + 100000)
    await storage.set_verification_code(body.email, code)
    await send_verification_email(body.email, code, body.username)

    return {
        "message": "Registration successful! Please check your email.",
        "user": {"id": user["id"], "username": body.username, "email": body.email},
    }


@app.post("/api/verify-email")
async def verify_email(body: VerifyEmailRequest):
    stored = await storage.get_verification_code(body.email)
    if not stored:
        raise HTTPException(status_code=400, detail="No verification code found")

    if time.time() * 1000 > stored["expiresAt"]:
        await storage.delete_verification_code(body.email)
        raise HTTPException(status_code=400, detail="Code expired")

    if stored["code"] != body.code:
        raise HTTPException(status_code=400, detail="Invalid code")

    user = await storage.find_by_email(body.email)
    if user:
        await storage.update_user(user["id"], {"verified": True})

    await storage.delete_verification_code(body.email)
    return {"message": "Email verified successfully"}


@app.post("/api/login")
@limiter.limit("5/15minutes")
async def login(request: Request, body: LoginRequest):
    user = await storage.find_by_username(body.username)
    if not user:
        user = await storage.find_by_email(body.username)

    if not user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not bcrypt.checkpw(body.password.encode(), user["password"].encode()):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    token = jwt.encode(
        {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "exp": int(time.time()) + 7 * 24 * 60 * 60,
        },
        JWT_SECRET,
        algorithm="HS256",
    )

    return {
        "message": "Login successful",
        "token": token,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "avatar": user.get("avatar"),
            "bio": user.get("bio", ""),
            "verified": user.get("verified", False),
        },
    }


@app.get("/api/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    user = await storage.find_by_id(current_user["id"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "avatar": user.get("avatar"),
            "bio": user.get("bio", ""),
            "verified": user.get("verified", False),
            "createdAt": user.get("createdAt"),
        }
    }


@app.put("/api/profile")
async def update_profile(body: UpdateProfileRequest, current_user: dict = Depends(get_current_user)):
    updates = {}
    if body.bio is not None:
        updates["bio"] = body.bio

    user = await storage.update_user(current_user["id"], updates)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "message": "Profile updated",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "bio": user.get("bio", ""),
        },
    }


@app.post("/api/avatar")
@limiter.limit("20/hour")
async def upload_avatar_endpoint(
    request: Request,
    avatar: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    try:
        result = await upload_avatar(current_user["id"], avatar)
        await storage.update_user(current_user["id"], {"avatar": result["url"]})
        return {"message": "Avatar uploaded", "avatar": result["url"]}
    except UploadError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/forgot-password")
@limiter.limit("5/15minutes")
async def forgot_password(request: Request, body: ForgotPasswordRequest):
    user = await storage.find_by_email(body.email)
    if not user:
        return {"message": "If email exists, a reset link has been sent"}

    token = secrets.token_hex(32)
    await storage.set_reset_token(body.email, token)
    await send_password_reset_email(body.email, token, user["username"])

    return {"message": "If email exists, a reset link has been sent"}


@app.post("/api/reset-password")
@limiter.limit("5/15minutes")
async def reset_password(request: Request, body: ResetPasswordRequest):
    data = await storage.get_reset_token(body.token)
    if not data or time.time() * 1000 > data["expiresAt"]:
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    user = await storage.find_by_email(data["email"])
    if user:
        hashed_password = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt(12)).decode()
        await storage.update_user(user["id"], {"password": hashed_password})

    await storage.delete_reset_token(body.token)
    return {"message": "Password reset successful"}


# --- Posts API ---

class CreatePostRequest(BaseModel):
    title: str
    content: str

    @field_validator("title")
    @classmethod
    def title_valid(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 100:
            raise ValueError("标题不能为空且不超过 100 字")
        return value

    @field_validator("content")
    @classmethod
    def content_valid(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 10000:
            raise ValueError("内容不能为空且不超过 10000 字")
        return value


class CreateReplyRequest(BaseModel):
    content: str

    @field_validator("content")
    @classmethod
    def content_valid(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 5000:
            raise ValueError("回复不能为空且不超过 5000 字")
        return value


@app.post("/api/posts")
async def create_post(body: CreatePostRequest, current_user: dict = Depends(get_current_user)):
    post = await storage.create_post(
        author_id=current_user["id"],
        author_name=current_user["username"],
        title=body.title,
        content=body.content,
    )
    return {"message": "发帖成功", "post": post}


@app.get("/api/posts")
async def list_posts(page: int = 1, pageSize: int = 10, authorId: Optional[str] = None):
    result = await storage.get_posts(page=page, page_size=pageSize, author_id=authorId)
    return result


@app.get("/api/posts/{post_id}")
async def get_post_detail(post_id: str):
    post = await storage.get_post(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return {"post": post}


@app.delete("/api/posts/{post_id}")
async def delete_post(post_id: str, current_user: dict = Depends(get_current_user)):
    deleted = await storage.delete_post(post_id, current_user["id"])
    if not deleted:
        raise HTTPException(status_code=403, detail="无权删除或帖子不存在")
    return {"message": "已删除"}


# --- Replies API ---

@app.post("/api/posts/{post_id}/replies")
async def add_reply(post_id: str, body: CreateReplyRequest, current_user: dict = Depends(get_current_user)):
    reply = await storage.add_reply(
        post_id=post_id,
        author_id=current_user["id"],
        author_name=current_user["username"],
        content=body.content,
    )
    if not reply:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return {"message": "回复成功", "reply": reply}


@app.delete("/api/posts/{post_id}/replies/{reply_id}")
async def delete_reply(post_id: str, reply_id: str, current_user: dict = Depends(get_current_user)):
    deleted = await storage.delete_reply(post_id, reply_id, current_user["id"])
    if not deleted:
        raise HTTPException(status_code=403, detail="无权删除或回复不存在")
    return {"message": "已删除"}


@app.get("/api/my/replies")
async def get_my_replies(current_user: dict = Depends(get_current_user)):
    replies = await storage.get_user_replies(current_user["id"])
    return {"replies": replies}


# --- Likes API ---

@app.post("/api/posts/{post_id}/like")
async def toggle_like_post(post_id: str, current_user: dict = Depends(get_current_user)):
    result = await storage.toggle_post_like(post_id, current_user["id"])
    if not result:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return result


@app.post("/api/posts/{post_id}/replies/{reply_id}/like")
async def toggle_like_reply(post_id: str, reply_id: str, current_user: dict = Depends(get_current_user)):
    result = await storage.toggle_reply_like(post_id, reply_id, current_user["id"])
    if not result:
        raise HTTPException(status_code=404, detail="回复不存在")
    return result


# --- SPA Fallback ---
@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    file_path = f"public/{full_path}"
    if os.path.isfile(file_path):
        return FileResponse(file_path)
    return FileResponse("public/index.html")


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
