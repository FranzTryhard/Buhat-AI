"""Tests for the Hermes orchestrator."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from devbridge.orchestrator import HermesOrchestrator, Subtask, DecompositionResult
from devbridge.adapters.base import AgentAdapter, AgentResult
from devbridge.models import Project, Task, Execution, ExecutionStage, ExecutionStatus, TaskStatus


class MockAdapter(AgentAdapter):
    """Mock adapter for testing."""
    
    def __init__(self, stage: str, success: bool = True):
        self.stage = stage
        self.success = success
    
    async def run(self, stage, task_context, workspace, timeout, correlation_id) -> AgentResult:
        if self.stage != stage:
            return AgentResult(
                success=False,
                stage=stage,
                output="",
                error=f"Expected stage {self.stage}, got {stage}",
            )
        if self.success:
            return AgentResult(
                success=True,
                stage=stage,
                output=f"Mock {stage} completed",
                artifacts={f"{stage}_path": f"/tmp/{stage}.json"},
            )
        return AgentResult(
            success=False,
            stage=stage,
            output="",
            error=f"Mock {stage} failed",
        )


@pytest.mark.asyncio
async def test_orchestrator_initialization():
    """Test orchestrator can be initialized with adapters."""
    planning = MockAdapter("planning")
    implementing = MockAdapter("implementing")
    reviewing = MockAdapter("reviewing")
    correcting = MockAdapter("correcting")
    
    orchestrator = HermesOrchestrator(
        planning_adapter=planning,
        implementing_adapter=implementing,
        reviewing_adapter=reviewing,
        correcting_adapter=correcting,
    )
    
    assert orchestrator.planning_adapter is planning
    assert orchestrator.implementing_adapter is implementing
    assert orchestrator.reviewing_adapter is reviewing
    assert orchestrator.correcting_adapter is correcting


@pytest.mark.asyncio
async def test_orchestrator_get_adapter_for_stage():
    """Test getting correct adapter for each stage."""
    planning = MockAdapter("planning")
    implementing = MockAdapter("implementing")
    reviewing = MockAdapter("reviewing")
    correcting = MockAdapter("correcting")
    
    orchestrator = HermesOrchestrator(
        planning_adapter=planning,
        implementing_adapter=implementing,
        reviewing_adapter=reviewing,
        correcting_adapter=correcting,
    )
    
    assert orchestrator.get_adapter_for_stage("planning") is planning
    assert orchestrator.get_adapter_for_stage("implementing") is implementing
    assert orchestrator.get_adapter_for_stage("reviewing") is reviewing
    assert orchestrator.get_adapter_for_stage("correcting") is correcting


@pytest.mark.asyncio
async def test_orchestrator_get_adapter_invalid_stage():
    """Test error on invalid stage."""
    orchestrator = HermesOrchestrator(
        planning_adapter=MockAdapter("planning"),
        implementing_adapter=MockAdapter("implementing"),
        reviewing_adapter=MockAdapter("reviewing"),
    )
    
    with pytest.raises(ValueError, match="No adapter configured for stage: invalid"):
        orchestrator.get_adapter_for_stage("invalid")


@pytest.mark.asyncio
async def test_orchestrator_decompose_request():
    """Test request decomposition creates subtasks."""
    orchestrator = HermesOrchestrator(
        planning_adapter=MockAdapter("planning"),
        implementing_adapter=MockAdapter("implementing"),
        reviewing_adapter=MockAdapter("reviewing"),
    )
    
    result = await orchestrator.decompose_request(
        user_request="Create a simple calculator module",
        project_context={"name": "Test Project"},
    )
    
    assert isinstance(result, DecompositionResult)
    assert len(result.subtasks) == 1
    assert result.subtasks[0].title == "Create a simple calculator module"
    assert result.subtasks[0].description == "Create a simple calculator module"
    assert result.subtasks[0].depends_on == []


@pytest.mark.asyncio
async def test_orchestrator_execute_stage():
    """Test executing a single stage."""
    planning = MockAdapter("planning")
    orchestrator = HermesOrchestrator(
        planning_adapter=planning,
        implementing_adapter=MockAdapter("implementing"),
        reviewing_adapter=MockAdapter("reviewing"),
    )
    
    result = await orchestrator.execute_stage(
        stage="planning",
        task_context={"task_id": 1, "title": "Test"},
        workspace="/tmp",
        timeout=300,
        correlation_id="test-1",
    )
    
    assert result.success is True
    assert result.stage == "planning"
    assert "planning_path" in result.artifacts


@pytest.mark.asyncio
async def test_orchestrator_build_task_context():
    """Test building task context for adapter."""
    orchestrator = HermesOrchestrator(
        planning_adapter=MockAdapter("planning"),
        implementing_adapter=MockAdapter("implementing"),
        reviewing_adapter=MockAdapter("reviewing"),
    )
    
    project = Project(id=1, name="Test Project")
    task = Task(id=1, project_id=1, title="Test Task", description="Test Description")
    execution = Execution(id=1, task_id=1, stage=ExecutionStage.PLANNING, attempt_number=1)
    
    context = orchestrator.build_task_context(task, project, execution)
    
    assert context["task_id"] == 1
    assert context["title"] == "Test Task"
    assert context["description"] == "Test Description"
    assert context["project_id"] == 1
    assert context["project_name"] == "Test Project"
    assert context["execution_id"] == 1
    assert context["attempt_number"] == 1
    assert context["stage"] == "planning"


@pytest.mark.asyncio
async def test_orchestrator_build_task_context_with_artifacts():
    """Test building task context with previous artifacts."""
    orchestrator = HermesOrchestrator(
        planning_adapter=MockAdapter("planning"),
        implementing_adapter=MockAdapter("implementing"),
        reviewing_adapter=MockAdapter("reviewing"),
    )
    
    project = Project(id=1, name="Test Project")
    task = Task(id=1, project_id=1, title="Test Task")
    execution = Execution(id=1, task_id=1, stage=ExecutionStage.IMPLEMENTING, attempt_number=1)
    
    previous_artifacts = {"plan_path": "/tmp/plan.json", "steps": ["step 1"]}
    context = orchestrator.build_task_context(task, project, execution, previous_artifacts)
    
    assert "artifacts" in context
    assert context["artifacts"] == previous_artifacts