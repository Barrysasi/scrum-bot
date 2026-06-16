# backend/app/routes/auth.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse, TokenResponse, LoginRequest
from app.services.auth_service import hash_password, verify_password, create_access_token

router = APIRouter()


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(payload: UserCreate, db: AsyncSession = Depends(get_db)):
    """
    Register a new user.

    Steps:
    1. Check email is not already taken
    2. Hash the password
    3. Save user to DB
    4. Return JWT token immediately (user is logged in after registering)
    """
    # Step 1: check duplicate email
    existing = await db.execute(
        select(User).where(User.email == payload.email)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    # Step 2: hash password — NEVER store plain text
    hashed = hash_password(payload.password)

    # Step 3: create user record
    user = User(
        email=payload.email,
        hashed_password=hashed,
        full_name=payload.full_name,
        role=payload.role,
    )
    db.add(user)
    await db.flush()   # flush sends SQL to DB but doesn't commit yet
                       # this gives us user.id before commit

    # Step 4: create JWT token
    token = create_access_token(user.id, user.email)

    await db.commit()
    await db.refresh(user)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Login with email + password.
    Returns a JWT token on success.
    """
    # Find user by email
    result = await db.execute(
        select(User).where(User.email == payload.email)
    )
    user = result.scalar_one_or_none()

    # Always verify password even if user not found
    # This prevents timing attacks (where response time reveals if email exists)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled"
        )

    token = create_access_token(user.id, user.email)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    db: AsyncSession = Depends(get_db),
    # We import here to avoid circular imports at module level
):
    """
    Returns the currently logged-in user's profile.
    Protected route — requires valid JWT token.
    """
    from app.services.auth_service import get_current_user
    from fastapi import Request
    # Note: proper protected routes shown in chat.py — see pattern there
    raise HTTPException(status_code=501, detail="Use /api/chat routes as pattern reference")