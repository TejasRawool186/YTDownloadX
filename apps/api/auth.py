"""Argon2id authentication and HttpOnly session cookies."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.errors import AppError
from apps.api.models import User

SESSION_COOKIE_NAME = "ytdx_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 days

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password against an Argon2id hash."""
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="ytdx-session-v2")


def sign_session_token(secret: str, user_id: str) -> str:
    """Sign an HttpOnly session token for ``user_id``."""
    return _serializer(secret).dumps({"uid": user_id})


def verify_session_token(secret: str, token: str) -> str | None:
    """Verify a signed session token and return the user_id or None."""
    try:
        data = _serializer(secret).loads(token, max_age=SESSION_MAX_AGE_SECONDS)
        uid = data.get("uid")
        return str(uid) if uid else None
    except (BadSignature, SignatureExpired):
        return None


def get_db(request: Request):  # type: ignore[no-untyped-def]
    """Yield a DB session from app.state.session_factory."""
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def _get_or_create_local_owner(db: Session) -> User:
    """Return the singleton local owner user for zero-login local_private mode."""
    user = db.scalar(select(User).where(User.role == "owner").order_by(User.created_at.asc()).limit(1))
    if user:
        return user
    user = User(username="local_owner", role="owner", password_hash="!local-private-no-login")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_current_user(
    request: Request,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the authenticated user, or auto-resolve local_owner in local_private mode."""
    if not session_token:
        if request.app.state.settings.app_mode == "local_private":
            return _get_or_create_local_owner(db)
        raise AppError(
            status_code=401,
            error_code="AUTHORIZATION_REQUIRED",
            title="Authentication required",
            detail="Please sign in to access this resource.",
        )
    secret = request.app.state.settings.session_secret
    user_id = verify_session_token(secret, session_token)
    if not user_id:
        raise AppError(
            status_code=401,
            error_code="AUTHORIZATION_REQUIRED",
            title="Invalid session",
            detail="Your session has expired or is invalid.",
        )
    user = db.get(User, user_id)
    if not user:
        raise AppError(
            status_code=401,
            error_code="AUTHORIZATION_REQUIRED",
            title="User not found",
            detail="Session user no longer exists.",
        )
    return user


class AuthCredentials(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str
    role: str


router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, request: Request, user_id: str) -> None:
    token = sign_session_token(request.app.state.settings.session_secret, user_id)
    is_https = request.app.state.settings.public_base_url.startswith("https://")
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=SESSION_MAX_AGE_SECONDS,
        path="/",
    )


@router.post("/bootstrap", response_model=UserOut, status_code=201)
def bootstrap_owner(
    body: AuthCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserOut:
    """Create the initial local owner account if no users exist yet."""
    user_count = db.scalar(select(func.count()).select_from(User)) or 0
    if user_count > 0:
        raise AppError(
            status_code=409,
            error_code="ALREADY_INITIALIZED",
            title="Owner already exists",
            detail="Initial owner account has already been created.",
        )
    user = User(
        username=body.username.strip(),
        role="owner",
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    _set_session_cookie(response, request, user.id)
    return UserOut(id=user.id, username=user.username, role=user.role)


@router.post("/login", response_model=UserOut)
def login(
    body: AuthCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserOut:
    """Authenticate with username and password."""
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if not user or not verify_password(user.password_hash, body.password):
        raise AppError(
            status_code=401,
            error_code="AUTHORIZATION_REQUIRED",
            title="Invalid credentials",
            detail="Incorrect username or password.",
        )
    _set_session_cookie(response, request, user.id)
    return UserOut(id=user.id, username=user.username, role=user.role)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    """Clear session cookie."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user."""
    return UserOut(id=user.id, username=user.username, role=user.role)
