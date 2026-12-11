"""Tests for task creation and status endpoints."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_task(async_client: AsyncClient) -> None:
    """Test creating a task via POST /projects/{project_id}/tasks."""
    # First create a project
    project_response = await async_client.post(
        "/projects/",
        json={"name": "Test Project", "description": "A test project"},
    )
    assert project_response.status_code == 201
    project = project_response.json()

    # Create a task
    response = await async_client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Test Task", "description": "A test task", "priority": 5},
    )
    assert response.status_code == 202
    data = response.json()

    assert "task" in data
    assert "execution" in data

    task = data["task"]
    assert task["title"] == "Test Task"
    assert task["description"] == "A test task"
    assert task["priority"] == 5
    assert task["status"] == "pending"
    assert task["project_id"] == project["id"]

    execution = data["execution"]
    assert execution["task_id"] == task["id"]
    assert execution["status"] == "queued"
    assert execution["stage"] == "planning"
    assert execution["attempt_number"] == 1


@pytest.mark.asyncio
async def test_create_task_project_not_found(async_client: AsyncClient) -> None:
    """Test creating a task with non-existent project returns 404."""
    response = await async_client.post(
        "/projects/99999/tasks",
        json={"title": "Test Task"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_task(async_client: AsyncClient) -> None:
    """Test getting task status via GET /tasks/{task_id}."""
    # Create project and task
    project_response = await async_client.post(
        "/projects/",
        json={"name": "Test Project"},
    )
    project = project_response.json()

    task_response = await async_client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Test Task", "description": "Task description"},
    )
    task_data = task_response.json()
    task_id = task_data["task"]["id"]

    # Get task status
    response = await async_client.get(f"/tasks/{task_id}")
    assert response.status_code == 200
    task = response.json()

    assert task["id"] == task_id
    assert task["title"] == "Test Task"
    assert task["description"] == "Task description"
    assert task["status"] == "pending"
    assert task["project_id"] == project["id"]
    assert task["project_name"] == "Test Project"
    assert task["latest_stage"] == "planning"
    assert task["latest_status"] == "queued"


@pytest.mark.asyncio
async def test_get_task_not_found(async_client: AsyncClient) -> None:
    """Test getting non-existent task returns 404."""
    response = await async_client.get("/tasks/99999")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_task_executions(async_client: AsyncClient) -> None:
    """Test getting task executions via GET /tasks/{task_id}/executions."""
    # Create project and task
    project_response = await async_client.post("/projects/", json={"name": "Test Project"})
    project = project_response.json()

    task_response = await async_client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Test Task"},
    )
    task_data = task_response.json()
    task_id = task_data["task"]["id"]

    # Get executions
    response = await async_client.get(f"/tasks/{task_id}/executions")
    assert response.status_code == 200
    data = response.json()

    assert data["task_id"] == task_id
    assert len(data["executions"]) == 1

    execution = data["executions"][0]
    assert execution["task_id"] == task_id
    assert execution["status"] == "queued"
    assert execution["stage"] == "planning"
    assert execution["attempt_number"] == 1
    assert execution["worker_identity"] is None
    assert "logs" in execution


@pytest.mark.asyncio
async def test_get_execution_logs(async_client: AsyncClient) -> None:
    """Test getting execution logs via GET /executions/{execution_id}/logs."""
    # Create project and task
    project_response = await async_client.post("/projects/", json={"name": "Test Project"})
    project = project_response.json()

    task_response = await async_client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Test Task"},
    )
    task_data = task_response.json()
    execution_id = task_data["execution"]["id"]

    # Get logs
    response = await async_client.get(f"/executions/{execution_id}/logs")
    assert response.status_code == 200
    data = response.json()

    assert data["execution_id"] == execution_id
    assert "logs" in data
    assert "next_cursor" in data
    assert "has_more" in data


@pytest.mark.asyncio
async def test_cancel_task(async_client: AsyncClient) -> None:
    """Test cancelling a task via POST /tasks/{task_id}/cancel."""
    # Create project and task
    project_response = await async_client.post("/projects/", json={"name": "Test Project"})
    project = project_response.json()

    task_response = await async_client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Test Task"},
    )
    task_data = task_response.json()
    task_id = task_data["task"]["id"]

    # Cancel task
    response = await async_client.post(f"/tasks/{task_id}/cancel")
    assert response.status_code == 200
    data = response.json()

    assert data["task_id"] == task_id
    assert data["status"] == "cancelled"
    assert data["executions_cancelled"] == 1

    # Verify task is cancelled
    get_response = await async_client.get(f"/tasks/{task_id}")
    assert get_response.json()["status"] == "cancelled"


# Need to add project creation endpoint first
@pytest.mark.asyncio
async def test_project_creation(async_client: AsyncClient) -> None:
    """Test creating a project."""
    response = await async_client.post(
        "/projects/",
        json={"name": "Test Project", "description": "A test project"},
    )
    assert response.status_code == 201
    project = response.json()

    assert "id" in project
    assert project["name"] == "Test Project"
    assert project["description"] == "A test project"
    assert "created_at" in project