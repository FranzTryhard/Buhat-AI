"""Base agent adapter interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentResult:
    """Result from an agent execution."""

    success: bool
    stage: str
    output: str
    artifacts: dict[str, Any] | None = None
    error: str | None = None


class AgentAdapter(ABC):
    """Abstract base class for agent adapters."""

    @abstractmethod
    async def run(
        self,
        stage: str,
        task_context: dict[str, Any],
        workspace: str,
        timeout: float,
        correlation_id: str,
    ) -> AgentResult:
        """Run an agent for a specific stage.

        Args:
            stage: The execution stage (planning, implementing, reviewing, correcting)
            task_context: Task context including title, description, project info
            workspace: Path to the workspace/worktree
            timeout: Maximum execution time in seconds
            correlation_id: Unique identifier for this execution attempt

        Returns:
            AgentResult with success status, output, and artifacts
        """
        pass