"""API routes for Hermes orchestrator."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devbridge.async_database import get_async_session
from devbridge.auth import check_project_access, require_user, verify_api_key
from devbridge.models import Project, ProjectMembership, User, UserRole
from devbridge.orchestrator import HermesOrchestrator, create_orchestrator_from_config

orchestrator_router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])


class OrchestrateRequest(BaseModel):
    """Request to orchestrate a user request."""
    project_name: str
    project_description: str | None = None
    user_request: str


class OrchestrateResponse(BaseModel):
    """Response from orchestration initiation."""
    project_id: int
    project_name: str
    task_ids: list[int]
    message: str


@orchestrator_router.post("/orchestrate", status_code=status.HTTP_202_ACCEPTED)
async def orchestrate_request(
    request: OrchestrateRequest,
    session: AsyncSession = Depends(get_async_session),
    user: User = Depends(require_user),
) -> dict[str, Any]:
    """Submit a user request for orchestration.
    
    This will:
    1. Create or find the project
    2. Decompose the request into tasks
    3. Create tasks and queue initial executions
    4. Return task IDs for tracking
    
    The actual execution is handled by the background worker.
    """
    # Verify user has permission to create/access the project
    from devbridge.auth import check_project_access
    from devbridge.models import Project
    
    # Check if project exists
    stmt = select(Project).where(Project.name == request.project_name)
    result = await session.execute(stmt)
    project = result.scalar_one_or_none()
    
    if project:
        # Project exists, check access
        await check_project_access(project.id, api_key=Depends(verify_api_key), session=session, user=user)
    else:
        # New project - user will be added as ADMIN
        pass
    
    orchestrator = await create_orchestrator_from_config(session)
    
    # Decompose the request
    decomposition = await orchestrator.decompose_request(
        user_request=request.user_request,
        project_context={"name": request.project_name},
    )
    
    # Create project and tasks
    project, tasks = await orchestrator.create_project_and_tasks(
        session=session,
        project_name=request.project_name,
        project_description=request.project_description,
        subtasks=decomposition.subtasks,
    )
    
    # Add user as ADMIN if new project
    if not any(m.user_id == user.id for m in project.memberships):
        membership = ProjectMembership(
            project_id=project.id,
            user_id=user.id,
            role=UserRole.ADMIN,
        )
        session.add(membership)
        await session.commit()
        await session.refresh(project)
    
    task_ids = [task.id for task in tasks]
    
    return {
        "project_id": project.id,
        "project_name": project.name,
        "task_ids": task_ids,
        "message": f"Orchestration started for {len(tasks)} task(s). Worker will process executions.",
    }


@orchestrator_router.get("/projects/{project_id}/status")
async def get_orchestration_status(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
    project: Project = Depends(check_project_access),
) -> dict[str, Any]:
    """Get status of all tasks in an orchestration project."""
    from sqlalchemy.orm import selectinload
    from devbridge.models import Task, TaskStatus

    # Project access verified by check_project_access dependency
    project = await session.get(
        Project,
        project_id,
        options=[
            selectinload(Project.tasks).selectinload(Task.executions)
        ],
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    tasks_status = []
    for task in project.tasks:
        latest_execution = None
        if task.executions:
            latest_execution = max(task.executions, key=lambda e: e.created_at)
        
        tasks_status.append({
            "task_id": task.id,
            "title": task.title,
            "status": task.status.value,
            "latest_stage": latest_execution.stage.value if latest_execution else None,
            "latest_status": latest_execution.status.value if latest_execution else None,
        })
    
    # Overall status
    all_completed = all(t["status"] == TaskStatus.COMPLETED.value for t in tasks_status)
    any_failed = any(t["status"] == TaskStatus.FAILED.value for t in tasks_status)
    any_human_attention = any(t["status"] == TaskStatus.HUMAN_ATTENTION.value for t in tasks_status)
    any_in_progress = any(t["status"] == TaskStatus.IN_PROGRESS.value for t in tasks_status)
    
    if all_completed:
        overall = "completed"
    elif any_human_attention:
        overall = "human_attention"
    elif any_failed:
        overall = "failed"
    elif any_in_progress:
        overall = "in_progress"
    else:
        overall = "pending"
    
    return {
        "project_id": project.id,
        "project_name": project.name,
        "overall_status": overall,
        "tasks": tasks_status,
    }