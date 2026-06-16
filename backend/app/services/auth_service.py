# backend/app/services/auth_service.py

import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.database import get_db
from app.models.user import User

# ── Password Hashing ──────────────────────────────────────────────────────────
# bcrypt is the industry standard for password hashing.
# It is intentionally slow to make brute-force attacks expensive.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── JWT Bearer Token Extractor ────────────────────────────────────────────────
# This reads the "Authorization: Bearer <token>" header from requests
bearer_scheme = HTTPBearer()


def hash_password(plain_password: str) -> str:
    """Convert plain text password → bcrypt hash. Never store plain passwords."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check if a plain password matches a stored hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: uuid.UUID, email: str) -> str:
    """
    Create a signed JWT token containing user identity.

    JWT structure:
      header.payload.signature

    Payload contains:
      sub  = subject (user_id) — standard JWT claim
      email = user's email
      exp  = expiry timestamp — token is invalid after this
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {
        "sub": str(user_id),   # "sub" is the standard JWT subject claim
        "email": email,
        "exp": expire,
    }
    # Sign the token with our secret key — only we can verify it
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict:
    """
    Decode and verify a JWT token.
    Raises HTTPException if token is invalid or expired.
    """
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm]
        )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    FastAPI dependency — extracts and validates the JWT token,
    then loads and returns the User from the database.

    Usage in any route:
        async def my_route(current_user: User = Depends(get_current_user)):
            ...

    This is called a "dependency injection" pattern.
    FastAPI runs this automatically before the route handler.
    """
    # Step 1: decode token → get user_id
    payload = decode_token(credentials.credentials)
    user_id = payload.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim"
        )

    # Step 2: load user from DB
    result = await db.execute(
        select(User).where(User.id == uuid.UUID(user_id))
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled"
        )

    return user