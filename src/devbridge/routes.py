"""API routes for task management."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from devbridge.async_database import get_async_session
from devbridge.auth import _check_project_access_impl, check_project_access, require_user, verify_api_key
from devbridge.models import ApiKey, Execution, ExecutionLog, ExecutionStage, ExecutionStatus, Project, ProjectMembership, Task, TaskStatus, User, UserRole


async def get_task_project_id(task_id: int, session: AsyncSession) -> int | None:
    """Get the project_id for a task."""
    from sqlalchemy import select
    result = await session.execute(select(Task.project_id).where(Task.id == task_id))
    return result.scalar_one_or_none()


async def get_execution_project_id(execution_id: int, session: AsyncSession) -> int | None:
    """Get the project_id for an execution via its task."""
    from sqlalchemy import select
    result = await session.execute(
        select(Task.project_id).join(Execution).where(Execution.id == execution_id)
    )
    return result.scalar_one_or_none()


# Remove the custom dependencies, use check_project_access directly in endpoints
# async def verify_task_project_access(...)
# async def verify_execution_project_access(...)


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None
    github_repo_url: str | None = None
    default_branch: str = "main"


class TaskCreate(BaseModel):
    title: str
    description: str | None = None
    priority: int = 0


router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    session: AsyncSession = Depends(get_async_session),
    user: User = Depends(require_user),
) -> dict[str, Any]:
    """Create a new project.
    
    Only authenticated users can create projects. The user becomes an ADMIN member of the project.
    """
    project = Project(
        name=project_data.name,
        description=project_data.description,
        github_repo_url=project_data.github_repo_url,
        default_branch=project_data.default_branch,
    )
    session.add(project)
    await session.flush()
    
    # Add the creator as ADMIN member
    membership = ProjectMembership(
        project_id=project.id,
        user_id=user.id,
        role=UserRole.ADMIN,
    )
    session.add(membership)
    await session.commit()
    await session.refresh(project)

    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "github_repo_url": project.github_repo_url,
        "default_branch": project.default_branch,
        "is_archived": project.is_archived,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


@router.post("/{project_id}/tasks", status_code=status.HTTP_202_ACCEPTED)
async def create_task(
    project_id: int,
    task_data: TaskCreate,
    session: AsyncSession = Depends(get_async_session),
    project: Project = Depends(check_project_access),
) -> dict[str, Any]:
    """Create a task and queue its first execution.

    Returns 202 Accepted with task and execution details.
    """
    # Project access verified by check_project_access dependency
    # Create task
    task = Task(
        project_id=project_id,
        title=task_data.title,
        description=task_data.description,
        priority=task_data.priority,
        status=TaskStatus.PENDING,
    )
    session.add(task)
    await session.flush()  # Get task.id

    # Create first execution (planning stage)
    execution = Execution(
        task_id=task.id,
        status=ExecutionStatus.QUEUED,
        stage=ExecutionStage.PLANNING,
        attempt_number=1,
    )
    session.add(execution)
    await session.commit()

    # Refresh to get IDs
    await session.refresh(task)
    await session.refresh(execution)

    return {
        "task": {
            "id": task.id,
            "project_id": task.project_id,
            "title": task.title,
            "description": task.description,
            "status": task.status.value,
            "priority": task.priority,
            "created_at": task.created_at.isoformat(),
        },
        "execution": {
            "id": execution.id,
            "task_id": execution.task_id,
            "status": execution.status.value,
            "stage": execution.stage.value,
            "attempt_number": execution.attempt_number,
            "created_at": execution.created_at.isoformat(),
        },
    }


# Task status router
task_router = APIRouter(prefix="/tasks", tags=["tasks"])


@task_router.get("/{task_id}")
async def get_task(
    task_id: int,
    session: AsyncSession = Depends(get_async_session),
    api_key: ApiKey = Depends(verify_api_key),
) -> dict[str, Any]:
    """Get task status, latest stage, and summary."""
    task = await session.get(
        Task,
        task_id,
        options=[
            selectinload(Task.executions).selectinload(Execution.logs),
            selectinload(Task.project),
        ],
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Verify project access
    user = None
    if api_key.owner_id:
        from sqlalchemy import select
        from devbridge.models import User
        stmt = select(User).where(User.id == api_key.owner_id, User.is_active == True)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
    await _check_project_access_impl(task.project_id, api_key, user, session)

    # Get latest execution
    latest_execution = None
    if task.executions:
        latest_execution = max(task.executions, key=lambda e: e.created_at)

    return {
        "id": task.id,
        "project_id": task.project_id,
        "project_name": task.project.name if task.project else None,
        "title": task.title,
        "description": task.description,
        "status": task.status.value,
        "priority": task.priority,
        "latest_stage": latest_execution.stage.value if latest_execution else None,
        "latest_status": latest_execution.status.value if latest_execution else None,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


@task_router.get("/{task_id}/executions")
async def get_task_executions(
    task_id: int,
    session: AsyncSession = Depends(get_async_session),
    api_key: ApiKey = Depends(verify_api_key),
) -> dict[str, Any]:
    """Get all executions for a task with stage attempts and results."""
    task = await session.get(
        Task,
        task_id,
        options=[selectinload(Task.executions).selectinload(Execution.logs)],
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Verify project access
    user = None
    if api_key.owner_id:
        from sqlalchemy import select
        from devbridge.models import User
        stmt = select(User).where(User.id == api_key.owner_id, User.is_active == True)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
    await _check_project_access_impl(task.project_id, api_key, user, session)

    executions = []
    for execution in sorted(task.executions, key=lambda e: e.created_at):
        executions.append({
            "id": execution.id,
            "task_id": execution.task_id,
            "status": execution.status.value,
            "stage": execution.stage.value,
            "attempt_number": execution.attempt_number,
            "worker_identity": execution.worker_identity,
            "started_at": execution.started_at.isoformat() if execution.started_at else None,
            "finished_at": execution.finished_at.isoformat() if execution.finished_at else None,
            "error_summary": execution.error_summary,
            "result": execution.result,
            "artifacts": execution.artifacts,
            "logs": [
                {
                    "id": log.id,
                    "level": log.level.value,
                    "message": log.message,
                    "created_at": log.created_at.isoformat(),
                }
                for log in sorted(execution.logs, key=lambda l: l.created_at)
            ],
            "created_at": execution.created_at.isoformat(),
            "updated_at": execution.updated_at.isoformat(),
        })

    return {
        "task_id": task_id,
        "executions": executions,
    }


# Execution logs router
execution_router = APIRouter(prefix="/executions", tags=["executions"])


@execution_router.get("/{execution_id}/logs")
async def get_execution_logs(
    execution_id: int,
    cursor: int | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    api_key: ApiKey = Depends(verify_api_key),
) -> dict[str, Any]:
    """Get ordered progress events for an execution with cursor pagination."""
    from sqlalchemy.orm import selectinload
    execution = await session.get(
        Execution,
        execution_id,
        options=[selectinload(Execution.task).selectinload(Task.project)],
    )
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")
    
    # Verify project access via the execution's task
    user = None
    if api_key.owner_id:
        from sqlalchemy import select
        from devbridge.models import User
        stmt = select(User).where(User.id == api_key.owner_id, User.is_active == True)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
    await _check_project_access_impl(execution.task.project_id, api_key, user, session)

    from sqlalchemy import select as sa_select
    from devbridge.models import ExecutionLog

    query = (
        sa_select(ExecutionLog)
        .where(ExecutionLog.execution_id == execution_id)
        .order_by(ExecutionLog.created_at)
    )

    if cursor is not None:
        query = query.where(ExecutionLog.id > cursor)

    query = query.limit(limit + 1)  # Fetch one extra to check if there's more
    result = await session.execute(query)
    logs = result.scalars().all()

    has_more = len(logs) > limit
    if has_more:
        logs = logs[:limit]

    next_cursor = logs[-1].id if logs else None

    return {
        "execution_id": execution_id,
        "logs": [
            {
                "id": log.id,
                "level": log.level.value,
                "message": log.message,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


@task_router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: int,
    session: AsyncSession = Depends(get_async_session),
    api_key: ApiKey = Depends(verify_api_key),
) -> dict[str, Any]:
    """Request cancellation of a task."""
    task = await session.get(
        Task,
        task_id,
        options=[selectinload(Task.executions)],
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Verify project access
    user = None
    if api_key.owner_id:
        from sqlalchemy import select
        from devbridge.models import User
        stmt = select(User).where(User.id == api_key.owner_id, User.is_active == True)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
    await _check_project_access_impl(task.project_id, api_key, user, session)

    # Find running/queued executions and mark as cancelled
    cancelled_count = 0
    for execution in task.executions:
        if execution.status in (ExecutionStatus.QUEUED, ExecutionStatus.RUNNING):
            execution.status = ExecutionStatus.CANCELLED
            execution.finished_at = datetime.now(timezone.utc)
            cancelled_count += 1

    task.status = TaskStatus.CANCELLED
    await session.commit()

    return {
        "task_id": task_id,
        "status": "cancelled",
        "executions_cancelled": cancelled_count,
    }