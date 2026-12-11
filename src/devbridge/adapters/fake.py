"""Deterministic fake agent adapter for testing."""

import asyncio
import json
import random
from pathlib import Path
from typing import Any

from devbridge.adapters.base import AgentAdapter, AgentResult


class FakeAgentAdapter(AgentAdapter):
    """Fake agent adapter that simulates agent behavior deterministically.

    This adapter is used for testing the task execution pipeline without
    connecting to real agents. It simulates the different stages:
    - planning: Creates a simple plan
    - implementing: Creates a mock implementation file
    - reviewing: Simulates a code review
    - correcting: Simulates applying corrections
    """

    def __init__(
        self,
        fail_rate: float = 0.0,
        delay: float = 0.1,
        seed: int = 42,
    ):
        """Initialize the fake adapter.

        Args:
            fail_rate: Probability of failure (0.0 to 1.0)
            delay: Simulated execution delay in seconds
            seed: Random seed for deterministic behavior
        """
        self.fail_rate = fail_rate
        self.delay = delay
        self._rng = random.Random(seed)

    async def run(
        self,
        stage: str,
        task_context: dict[str, Any],
        workspace: str,
        timeout: float,
        correlation_id: str,
    ) -> AgentResult:
        """Run the fake agent for the given stage."""
        # Simulate some work
        await asyncio.sleep(self.delay)

        # Deterministic failure based on correlation_id and fail_rate
        should_fail = self._rng.random() < self.fail_rate

        if should_fail:
            return AgentResult(
                success=False,
                stage=stage,
                output=f"Fake {stage} failed intentionally",
                error=f"Simulated failure in {stage} stage",
                artifacts=None,
            )

        # Stage-specific behavior
        if stage == "planning":
            return await self._fake_planning(task_context, workspace, correlation_id)
        elif stage == "implementing":
            return await self._fake_implementing(task_context, workspace, correlation_id)
        elif stage == "reviewing":
            return await self._fake_reviewing(task_context, workspace, correlation_id)
        elif stage == "correcting":
            return await self._fake_correcting(task_context, workspace, correlation_id)
        else:
            return AgentResult(
                success=False,
                stage=stage,
                output=f"Unknown stage: {stage}",
                error=f"Unsupported stage: {stage}",
            )

    async def _fake_planning(
        self,
        task_context: dict[str, Any],
        workspace: str,
        correlation_id: str,
    ) -> AgentResult:
        """Simulate planning stage."""
        plan = {
            "task_id": task_context.get("task_id"),
            "title": task_context.get("title"),
            "steps": [
                "Analyze requirements",
                "Design implementation approach",
                "Identify affected files",
                "Create test plan",
            ],
            "estimated_effort": "low",
        }

        # Write plan to workspace
        plan_path = Path(workspace) / "plan.json"
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(json.dumps(plan, indent=2))

        return AgentResult(
            success=True,
            stage="planning",
            output=f"Created implementation plan for task {task_context.get('task_id')}",
            artifacts={"plan_path": str(plan_path)},
        )

    async def _fake_implementing(
        self,
        task_context: dict[str, Any],
        workspace: str,
        correlation_id: str,
    ) -> AgentResult:
        """Simulate implementing stage."""
        implementation = {
            "task_id": task_context.get("task_id"),
            "files_created": ["src/feature.py", "tests/test_feature.py"],
            "summary": f"Implemented feature for task {task_context.get('task_id')}",
        }

        # Write implementation marker
        impl_path = Path(workspace) / "implementation.json"
        impl_path.parent.mkdir(parents=True, exist_ok=True)
        impl_path.write_text(json.dumps(implementation, indent=2))

        return AgentResult(
            success=True,
            stage="implementing",
            output=f"Implemented solution for task {task_context.get('task_id')}",
            artifacts={"implementation_path": str(impl_path)},
        )

    async def _fake_reviewing(
        self,
        task_context: dict[str, Any],
        workspace: str,
        correlation_id: str,
    ) -> AgentResult:
        """Simulate reviewing stage."""
        # Deterministically approve or request corrections based on task_id
        task_id = task_context.get("task_id", 0)
        approve = (task_id % 3) != 0  # 2/3 chance of approval

        if approve:
            review = {
                "approved": True,
                "corrections_needed": [],
                "comments": "Code looks good, all tests pass",
                "task_id": task_id,
            }
            output = "Review approved"
        else:
            review = {
                "approved": False,
                "corrections_needed": ["Add type hints to function signatures", "Increase test coverage"],
                "comments": "Minor issues found: add type hints, improve test coverage",
                "task_id": task_id,
            }
            output = "Review requested corrections"

        review_path = Path(workspace) / "review.json"
        review_path.parent.mkdir(parents=True, exist_ok=True)
        review_path.write_text(json.dumps(review, indent=2))

        return AgentResult(
            success=True,  # Always success - the review completed
            stage="reviewing",
            output=output,
            artifacts={"review_path": str(review_path), "approved": approve},
            error=None,
        )

    async def _fake_correcting(
        self,
        task_context: dict[str, Any],
        workspace: str,
        correlation_id: str,
    ) -> AgentResult:
        """Simulate correcting stage."""
        corrections = {
            "task_id": task_context.get("task_id"),
            "applied_corrections": [
                "Added type hints",
                "Improved test coverage",
            ],
            "summary": "Applied all requested corrections",
        }

        corr_path = Path(workspace) / "corrections.json"
        corr_path.parent.mkdir(parents=True, exist_ok=True)
        corr_path.write_text(json.dumps(corrections, indent=2))

        return AgentResult(
            success=True,
            stage="correcting",
            output="Applied corrections successfully",
            artifacts={"corrections_path": str(corr_path)},
        )