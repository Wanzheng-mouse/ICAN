"""Authentication, user profile, and template-event endpoints.

Moved verbatim from ``app/main.py`` during the phase-2 router split (M4).
All paths and behaviours are preserved.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.domain import (
    DEFAULT_PREFERENCES,
    get_current_token,
    get_current_user,
    get_or_404,
    hash_password,
    hash_token,
    issue_token,
    user_to_read,
    verify_password,
)
from app.models import AuthToken, PasswordResetToken, User
from app.schemas import (
    AuthRead,
    DirectPasswordReset,
    LoginRequest,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequestRead,
    ProfileUpdate,
    RegisterRequest,
    UserPreferences,
    UserRead,
)
from app.services.mail import send_password_reset
from app.shared import PREFIX, _utcnow

router = APIRouter()


@router.post(f"{PREFIX}/auth/login", response_model=AuthRead, tags=["auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthRead:
    username = payload.username.strip().lower()
    user = (
        db.query(User)
        .filter((User.login_name == username) | (User.email == username))
        .first()
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    user.preferences = {**(user.preferences or {}), "last_login_at": f"{_utcnow().isoformat()}Z"}
    db.commit()
    return AuthRead(token=issue_token(db, user, payload.remember), user=user_to_read(user))


@router.post(f"{PREFIX}/auth/register", response_model=AuthRead, status_code=201, tags=["auth"])
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthRead:
    login_name = payload.loginName
    email = payload.email
    duplicate = (
        db.query(User).filter((User.login_name == login_name) | (User.email == email)).first()
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="该账号或邮箱已被注册")
    user = User(
        login_name=login_name,
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role="operator",
        department=payload.department,
        avatar=f"https://api.dicebear.com/7.x/avataaars/svg?seed={quote(payload.name)}",
        preferences={**DEFAULT_PREFERENCES, "last_login_at": f"{_utcnow().isoformat()}Z"},
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="该账号或邮箱已被注册") from None
    db.refresh(user)
    return AuthRead(token=issue_token(db, user, payload.remember), user=user_to_read(user))


@router.post(f"{PREFIX}/auth/logout", status_code=204, tags=["auth"])
def logout(token: str = Depends(get_current_token), db: Session = Depends(get_db)) -> Response:
    stored = db.get(AuthToken, hash_token(token))
    if stored is not None:
        db.delete(stored)
        db.commit()
    return Response(status_code=204)


@router.post(
    f"{PREFIX}/auth/forgot-password", response_model=PasswordResetRequestRead, tags=["auth"]
)
def request_password_reset(
    payload: PasswordResetRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> PasswordResetRequestRead:
    generic = "如果邮箱已注册，密码重置凭据已经生成"
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if user is None:
        return PasswordResetRequestRead(message=generic)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False)
    ).update({PasswordResetToken.used: True})
    token = secrets.token_urlsafe(40)
    db.add(PasswordResetToken(token=token, user_id=user.id))
    db.commit()
    background_tasks.add_task(send_password_reset, user.email, token)
    return PasswordResetRequestRead(
        message=generic, reset_token=token if settings.expose_reset_token else None
    )


@router.post(f"{PREFIX}/auth/reset-password", status_code=204, tags=["auth"])
def reset_password(payload: PasswordResetConfirm, db: Session = Depends(get_db)) -> Response:
    reset = db.get(PasswordResetToken, payload.token)
    if reset is None or reset.used or reset.created_at < _utcnow() - timedelta(minutes=30):
        raise HTTPException(status_code=400, detail="重置凭据无效或已过期")
    user = get_or_404(User, reset.user_id, db, "User")
    user.password_hash = hash_password(payload.new_password)
    reset.used = True
    db.query(AuthToken).filter(AuthToken.user_id == user.id).delete()
    db.commit()
    return Response(status_code=204)


@router.post(f"{PREFIX}/auth/direct-reset-password", status_code=204, tags=["auth"])
def direct_reset_password(
    payload: DirectPasswordReset, db: Session = Depends(get_db)
) -> Response:
    """非生产环境简易密码重置：确认注册邮箱存在后直接更新密码（生产环境禁用）。"""
    if settings.environment.lower() == "production":
        raise HTTPException(
            status_code=403, detail="生产环境已禁用免邮件直接重置，请使用邮箱重置或联系管理员"
        )
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None:
        raise HTTPException(status_code=404, detail="未找到该注册邮箱对应的账号")
    user.password_hash = hash_password(payload.new_password)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False)
    ).update({PasswordResetToken.used: True})
    db.query(AuthToken).filter(AuthToken.user_id == user.id).delete()
    db.commit()
    return Response(status_code=204)


@router.post(f"{PREFIX}/auth/change-password", status_code=204, tags=["auth"])
def change_password(
    payload: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """已登录用户主动修改密码。
    1. 校验旧密码正确性。
    2. 写入新密码哈希。
    3. 立即吊销该用户全部已签发 token，强制重新登录。
    """
    if not verify_password(payload.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码不正确")
    user.password_hash = hash_password(payload.new_password)
    db.query(AuthToken).filter(AuthToken.user_id == user.id).delete()
    db.commit()
    return Response(status_code=204)


@router.get(f"{PREFIX}/users/me", response_model=UserRead, tags=["users"])
def get_my_profile(
    user: User = Depends(get_current_user),
    token: str = Depends(get_current_token),
    db: Session = Depends(get_db),
) -> UserRead:
    result = user_to_read(user)
    if not result.last_login_at:
        stored = db.get(AuthToken, hash_token(token))
        if stored is not None and stored.created_at is not None:
            ts = f"{stored.created_at.isoformat()}Z"
            user.preferences = {**(user.preferences or {}), "last_login_at": ts}
            db.commit()
            result = result.model_copy(update={"last_login_at": ts})
    return result


def _validate_avatar_value(value: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        return ""
    lowered = trimmed.lower()
    if lowered.startswith(("https://", "http://", "/")):
        return trimmed
    if lowered.startswith(
        (
            "data:image/png;base64,",
            "data:image/jpeg;base64,",
            "data:image/jpg;base64,",
            "data:image/gif;base64,",
            "data:image/webp;base64,",
        )
    ):
        return trimmed
    raise ValueError("头像地址格式不支持，仅支持 HTTP(S) 图片链接或常见图片 Data URI")


@router.put(f"{PREFIX}/users/me", response_model=UserRead, tags=["users"])
def update_profile(
    payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> UserRead:
    data = payload.model_dump(exclude_unset=True)
    current_prefs = dict(user.preferences or {})
    prefs = data.get("preferences")
    if prefs is not None:
        merged_pref_fields = {
            **{k: v for k, v in current_prefs.items() if k in DEFAULT_PREFERENCES},
            **{k: v for k, v in prefs.items() if v is not None},
        }
        UserPreferences.model_validate(merged_pref_fields)
        current_prefs.update(merged_pref_fields)
    profile_changed = False
    if "company" in data and data["company"] is not None:
        current_prefs["company"] = data["company"].strip()
        profile_changed = True
    if "occupation" in data and data["occupation"] is not None:
        current_prefs["occupation"] = data["occupation"].strip()
        profile_changed = True
    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if not name:
            raise HTTPException(status_code=422, detail="昵称不能为空")
        user.name = name
        profile_changed = True
    if "department" in data and data["department"] is not None:
        department = data["department"].strip()
        if not department:
            raise HTTPException(status_code=422, detail="部门不能为空")
        user.department = department
    if "avatar" in data and data["avatar"] is not None:
        try:
            user.avatar = _validate_avatar_value(data["avatar"])
            profile_changed = True
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if profile_changed:
        current_prefs["profile_updated_at"] = f"{_utcnow().isoformat()}Z"
    if prefs is not None or profile_changed:
        user.preferences = current_prefs
    db.commit()
    db.refresh(user)
    return user_to_read(user)
