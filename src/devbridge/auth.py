"""Authentication and authorization utilities."""

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devbridge.async_database import get_async_session
from devbridge.models import ApiKey, Project, ProjectMembership, User, UserRole, WorkerIdentity


def hash_api_key(key: str) -> str:
    """Hash an API key using SHA-256."""
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key.
    
    Returns:
        tuple of (full_key, prefix, key_hash)
    """
    # Generate a secure random key
    random_part = secrets.token_urlsafe(32)
    full_key = f"buhat_{random_part}"
    prefix = full_key[:12]  # e.g., "buhat_abc123"
    key_hash = hash_api_key(full_key)
    return full_key, prefix, key_hash


async def verify_api_key(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    session: AsyncSession = Depends(get_async_session),
) -> ApiKey:
    """Verify API key from Authorization header or X-API-Key header.
    
    Accepts:
    - Authorization: Bearer <key>
    - X-API-Key: <key>
    """
    api_key = None
    
    if authorization and authorization.startswith("Bearer "):
        api_key = authorization[7:]  # Remove "Bearer "
    elif x_api_key:
        api_key = x_api_key
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Use Authorization: Bearer <key> or X-API-Key header.",
        )
    
    key_hash = hash_api_key(api_key)
    
    stmt = select(ApiKey).where(
        ApiKey.key_hash == key_hash,
        ApiKey.is_active == True,
    )
    result = await session.execute(stmt)
    api_key_obj = result.scalar_one_or_none()
    
    if not api_key_obj:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
        )
    
    # Check expiration
    if api_key_obj.expires_at and api_key_obj.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has expired",
        )
    
    # Update last used timestamp
    api_key_obj.last_used_at = datetime.now(timezone.utc)
    await session.commit()
    
    return api_key_obj


async def get_current_user(
    api_key: ApiKey = Depends(verify_api_key),
    session: AsyncSession = Depends(get_async_session),
) -> User | None:
    """Get the user associated with the API key, if any."""
    if api_key.owner_id:
        stmt = select(User).where(User.id == api_key.owner_id, User.is_active == True)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()
    return None


async def require_user(
    user: User | None = Depends(get_current_user),
) -> User:
    """Require an authenticated user (not just an API key)."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. API key must be associated with a user.",
        )
    return user


async def verify_worker_identity(
    x_worker_id: Annotated[str | None, Header(alias="X-Worker-ID")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    session: AsyncSession = Depends(get_async_session),
) -> WorkerIdentity | None:
    """Verify worker identity from X-Worker-ID header or API key."""
    worker_id = x_worker_id
    
    if not worker_id and authorization and authorization.startswith("Bearer "):
        # Try to find worker by API key
        api_key = authorization[7:]
        key_hash = hash_api_key(api_key)
        stmt = select(WorkerIdentity).join(ApiKey).where(
            ApiKey.key_hash == key_hash,
            WorkerIdentity.is_active == True,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()
    
    if worker_id:
        stmt = select(WorkerIdentity).where(
            WorkerIdentity.worker_id == worker_id,
            WorkerIdentity.is_active == True,
        )
        result = await session.execute(stmt)
        worker = result.scalar_one_or_none()
        if worker:
            worker.last_seen_at = datetime.now(timezone.utc)
            await session.commit()
        return worker
    
    return None


async def require_worker(
    worker: WorkerIdentity | None = Depends(verify_worker_identity),
) -> WorkerIdentity:
    """Require a verified worker identity."""
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Worker identity required. Provide X-Worker-ID header or valid worker API key.",
        )
    return worker


async def check_project_access(
    project_id: int,
    api_key: ApiKey = Depends(verify_api_key),
    user: User | None = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Project:
    """Check if the authenticated user/key has access to a project."""
    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    
    # Superusers have access to everything
    if user and user.is_superuser:
        return project
    
    # Check project membership
    if user:
        stmt = select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user.id,
        )
        result = await session.execute(stmt)
        membership = result.scalar_one_or_none()
        if membership:
            return project
    
    # API key owner check
    if api_key.owner_id:
        stmt = select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == api_key.owner_id,
        )
        result = await session.execute(stmt)
        membership = result.scalar_one_or_none()
        if membership:
            return project
    
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied to this project",
    )


async def require_project_role(
    required_roles: list[UserRole],
    project_id: int,
    user: User = Depends(require_user),
    session: AsyncSession = Depends(get_async_session),
) -> ProjectMembership:
    """Require a specific role on a project."""
    stmt = select(ProjectMembership).where(
        ProjectMembership.project_id == project_id,
        ProjectMembership.user_id == user.id,
    )
    result = await session.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of this project",
        )
    
    if membership.role not in required_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions. Required: {[r.value for r in required_roles]}",
        )
    
    return membership