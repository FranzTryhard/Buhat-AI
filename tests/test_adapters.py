"""Tests for the fake agent adapter."""

import pytest
import tempfile
from pathlib import Path

from devbridge.adapters.fake import FakeAgentAdapter


@pytest.mark.asyncio
async def test_fake_adapter_planning() -> None:
    """Test fake adapter planning stage."""
    adapter = FakeAgentAdapter()
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="planning",
            task_context={"task_id": 1, "title": "Test Task"},
            workspace=workspace,
            timeout=300,
            correlation_id="test-1",
        )

        assert result.success is True
        assert result.stage == "planning"
        assert "plan" in result.output.lower()
        assert result.artifacts is not None
        assert "plan_path" in result.artifacts

        # Verify plan file was created
        plan_path = Path(result.artifacts["plan_path"])
        assert plan_path.exists()


@pytest.mark.asyncio
async def test_fake_adapter_implementing() -> None:
    """Test fake adapter implementing stage."""
    adapter = FakeAgentAdapter()
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="implementing",
            task_context={"task_id": 1, "title": "Test Task"},
            workspace=workspace,
            timeout=300,
            correlation_id="test-2",
        )

        assert result.success is True
        assert result.stage == "implementing"
        assert "implemented" in result.output.lower()
        assert result.artifacts is not None
        assert "implementation_path" in result.artifacts

        # Verify implementation file was created
        impl_path = Path(result.artifacts["implementation_path"])
        assert impl_path.exists()


@pytest.mark.asyncio
async def test_fake_adapter_reviewing_approved() -> None:
    """Test fake adapter reviewing stage - approved (task_id not divisible by 3)."""
    adapter = FakeAgentAdapter()
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="reviewing",
            task_context={"task_id": 1, "title": "Test Task"},  # 1 % 3 != 0 -> approved
            workspace=workspace,
            timeout=300,
            correlation_id="test-3",
        )

        assert result.success is True
        assert result.stage == "reviewing"
        assert "approved" in result.output.lower()
        assert result.artifacts is not None
        assert "review_path" in result.artifacts

        # Verify review file was created
        review_path = Path(result.artifacts["review_path"])
        assert review_path.exists()


@pytest.mark.asyncio
async def test_fake_adapter_reviewing_corrections_needed() -> None:
    """Test fake adapter reviewing stage - corrections needed (task_id divisible by 3)."""
    adapter = FakeAgentAdapter()
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="reviewing",
            task_context={"task_id": 3, "title": "Test Task"},  # 3 % 3 == 0 -> corrections
            workspace=workspace,
            timeout=300,
            correlation_id="test-4",
        )

        assert result.success is True  # Review completed successfully
        assert result.stage == "reviewing"
        assert "correction" in result.output.lower()
        assert result.error is None
        assert result.artifacts is not None
        assert "review_path" in result.artifacts
        assert result.artifacts.get("approved") is False  # Corrections needed

        # Verify review file was created
        review_path = Path(result.artifacts["review_path"])
        assert review_path.exists()


@pytest.mark.asyncio
async def test_fake_adapter_correcting() -> None:
    """Test fake adapter correcting stage."""
    adapter = FakeAgentAdapter()
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="correcting",
            task_context={"task_id": 3, "title": "Test Task"},
            workspace=workspace,
            timeout=300,
            correlation_id="test-5",
        )

        assert result.success is True
        assert result.stage == "correcting"
        assert "correction" in result.output.lower()
        assert result.artifacts is not None
        assert "corrections_path" in result.artifacts

        # Verify corrections file was created
        corr_path = Path(result.artifacts["corrections_path"])
        assert corr_path.exists()


@pytest.mark.asyncio
async def test_fake_adapter_deterministic() -> None:
    """Test that fake adapter is deterministic with same seed."""
    adapter1 = FakeAgentAdapter(seed=42)
    adapter2 = FakeAgentAdapter(seed=42)

    with tempfile.TemporaryDirectory() as workspace1:
        result1 = await adapter1.run(
            stage="planning",
            task_context={"task_id": 1, "title": "Test Task"},
            workspace=workspace1,
            timeout=300,
            correlation_id="test-deterministic",
        )

    with tempfile.TemporaryDirectory() as workspace2:
        result2 = await adapter2.run(
            stage="planning",
            task_context={"task_id": 1, "title": "Test Task"},
            workspace=workspace2,
            timeout=300,
            correlation_id="test-deterministic",
        )

    assert result1.success == result2.success
    assert result1.output == result2.output


@pytest.mark.asyncio
async def test_fake_adapter_fail_rate() -> None:
    """Test fake adapter fail rate."""
    # With fail_rate=1.0, all runs should fail
    adapter = FakeAgentAdapter(fail_rate=1.0, seed=123)
    with tempfile.TemporaryDirectory() as workspace:
        result = await adapter.run(
            stage="planning",
            task_context={"task_id": 1, "title": "Test Task"},
            workspace=workspace,
            timeout=300,
            correlation_id="test-fail",
        )

        assert result.success is False
        assert result.error is not None
        assert "Simulated failure" in result.error