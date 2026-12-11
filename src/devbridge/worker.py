"""Task worker for executing queued executions."""

import asyncio
import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import insert

from devbridge.adapters import FakeAgentAdapter
from devbridge.async_database import AsyncSessionLocal
from devbridge.models import (
    Execution,
    ExecutionLog,
    ExecutionStage,
    ExecutionStatus,
    LogLevel,
    Task,
    TaskStatus,
)


class TaskWorker:
    """Worker that claims and executes queued executions."""

    def __init__(
        self,
        worker_id: str | None = None,
        lease_duration: int = 300,  # 5 minutes
        heartbeat_interval: int = 30,  # 30 seconds
        poll_interval: int = 5,  # 5 seconds
        adapter: FakeAgentAdapter | None = None,
        session_factory: Any | None = None,
    ):
        """Initialize the worker.

        Args:
            worker_id: Unique identifier for this worker instance
            lease_duration: Lease duration in seconds
            heartbeat_interval: Heartbeat update interval in seconds
            poll_interval: How often to poll for new work in seconds
            adapter: Agent adapter to use for execution
            session_factory: Optional async session factory for database access (uses production by default)
        """
        self.worker_id = worker_id or f"worker-{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self.lease_duration = lease_duration
        self.heartbeat_interval = heartbeat_interval
        self.poll_interval = poll_interval
        self.adapter = adapter or FakeAgentAdapter()
        self._session_factory = session_factory or AsyncSessionLocal
        self._running = False
        self._current_execution_id: int | None = None

    async def start(self) -> None:
        """Start the worker loop."""
        self._running = True
        await self._run_loop()

    async def stop(self) -> None:
        """Stop the worker gracefully."""
        self._running = False
        if self._current_execution_id:
            await self._release_lease(self._current_execution_id)

    async def _run_loop(self) -> None:
        """Main worker loop."""
        while self._running:
            try:
                # First, recover any expired leases
                await self._recover_expired_leases()
                # Then claim and execute new work
                await self._claim_and_execute()
            except Exception as e:
                # Log error but continue running
                await self._log_error(f"Worker error: {e}")

            await asyncio.sleep(self.poll_interval)

    async def _recover_expired_leases(self) -> None:
        """Recover executions with expired leases."""
        async with self._session_factory() as session:
            now = datetime.now(timezone.utc)
            # Find executions that are RUNNING but lease has expired
            stmt = select(Execution).where(
                Execution.status == ExecutionStatus.RUNNING,
                Execution.lease_expiry < now,
            ).options(
                selectinload(Execution.task).selectinload(Task.project)
            )
            result = await session.execute(stmt)
            expired_executions = result.scalars().all()

            for execution in expired_executions:
                # Mark the expired execution as FAILED with lease_expired reason
                # This preserves the interrupted execution for audit trail
                execution.status = ExecutionStatus.FAILED
                execution.finished_at = now
                execution.error_summary = f"Lease expired, worker {execution.worker_identity} did not renew"
                # Create a new queued execution for retry (new attempt)
                new_execution = Execution(
                    task_id=execution.task_id,
                    status=ExecutionStatus.QUEUED,
                    stage=execution.stage,  # Retry from the same stage
                    attempt_number=execution.attempt_number + 1,
                    worker_identity=None,
                    lease_expiry=None,
                    heartbeat=None,
                    started_at=None,
                    finished_at=None,
                )
                session.add(new_execution)
                await self._log_event(
                    session,
                    execution.id,
                    LogLevel.WARNING,
                    f"Lease expired for worker {execution.worker_identity}, created retry execution {new_execution.id}",
                )
                execution.task.status = TaskStatus.PENDING  # Will be re-queued

            if expired_executions:
                await session.commit()

    async def _claim_and_execute(self) -> None:
        """Claim a queued execution and run it."""
        async with self._session_factory() as session:
            # Try to claim a queued execution
            execution = await self._claim_next_execution(session)

            if not execution:
                return

            self._current_execution_id = execution.id

            try:
                await self._execute_execution(session, execution)
            finally:
                self._current_execution_id = None

    async def _claim_next_execution(self, session) -> Execution | None:
        """Claim the next queued execution using SELECT FOR UPDATE SKIP LOCKED."""
        now = datetime.now(timezone.utc)

        # Find and claim a queued execution
        # We use a CTE with FOR UPDATE SKIP LOCKED for atomic claim
        stmt = (
            select(Execution)
            .where(Execution.status == ExecutionStatus.QUEUED)
            .options(
                selectinload(Execution.task).selectinload(Task.project)
            )
            .order_by(Execution.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        result = await session.execute(stmt)
        execution = result.scalar_one_or_none()

        if not execution:
            return None

        # Claim the execution
        lease_expiry = now + timedelta(seconds=self.lease_duration)
        execution.status = ExecutionStatus.RUNNING
        execution.stage = ExecutionStage.PLANNING
        execution.worker_identity = self.worker_id
        execution.lease_expiry = lease_expiry
        execution.heartbeat = now
        execution.started_at = now

        # Update task status to in_progress
        execution.task.status = TaskStatus.IN_PROGRESS

        await session.commit()
        return execution

    async def _execute_execution(self, session, execution: Execution) -> None:
        """Execute the claimed execution through all stages.
        
        Each stage attempt creates a new Execution row to preserve history.
        """
        # Reload execution with fresh session
        await session.refresh(execution)

        task = execution.task
        task_context = {
            "task_id": task.id,
            "title": task.title,
            "description": task.description,
            "project_id": task.project_id,
            "project_name": task.project.name if task.project else None,
        }

        # Create a temporary workspace for this execution
        import tempfile
        workspace = tempfile.mkdtemp(prefix=f"task-{task.id}-exec-{execution.id}-")

        # Stage sequence
        stage_sequence = [
            ExecutionStage.PLANNING,
            ExecutionStage.IMPLEMENTING,
            ExecutionStage.REVIEWING,
        ]
        stage_names = {
            ExecutionStage.PLANNING: "planning",
            ExecutionStage.IMPLEMENTING: "implementing",
            ExecutionStage.REVIEWING: "reviewing",
            ExecutionStage.CORRECTING: "correcting",
        }
        max_correction_rounds = 2
        correction_round = 0

        # Start with the claimed execution (planning stage)
        current_execution = execution
        current_stage_idx = 0

        while True:
            # Check for cancellation before each stage
            await session.refresh(current_execution)
            if current_execution.status == ExecutionStatus.CANCELLED:
                await self._log_event(
                    session,
                    current_execution.id,
                    LogLevel.INFO,
                    "Execution cancelled by user request",
                )
                task.status = TaskStatus.CANCELLED
                await session.commit()
                return

            # Renew lease/heartbeat
            now = datetime.now(timezone.utc)
            current_execution.heartbeat = now
            current_execution.lease_expiry = now + timedelta(seconds=self.lease_duration)
            await session.commit()

            stage_enum = stage_sequence[current_stage_idx]
            stage_name = stage_names[stage_enum]

            # Update current execution stage
            current_execution.stage = stage_enum
            await session.commit()

            await self._log_event(
                session,
                current_execution.id,
                LogLevel.INFO,
                f"Starting stage: {stage_name} (attempt {current_execution.attempt_number})",
            )

            try:
                # Run the adapter for this stage
                result = await self.adapter.run(
                    stage=stage_name,
                    task_context=task_context,
                    workspace=workspace,
                    timeout=300,
                    correlation_id=f"task-{task.id}-exec-{current_execution.id}-attempt-{current_execution.attempt_number}",
                )

                # CHECK CANCELLATION AFTER ADAPTER RETURNS
                await session.refresh(current_execution)
                if current_execution.status == ExecutionStatus.CANCELLED:
                    await self._log_event(
                        session,
                        current_execution.id,
                        LogLevel.INFO,
                        "Execution cancelled after adapter returned",
                    )
                    task.status = TaskStatus.CANCELLED
                    await session.commit()
                    return

                # Log result
                await self._log_event(
                    session,
                    current_execution.id,
                    LogLevel.INFO if result.success else LogLevel.ERROR,
                    f"Stage {stage_name}: {result.output}",
                )

                if not result.success:
                    # Stage failed
                    current_execution.status = ExecutionStatus.FAILED
                    current_execution.finished_at = datetime.now(timezone.utc)
                    current_execution.error_summary = result.error or f"Stage {stage_name} failed"
                    task.status = TaskStatus.FAILED
                    await session.commit()
                    return

                # Store result artifacts
                if result.artifacts:
                    current_execution.artifacts = result.artifacts
                current_execution.result = {"stage": stage_name, "output": result.output}
                current_execution.finished_at = datetime.now(timezone.utc)

                # Check if we need to go to correcting stage
                if stage_name == "reviewing" and result.artifacts:
                    approved = result.artifacts.get("approved", True)
                    if not approved:
                        correction_round += 1
                        if correction_round <= max_correction_rounds:
                            # Need correction round - create new execution for correcting
                            
                            # Mark reviewing execution as succeeded
                            current_execution.status = ExecutionStatus.SUCCEEDED
                            await session.commit()

                            # Create new execution for correcting stage
                            now = datetime.now(timezone.utc)
                            new_execution = Execution(
                                task_id=task.id,
                                status=ExecutionStatus.RUNNING,
                                stage=ExecutionStage.CORRECTING,
                                attempt_number=current_execution.attempt_number + 1,
                                worker_identity=self.worker_id,
                                lease_expiry=now + timedelta(seconds=self.lease_duration),
                                heartbeat=now,
                                started_at=now,
                            )
                            session.add(new_execution)
                            await session.commit()
                            await session.refresh(new_execution)

                            current_execution = new_execution
                            # After correcting, we go back to reviewing
                            # Add reviewing again to the sequence
                            stage_sequence.append(ExecutionStage.REVIEWING)
                            continue
                        else:
                            # Max corrections reached, move to human attention
                            current_execution.status = ExecutionStatus.SUCCEEDED
                            current_execution.finished_at = datetime.now(timezone.utc)
                            await session.commit()

                            task.status = TaskStatus.HUMAN_ATTENTION
                            task.error_summary = f"Max correction rounds ({max_correction_rounds}) reached, review still not approved"
                            await session.commit()

                            await self._log_event(
                                session,
                                current_execution.id,
                                LogLevel.WARNING,
                                f"Max correction rounds reached, task moved to HUMAN_ATTENTION",
                            )
                            return

                # Move to next stage
                if current_stage_idx + 1 < len(stage_sequence):
                    current_stage_idx += 1
                    
                    # Mark current execution as succeeded
                    current_execution.status = ExecutionStatus.SUCCEEDED
                    await session.commit()

                    # Create new execution for next stage
                    next_stage = stage_sequence[current_stage_idx]
                    next_stage_name = stage_names[next_stage]
                    now = datetime.now(timezone.utc)
                    new_execution = Execution(
                        task_id=task.id,
                        status=ExecutionStatus.RUNNING,
                        stage=next_stage,
                        attempt_number=current_execution.attempt_number,
                        worker_identity=self.worker_id,
                        lease_expiry=now + timedelta(seconds=self.lease_duration),
                        heartbeat=now,
                        started_at=now,
                    )
                    session.add(new_execution)
                    await session.commit()
                    await session.refresh(new_execution)

                    current_execution = new_execution
                    continue
                else:
                    # All stages completed
                    break

            except Exception as e:
                await self._log_event(
                    session,
                    current_execution.id,
                    LogLevel.ERROR,
                    f"Stage {stage_name} error: {e}",
                )
                current_execution.status = ExecutionStatus.FAILED
                current_execution.finished_at = datetime.now(timezone.utc)
                current_execution.error_summary = str(e)
                task.status = TaskStatus.FAILED
                await session.commit()
                return

        # All stages completed successfully (review approved)
        current_execution.status = ExecutionStatus.SUCCEEDED
        current_execution.stage = ExecutionStage.COMPLETED
        current_execution.finished_at = datetime.now(timezone.utc)
        task.status = TaskStatus.COMPLETED
        await session.commit()

        await self._log_event(
            session,
            current_execution.id,
            LogLevel.INFO,
            "Task completed successfully",
        )

    async def _release_lease(self, execution_id: int) -> None:
        """Release the lease on an execution (mark as interrupted)."""
        async with self._session_factory() as session:
            stmt = (
                update(Execution)
                .where(Execution.id == execution_id)
                .values(
                    status=ExecutionStatus.FAILED,
                    error_summary="Worker stopped, lease released",
                    finished_at=datetime.now(timezone.utc),
                )
            )
            await session.execute(stmt)
            await session.commit()

    async def _log_event(
        self,
        session,
        execution_id: int,
        level: LogLevel,
        message: str,
    ) -> None:
        """Log an execution event."""
        log = ExecutionLog(
            execution_id=execution_id,
            level=level,
            message=message,
        )
        session.add(log)
        await session.commit()

    async def _log_error(self, message: str) -> None:
        """Log a worker-level error."""
        async with self._session_factory() as session:
            # For worker errors, we could create a system log or just print
            print(f"[WORKER ERROR] {message}")


async def run_worker(
    worker_id: str | None = None,
    lease_duration: int = 300,
    heartbeat_interval: int = 30,
    poll_interval: int = 5,
) -> None:
    """Run a worker instance."""
    worker = TaskWorker(
        worker_id=worker_id,
        lease_duration=lease_duration,
        heartbeat_interval=heartbeat_interval,
        poll_interval=poll_interval,
    )
    await worker.start()


def main(
    worker_id: str | None = None,
    lease_duration: int = 300,
    heartbeat_interval: int = 30,
    poll_interval: int = 5,
) -> None:
    """CLI entry point for running the worker."""
    import asyncio
    import typer
    
    app = typer.Typer()
    
    @app.command()
    def run(
        worker_id: str | None = typer.Option(None, "--worker-id", help="Unique identifier for this worker instance"),
        lease_duration: int = typer.Option(300, "--lease-duration", help="Lease duration in seconds"),
        heartbeat_interval: int = typer.Option(30, "--heartbeat-interval", help="Heartbeat update interval in seconds"),
        poll_interval: int = typer.Option(5, "--poll-interval", help="How often to poll for new work in seconds"),
    ) -> None:
        asyncio.run(run_worker(
            worker_id=worker_id,
            lease_duration=lease_duration,
            heartbeat_interval=heartbeat_interval,
            poll_interval=poll_interval,
        ))
    
    app()