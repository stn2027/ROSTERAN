import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from .config import settings

ALGO = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, token_version: int, imp: tuple[int, int] | None = None) -> str:
    """imp = (id superadmin, token_version superadmin) saat superadmin masuk sebagai user lain."""
    now = datetime.now(timezone.utc)
    hours = min(settings.token_hours, 2) if imp else settings.token_hours
    payload = {"sub": str(user_id), "tv": token_version, "iat": now, "exp": now + timedelta(hours=hours)}
    if imp:
        payload["imp"], payload["itv"] = imp
    return jwt.encode(payload, settings.secret_key, algorithm=ALGO)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None


def _fernet() -> Fernet:
    if not settings.encryption_key:
        raise RuntimeError("ENCRYPTION_KEY belum diset")
    return Fernet(settings.encryption_key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as e:
        raise RuntimeError("Gagal membuka Comm Key: ENCRYPTION_KEY tidak cocok") from e


class LoginLimiter:
    """In-memory limiter: max N failures per key within a window."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 300):
        self.max = max_failures
        self.window = window_seconds
        self.fails: dict[str, deque] = defaultdict(deque)

    def _trim(self, key: str) -> deque:
        q = self.fails[key]
        cutoff = time.monotonic() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        return len(self._trim(key)) >= self.max

    def fail(self, key: str) -> None:
        self._trim(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        self.fails.pop(key, None)


login_limiter = LoginLimiter()


def _bio_fernet() -> Fernet:
    if not settings.biometric_key:
        raise RuntimeError("BIOMETRIC_KEY belum diset")
    return Fernet(settings.biometric_key.encode())


def encrypt_biometric(data: bytes) -> bytes:
    return _bio_fernet().encrypt(data)


def decrypt_biometric(token: bytes) -> bytes:
    try:
        return _bio_fernet().decrypt(token)
    except InvalidToken as e:
        raise RuntimeError("Gagal membuka data jari: BIOMETRIC_KEY tidak cocok") from e
