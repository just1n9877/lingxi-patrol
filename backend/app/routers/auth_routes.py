from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth_core import authenticate_user, create_access_token, hash_password, verify_password
from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.email_service import MailConfigError, send_password_reset_email
from app.models import NotificationPreference, PasswordResetToken, SecurityAuditLog, User, UserRole
from app.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileUpdate,
    UserPublic,
)

router = APIRouter()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def write_audit(db: Session, user_id: int | None, action: str, status_: str, detail: str | None, ip: str | None) -> None:
    db.add(SecurityAuditLog(user_id=user_id, action=action, status=status_, detail=detail, ip_address=ip))
    db.commit()


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    user = authenticate_user(db, body.username, body.password)
    if not user:
        write_audit(db, None, "login", "failed", body.username, _client_ip(request))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if not getattr(user, "is_active", True):
        write_audit(db, user.id, "login", "failed", "disabled user", _client_ip(request))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User disabled")
    token = create_access_token(str(user.id))
    write_audit(db, user.id, "login", "success", None, _client_ip(request))
    return TokenResponse(access_token=token)


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> User:
    username = body.username.strip()
    email = body.email.strip().lower()
    if db.query(User).filter(User.username == username).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if db.query(User).filter(User.email == email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
    user = User(
        username=username,
        email=email,
        hashed_password=hash_password(body.password),
        role=UserRole.guard,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(NotificationPreference(user_id=user.id))
    db.commit()
    return user


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.put("/me", response_model=UserPublic)
def update_me(
    body: UserProfileUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    data = body.model_dump(exclude_unset=True)
    email = data.get("email")
    if email:
        email = str(email).strip().lower()
        exists = db.query(User).filter(User.email == email, User.id != user.id).first()
        if exists is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
        data["email"] = email
    for key, value in data.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    write_audit(db, user.id, "profile_update", "success", None, _client_ip(request))
    return user


@router.post("/change-password", response_model=dict)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    if not verify_password(body.current_password, user.hashed_password):
        write_audit(db, user.id, "change_password", "failed", "incorrect current password", _client_ip(request))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    user.hashed_password = hash_password(body.new_password)
    db.commit()
    write_audit(db, user.id, "change_password", "success", None, _client_ip(request))
    return {"message": "password updated"}


@router.post("/password-reset/request", response_model=dict)
def request_password_reset(body: PasswordResetRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.email == body.email).first()
    generic = {"message": "如果邮箱存在，重置邮件已发送"}
    if user is None:
        write_audit(db, None, "password_reset_request", "ignored", body.email, _client_ip(request))
        return generic

    token = secrets.token_urlsafe(32)
    row = PasswordResetToken(
        user_id=user.id,
        token_hash=_hash_reset_token(token),
        expires_at=_utcnow_naive() + timedelta(minutes=30),
    )
    db.add(row)
    db.commit()

    reset_url = f"{settings.app_public_url}/login?reset_token={token}"
    try:
        send_password_reset_email(body.email, reset_url)
    except MailConfigError as exc:
        write_audit(db, user.id, "password_reset_request", "failed", str(exc), _client_ip(request))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except OSError as exc:
        write_audit(db, user.id, "password_reset_request", "failed", str(exc), _client_ip(request))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="重置邮件发送失败，请稍后重试") from exc

    write_audit(db, user.id, "password_reset_request", "success", None, _client_ip(request))
    return generic


@router.post("/password-reset/confirm", response_model=dict)
def confirm_password_reset(body: PasswordResetConfirmRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    token_hash = _hash_reset_token(body.token)
    row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    now = _utcnow_naive()
    if row is None or row.used_at is not None or row.expires_at < now:
        write_audit(db, None, "password_reset_confirm", "failed", "invalid token", _client_ip(request))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="重置链接无效或已过期")

    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="重置链接无效或已过期")

    user.hashed_password = hash_password(body.new_password)
    row.used_at = now
    db.commit()
    write_audit(db, user.id, "password_reset_confirm", "success", None, _client_ip(request))
    return {"message": "password reset"}
