"""WebSocket connection helpers (M5, 2026-07-26).

Extracted from the two websocket handlers so the shared auth / user-resolution
logic lives in one place. The underlying pub-sub still goes through
``runtime_scheduler`` — this module only encapsulates the duplicated bits so
the handlers stay focused on their transport loop.
"""

from __future__ import annotations

from app.database import SessionLocal
from app.domain import hash_token
from app.models import AuthToken, User
from app.shared import _utcnow


def authenticate_ws(token: str | None) -> User | None:
    """Resolve the authenticated user for a websocket connection.

    Mirrors the inline auth block that previously lived in both handlers:
    returns ``None`` when the token is missing/expired so the caller can close
    the socket with a 4401.
    """
    with SessionLocal() as db:
        # 与 HTTP 侧一致：库里存的是 token 的 SHA-256 指纹
        stored = db.get(AuthToken, hash_token(token)) if token else None
        # 与 HTTP 侧 get_current_user 保持一致：expires_at 为空视为无效凭据，
        # 直接比较 None 与 datetime 会抛 TypeError 导致连接 500。
        if stored is not None and stored.expires_at is None:
            return None
        if stored and stored.expires_at >= _utcnow():
            return db.get(User, stored.user_id)
    return None
