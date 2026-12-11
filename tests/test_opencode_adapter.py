"""Tests for the OpenCode agent adapter (integration tests).

These tests require OpenCode CLI to be installed and authenticated.
Run with: pytest tests/test_opencode_adapter.py -v -k "not slow" for quick tests
Run with: pytest tests/test_opencode_adapter.py -v for full integration tests
"""

import os
import pytest
import tempfile
from pathlib import Path

from devbridge.adapters.opencode import OpenCodeAdapter


# Skip all tests if OpenCode is not available
pytestmark = pytest.mark.skipif(
    not shutil.which("opencode"),
    reason="OpenCode CLI not installed",
)

import shutil


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_initialization() -> None:
    """Test that OpenCode adapter can be initialized."""
    adapter = OpenCodeAdapter()
    assert adapter._opencode_path is not None
    assert "opencode" in adapter._opencode_path


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_planning() -> None:
    """Test OpenCode adapter planning stage."""
    adapter = OpenCodeAdapter(timeout=120.0)
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="planning",
            task_context={
                "task_id": 1,
                "title": "Create a simple calculator module",
                "description": "Create a Python module with basic arithmetic operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=120,
            correlation_id="test-opencode-planning",
        )

        assert result.success is True
        assert result.stage == "planning"
        assert result.artifacts is not None
        assert "plan_path" in result.artifacts

        # Verify plan file was created and has expected structure
        plan_path = Path(result.artifacts["plan_path"])
        assert plan_path.exists()
        import json
        plan = json.loads(plan_path.read_text())
        assert "steps" in plan
        assert "files_to_create" in plan
        assert "test_plan" in plan


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_implementing() -> None:
    """Test OpenCode adapter implementing stage."""
    adapter = OpenCodeAdapter(timeout=180.0)
    with tempfile.TemporaryDirectory() as workspace:
        # First create a plan
        plan = {
            "task_id": 2,
            "title": "Create a simple calculator module",
            "steps": [
                "Create calculator.py with add, subtract, multiply, divide functions",
                "Add type hints and docstrings",
            ],
            "files_to_create": ["calculator.py"],
            "files_to_modify": [],
            "test_plan": ["Test each operation", "Test division by zero"],
            "estimated_effort": "low",
        }
        plan_path = Path(workspace) / "plan.json"
        plan_path.write_text(json.dumps(plan))

        result = await adapter.run(
            stage="implementing",
            task_context={
                "task_id": 2,
                "title": "Create a simple calculator module",
                "description": "Create a Python module with basic arithmetic operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=180,
            correlation_id="test-opencode-implementing",
        )

        assert result.success is True
        assert result.stage == "implementing"
        assert result.artifacts is not None
        assert "implementation_path" in result.artifacts

        # Verify implementation file was created
        impl_path = Path(result.artifacts["implementation_path"])
        assert impl_path.exists()

        # Check that calculator.py was created
        calc_file = Path(workspace) / "calculator.py"
        assert calc_file.exists()
        content = calc_file.read_text()
        assert "def add" in content
        assert "def subtract" in content
        assert "def multiply" in content
        assert "def divide" in content


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_reviewing() -> None:
    """Test OpenCode adapter reviewing stage."""
    adapter = OpenCodeAdapter(timeout=120.0)
    with tempfile.TemporaryDirectory() as workspace:
        # Create a simple implementation to review
        impl = {
            "task_id": 3,
            "files_created": ["calculator.py"],
            "files_modified": [],
            "summary": "Created calculator module with basic operations",
        }
        impl_path = Path(workspace) / "implementation.json"
        impl_path.write_text(json.dumps(impl))

        # Create the calculator.py file
        calc_file = Path(workspace) / "calculator.py"
        calc_file.write_text("""
def add(a: float, b: float) -> float:
    return a + b

def subtract(a: float, b: float) -> float:
    return a - b

def multiply(a: float, b: float) -> float:
    return a * b

def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b
""")

        result = await adapter.run(
            stage="reviewing",
            task_context={
                "task_id": 3,
                "title": "Create a simple calculator module",
                "description": "Create a Python module with basic arithmetic operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=120,
            correlation_id="test-opencode-reviewing",
        )

        assert result.success is True
        assert result.stage == "reviewing"
        assert result.artifacts is not None
        assert "review_path" in result.artifacts
        assert "approved" in result.artifacts

        # Verify review file was created
        review_path = Path(result.artifacts["review_path"])
        assert review_path.exists()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_correcting() -> None:
    """Test OpenCode adapter correcting stage."""
    adapter = OpenCodeAdapter(timeout=120.0)
    with tempfile.TemporaryDirectory() as workspace:
        # Create a review requesting corrections
        review = {
            "approved": False,
            "corrections_needed": ["Add type hints to all functions", "Add docstrings"],
            "comments": "Code needs type hints and docstrings",
            "task_id": 4,
        }
        review_path = Path(workspace) / "review.json"
        review_path.write_text(json.dumps(review))

        # Create implementation file without type hints
        calc_file = Path(workspace) / "calculator.py"
        calc_file.write_text("""
def add(a, b):
    return a + b

def subtract(a, b):
    return a - b
""")

        # Create implementation.json
        impl = {
            "task_id": 4,
            "files_created": ["calculator.py"],
            "summary": "Basic calculator without type hints",
        }
        Path(workspace, "implementation.json").write_text(json.dumps(impl))

        result = await adapter.run(
            stage="correcting",
            task_context={
                "task_id": 4,
                "title": "Create a simple calculator module",
                "description": "Create a Python module with basic arithmetic operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=120,
            correlation_id="test-opencode-correcting",
        )

        assert result.success is True
        assert result.stage == "correcting"
        assert result.artifacts is not None
        assert "corrections_path" in result.artifacts

        # Verify corrections file was created
        corr_path = Path(result.artifacts["corrections_path"])
        assert corr_path.exists()

        # Check that calculator.py was updated with type hints
        updated_content = calc_file.read_text()
        assert "float" in updated_content or "int" in updated_content


@pytest.mark.asyncio
@pytest.mark.integration
async def test_opencode_adapter_full_cycle() -> None:
    """Test a full planning -> implementing -> reviewing cycle."""
    adapter = OpenCodeAdapter(timeout=180.0)
    with tempfile.TemporaryDirectory() as workspace:
        # Planning
        plan_result = await adapter.run(
            stage="planning",
            task_context={
                "task_id": 5,
                "title": "Create a simple TODO list class",
                "description": "Create a Python class for managing a TODO list with add, remove, list operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=120,
            correlation_id="test-opencode-cycle-plan",
        )
        assert plan_result.success is True

        # Implementing
        impl_result = await adapter.run(
            stage="implementing",
            task_context={
                "task_id": 5,
                "title": "Create a simple TODO list class",
                "description": "Create a Python class for managing a TODO list with add, remove, list operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=180,
            correlation_id="test-opencode-cycle-impl",
        )
        assert impl_result.success is True

        # Check that todo.py was created
        todo_file = Path(workspace) / "todo.py"
        assert todo_file.exists()

        # Reviewing
        review_result = await adapter.run(
            stage="reviewing",
            task_context={
                "task_id": 5,
                "title": "Create a simple TODO list class",
                "description": "Create a Python class for managing a TODO list with add, remove, list operations",
                "project_name": "Test Project",
            },
            workspace=workspace,
            timeout=120,
            correlation_id="test-opencode-cycle-review",
        )
        assert review_result.success is True
        assert "approved" in review_result.artifacts


# Helper import for json
import json