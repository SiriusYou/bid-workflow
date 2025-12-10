"""
JWT Authentication Middleware.

Provides JWT token creation, validation, and FastAPI dependency injection
for route authentication. Implements OAuth2 password bearer flow.

Configuration:
- SECRET_KEY: JWT signing secret from environment
- ALGORITHM: Token signing algorithm (HS256)
- ACCESS_TOKEN_EXPIRE_MINUTES: Token expiration time

Security:
- Tokens are signed with HS256 algorithm
- Passwords are hashed with bcrypt (Passlib)
- Token expiration is enforced
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, UUID4

from ..config import settings


# Password hashing context (bcrypt)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 password bearer for token extraction
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


class TokenData(BaseModel):
    """JWT token payload data."""
    user_id: UUID4
    username: str
    role: str


class Token(BaseModel):
    """JWT access token response."""
    access_token: str
    token_type: str = "bearer"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify password against hash.

    Args:
        plain_password: User-provided password
        hashed_password: Stored password hash

    Returns:
        True if password matches, False otherwise
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """
    Hash password for storage.

    Args:
        password: Plain text password

    Returns:
        Bcrypt password hash
    """
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create JWT access token.

    Args:
        data: Token payload (user_id, username, role)
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string

    Example:
        token = create_access_token(
            data={"sub": str(user.id), "username": user.username, "role": user.role}
        )
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.access_token_expire_minutes
        )

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


async def get_current_user(token: str = Depends(oauth2_scheme)) -> TokenData:
    """
    Dependency injection for authenticated routes.

    Extracts and validates JWT token from Authorization header.
    Raises HTTP 401 if token is invalid or expired.

    Args:
        token: JWT token from Authorization header (via oauth2_scheme)

    Returns:
        TokenData with user_id, username, and role

    Raises:
        HTTPException: 401 Unauthorized if token invalid

    Usage:
        @router.get("/protected")
        async def protected_route(
            current_user: TokenData = Depends(get_current_user)
        ):
            return {"user_id": current_user.user_id}
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id: str = payload.get("sub")
        username: str = payload.get("username")
        role: str = payload.get("role")

        if user_id is None or username is None or role is None:
            raise credentials_exception

        token_data = TokenData(user_id=user_id, username=username, role=role)

    except JWTError:
        raise credentials_exception

    return token_data


async def get_current_active_user(
    current_user: TokenData = Depends(get_current_user)
) -> TokenData:
    """
    Dependency for routes requiring active authenticated user.

    Can be extended to check user.is_active flag from database.
    Currently passes through get_current_user validation.

    Args:
        current_user: Validated token data from get_current_user

    Returns:
        TokenData for active user

    Usage:
        @router.get("/me")
        async def read_users_me(
            current_user: TokenData = Depends(get_current_active_user)
        ):
            return current_user
    """
    # Future enhancement: Query database to verify user is active
    # if not user.is_active:
    #     raise HTTPException(status_code=400, detail="Inactive user")
    return current_user
