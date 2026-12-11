"""Hermes Orchestrator — Task decomposition and agent routing."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devbridge.adapters import AgentAdapter, AgentResult
from devbridge.models import (
    Execution,
    ExecutionStage,
    ExecutionStatus,
    Project,
    Task,
    TaskStatus,
)


@dataclass(frozen=True)
class Subtask:
    """A decomposed subtask from the orchestrator."""
    title: str
    description: str
    priority: int = 0
    depends_on: list[int] | None = None  # indices of prerequisite subtasks


@dataclass(frozen=True)
class DecompositionResult:
    """Result of task decomposition."""
    subtasks: list[Subtask]
    reasoning: str


class HermesOrchestrator:
    """Orchestrates multi-agent task execution.
    
    Responsibilities:
    - Decompose user requests into subtasks
    - Create project/task/execution records
    - Route stages to appropriate agents
    - Manage context/artifact passing between stages
    """
    
    def __init__(
        self,
        planning_adapter: AgentAdapter,
        implementing_adapter: AgentAdapter,
        reviewing_adapter: AgentAdapter,
        correcting_adapter: AgentAdapter | None = None,
    ):
        """Initialize the orchestrator with agent adapters.
        
        Args:
            planning_adapter: Adapter for planning stage (Hermes)
            implementing_adapter: Adapter for implementing stage (OpenCode)
            reviewing_adapter: Adapter for reviewing stage (Flint)
            correcting_adapter: Adapter for correcting stage (defaults to implementing)
        """
        self.planning_adapter = planning_adapter
        self.implementing_adapter = implementing_adapter
        self.reviewing_adapter = reviewing_adapter
        self.correcting_adapter = correcting_adapter or implementing_adapter
        
        # Stage to adapter mapping
        self._stage_adapters = {
            "planning": self.planning_adapter,
            "implementing": self.implementing_adapter,
            "reviewing": self.reviewing_adapter,
            "correcting": self.correcting_adapter,
        }
    
    async def decompose_request(
        self,
        user_request: str,
        project_context: dict[str, Any] | None = None,
    ) -> DecompositionResult:
        """Decompose a user request into subtasks using the planning adapter.
        
        This is a simplified version that creates a single task.
        Future: use LLM to decompose into multiple dependent subtasks.
        """
        # For now, create a single subtask from the request
        # TODO: Use planning_adapter to do actual decomposition
        subtasks = [
            Subtask(
                title=user_request[:100],
                description=user_request,
                priority=0,
                depends_on=[],
            )
        ]
        
        return DecompositionResult(
            subtasks=subtasks,
            reasoning=f"Created single task from request: {user_request[:50]}...",
        )
    
    async def create_project_and_tasks(
        self,
        session: AsyncSession,
        project_name: str,
        project_description: str | None,
        subtasks: list[Subtask],
    ) -> tuple[Project, list[Task]]:
        """Create project and tasks in database."""
        project = Project(
            name=project_name,
            description=project_description,
        )
        session.add(project)
        await session.flush()
        
        tasks = []
        for i, subtask in enumerate(subtasks):
            task = Task(
                project_id=project.id,
                title=subtask.title,
                description=subtask.description,
                priority=subtask.priority,
                status=TaskStatus.PENDING,
            )
            session.add(task)
            tasks.append(task)
        
        await session.flush()
        
        # Create initial executions (planning stage) for each task
        for task in tasks:
            execution = Execution(
                task_id=task.id,
                status=ExecutionStatus.QUEUED,
                stage=ExecutionStage.PLANNING,
                attempt_number=1,
            )
            session.add(execution)
        
        await session.commit()
        
        # Refresh to get IDs
        await session.refresh(project)
        for task in tasks:
            await session.refresh(task)
        
        return project, tasks
    
    def get_adapter_for_stage(self, stage: str) -> AgentAdapter:
        """Get the appropriate adapter for a stage."""
        adapter = self._stage_adapters.get(stage)
        if not adapter:
            raise ValueError(f"No adapter configured for stage: {stage}")
        return adapter
    
    async def execute_stage(
        self,
        stage: str,
        task_context: dict[str, Any],
        workspace: str,
        timeout: float,
        correlation_id: str,
    ) -> AgentResult:
        """Execute a single stage using the appropriate adapter."""
        adapter = self.get_adapter_for_stage(stage)
        return await adapter.run(
            stage=stage,
            task_context=task_context,
            workspace=workspace,
            timeout=timeout,
            correlation_id=correlation_id,
        )
    
    def build_task_context(
        self,
        task: Task,
        project: Project,
        execution: Execution,
        previous_artifacts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build task context for adapter execution."""
        context = {
            "task_id": task.id,
            "title": task.title,
            "description": task.description,
            "project_id": project.id,
            "project_name": project.name,
            "execution_id": execution.id,
            "attempt_number": execution.attempt_number,
            "stage": execution.stage.value,
        }
        
        # Add artifacts from previous stages
        if previous_artifacts:
            context["artifacts"] = previous_artifacts
        
        return context


async def create_orchestrator_from_config(
    session: AsyncSession,
) -> HermesOrchestrator:
    """Create orchestrator with configured agents from database.
    
    Reads agent configurations from the agents table and instantiates
    appropriate adapters. For now, uses default adapters.
    """
    from devbridge.adapters import FakeAgentAdapter, OpenCodeAdapter
    
    # TODO: Read from database and instantiate based on provider/model
    # For now, use FakeAgentAdapter for planning/reviewing, OpenCode for implementing
    planning_adapter = FakeAgentAdapter(seed=42)
    implementing_adapter = OpenCodeAdapter()
    reviewing_adapter = FakeAgentAdapter(seed=123)
    correcting_adapter = OpenCodeAdapter()
    
    return HermesOrchestrator(
        planning_adapter=planning_adapter,
        implementing_adapter=implementing_adapter,
        reviewing_adapter=reviewing_adapter,
        correcting_adapter=correcting_adapter,
    )